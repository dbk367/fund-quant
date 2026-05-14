"""
基金滚动风险指标计算模块

基于 fund_return 表的复权净值和日收益率，计算每只基金在不同时间窗口下的
风险收益指标，结果写入 fund_factor 表。

计算的指标：
基础指标：
- ret_1m / ret_3m / ret_6m / ret_1y / ret_3y: 滚动累计收益率
- volatility_90d / volatility_1y / volatility_3y: 滚动波动率（年化）
- max_drawdown_1y / max_drawdown_3y: 滚动最大回撤
- momentum_20d: 与 ret_1m 同义
- trading_days_3y: 近3年有效交易日数
衍生指标：
- sharpe_ratio / sharpe_1y / sharpe_3y: 滚动夏普比率
- calmar_1y / calmar_3y: 滚动卡玛比率
- ret_first_2y_cum: 前两年累计收益（剥离最近一年，检验历史底子）
- momentum_accel: 业绩加速动量（奖励近期发力向上）
- composite_momentum: 防崩溃复合动量（降噪加权 + 渐变熔断）
- win_rate_3y: 三年月度胜率（滚动20日收益为正的比例）

使用方式:
    from src.analytics.factors import calc_rolling_factors
    calc_rolling_factors(batch_size=500)
"""
import logging
import math
import pandas as pd
import numpy as np
from sqlalchemy import text
from tqdm import tqdm

from src.database.database import engine

logger = logging.getLogger('factors')

# 交易日窗口定义
WINDOWS = {
    '1m': 20,
    '3m': 60,
    '6m': 125,
    '1y': 252,
    '3y': 756,
}

# 年化交易日
ANNUAL_DAYS = 252

# 无风险利率（中国10年期国债收益率中枢）
RISK_FREE_RATE = 0.02


def _calc_factors_for_single(df: pd.DataFrame) -> pd.DataFrame:
    """
    对单只基金计算滚动风险指标。

    Args:
        df: 某只基金的 fund_return 数据，必须包含 ``nav_date``, ``adj_nav_calc``,
            ``daily_return``，已按 ``nav_date`` 升序排列。

    Returns:
        pd.DataFrame: 包含各滚动指标列的结果，索引为 ``nav_date``。
    """
    if df.empty or len(df) < 2:
        return pd.DataFrame()

    df = df.sort_values('nav_date').copy()
    df['daily_return'] = pd.to_numeric(df['daily_return'], errors='coerce')
    df['adj_nav_calc'] = pd.to_numeric(df['adj_nav_calc'], errors='coerce')

    # 1. 滚动收益率（基于复权净值）
    for key, days in WINDOWS.items():
        prev = df['adj_nav_calc'].shift(days)
        df[f'ret_{key}'] = df['adj_nav_calc'] / prev - 1

    # momentum_20d 与 ret_1m 同义
    df['momentum_20d'] = df['ret_1m']

    # 2. 滚动波动率（年化）
    df['volatility_90d'] = df['daily_return'].rolling(window=WINDOWS['3m'], min_periods=30).std() * math.sqrt(ANNUAL_DAYS)
    df['volatility_1y'] = df['daily_return'].rolling(window=WINDOWS['1y'], min_periods=126).std() * math.sqrt(ANNUAL_DAYS)
    df['volatility_3y'] = df['daily_return'].rolling(window=WINDOWS['3y'], min_periods=378).std() * math.sqrt(ANNUAL_DAYS)

    # 3. 滚动最大回撤（1Y / 3Y 窗口）
    def _max_drawdown(arr):
        cummax = np.maximum.accumulate(arr)
        return np.min(arr / cummax - 1)

    df['max_drawdown_1y'] = df['adj_nav_calc'].rolling(
        window=WINDOWS['1y'], min_periods=126
    ).apply(_max_drawdown, raw=True)

    df['max_drawdown_3y'] = df['adj_nav_calc'].rolling(
        window=WINDOWS['3y'], min_periods=378
    ).apply(_max_drawdown, raw=True)

    # 4. 近3年有效交易日数（用于硬过滤：剔除数据不足的基金）
    df['trading_days_3y'] = df['daily_return'].rolling(
        window=WINDOWS['3y'], min_periods=252
    ).count()

    # 5. 清理基础指标异常值（必须在计算衍生指标之前）
    #    累计收益类：abs > 500% 视为数据异常（如 ETF 份额合并、首行脏数据）
    for col in ['ret_1m', 'ret_3m', 'ret_6m', 'ret_1y', 'ret_3y', 'momentum_20d']:
        if col in df.columns:
            df[col] = df[col].where(df[col].abs() < 5, np.nan)
    #    波动率类：abs > 10 视为异常
    for col in ['volatility_90d', 'volatility_1y', 'volatility_3y']:
        if col in df.columns:
            df[col] = df[col].where(df[col].abs() < 10, np.nan)
    #    最大回撤：应在 [-1, 0] 区间
    for col in ['max_drawdown_1y', 'max_drawdown_3y']:
        if col in df.columns:
            df[col] = df[col].where((df[col] <= 0) & (df[col] > -1.1), np.nan)

    # 5a. 高级衍生因子（基于已过滤的基础指标）

    # ret_3y 是 3年累计收益，转 CAGR 用于动量比较
    df['ret_3y_ann'] = np.where(
        df['ret_3y'].isna() | (df['ret_3y'] <= -1), np.nan,
        (1 + df['ret_3y']) ** (1.0 / 3.0) - 1
    )

    # 前两年累计收益 = 三年总增长 / 最近一年增长 - 1（剥离近期，检验历史底子）
    df['ret_first_2y_cum'] = np.where(
        df['ret_3y'].isna() | df['ret_1y'].isna() | (df['ret_1y'] <= -1), np.nan,
        (1 + df['ret_3y']) / (1 + df['ret_1y']) - 1
    )

    # 业绩加速动量 = 近1年年化 - 近3年年化（奖励近期发力向上的基金）
    df['momentum_accel'] = np.where(
        df['ret_1y'].isna() | df['ret_3y_ann'].isna(), np.nan,
        df['ret_1y'] - df['ret_3y_ann']
    )

    # 防崩溃复合动量 = 6M*0.5 + 3M*0.3 + 1M*0.2
    df['composite_momentum'] = (
        df['ret_6m'] * 0.5 +
        df['ret_3m'] * 0.3 +
        df['ret_1m'] * 0.2
    )

    # 渐变熔断：NaN 不折扣，ret_1m >= 0 不打折，[-5%,0) 线性衰减，<= -5% 打 5 折
    def _discount(val):
        if pd.isna(val):
            return 1.0
        if val >= 0:
            return 1.0
        if val <= -0.05:
            return 0.5
        return 1.0 - (abs(val) / 0.05) * 0.5

    df['composite_momentum'] *= df['ret_1m'].apply(_discount)
    # 基础指标有 NaN 的，整行置 NaN（不容忍缺胳膊少腿）
    df.loc[df[['ret_6m', 'ret_3m', 'ret_1m']].isna().any(axis=1), 'composite_momentum'] = np.nan

    # 三年月度胜率 = 近3年内滚动20日收益为正的天数占比
    df['win_rate_3y'] = (
        (df['ret_1m'] > 0)
        .rolling(window=WINDOWS['3y'], min_periods=252)
        .mean()
    )

    # 清理新因子的异常值
    for col in ['ret_first_2y_cum', 'momentum_accel', 'composite_momentum']:
        if col in df.columns:
            df[col] = df[col].where(df[col].abs() < 5, np.nan)
    if 'win_rate_3y' in df.columns:
        df['win_rate_3y'] = df['win_rate_3y'].where(
            (df['win_rate_3y'] >= 0) & (df['win_rate_3y'] <= 1), np.nan
        )

    # 6. 夏普比率（含无风险利率，基于已过滤的基础指标）
    df['sharpe_ratio'] = np.where(
        (df['volatility_90d'].fillna(0) == 0) | df['momentum_20d'].isna(), np.nan,
        ((df['momentum_20d'] * (ANNUAL_DAYS / WINDOWS['1m'])) - RISK_FREE_RATE) / df['volatility_90d']
    )
    df['sharpe_1y'] = np.where(
        (df['volatility_1y'].fillna(0) == 0) | df['ret_1y'].isna(), np.nan,
        (df['ret_1y'] - RISK_FREE_RATE) / df['volatility_1y']
    )
    annualized_ret_3y = df['ret_3y'] / 3.0
    df['sharpe_3y'] = np.where(
        (df['volatility_3y'].fillna(0) == 0) | df['ret_3y'].isna(), np.nan,
        (annualized_ret_3y - RISK_FREE_RATE) / df['volatility_3y']
    )

    # 7. Calmar 比率（基于已过滤的基础指标）
    df['calmar_1y'] = np.where(
        df['max_drawdown_1y'].isna() | (df['max_drawdown_1y'].fillna(0) == 0) | df['ret_1y'].isna(),
        np.nan,
        df['ret_1y'] / (-df['max_drawdown_1y'])
    )
    df['calmar_3y'] = np.where(
        df['max_drawdown_3y'].isna() | (df['max_drawdown_3y'].fillna(0) == 0) | df['ret_3y'].isna(),
        np.nan,
        annualized_ret_3y / (-df['max_drawdown_3y'])
    )

    # 8. 清理衍生指标异常值（安全网，阈值 30 基本只拦真正的数据错乱）
    for col in ['sharpe_ratio', 'sharpe_1y', 'sharpe_3y',
                'calmar_1y', 'calmar_3y']:
        if col in df.columns:
            df[col] = df[col].where(df[col].abs() < 30, np.nan)

    # 清理中间列
    df.drop(columns=['ret_3y_ann'], inplace=True, errors='ignore')

    return df[['ts_code', 'nav_date', 'momentum_20d', 'volatility_90d', 'max_drawdown_1y',
               'sharpe_ratio', 'ret_1m', 'ret_3m', 'ret_6m', 'ret_1y',
               'volatility_1y', 'sharpe_1y', 'calmar_1y',
               'ret_3y', 'volatility_3y', 'max_drawdown_3y', 'sharpe_3y', 'calmar_3y',
               'trading_days_3y',
               'ret_first_2y_cum', 'momentum_accel', 'composite_momentum', 'win_rate_3y']].copy()


def _ensure_fund_factor_columns() -> None:
    """确保 fund_factor 表包含所有新列（幂等：已存在的列不重复添加）。"""
    new_columns = [
        ('calmar_1y', 'FLOAT'),
        ('ret_3y', 'FLOAT'),
        ('volatility_3y', 'FLOAT'),
        ('max_drawdown_3y', 'FLOAT'),
        ('sharpe_3y', 'FLOAT'),
        ('calmar_3y', 'FLOAT'),
        ('trading_days_3y', 'INTEGER'),
        ('ret_first_2y_cum', 'FLOAT'),
        ('momentum_accel', 'FLOAT'),
        ('composite_momentum', 'FLOAT'),
        ('win_rate_3y', 'FLOAT'),
    ]
    with engine.begin() as conn:
        for col_name, col_type in new_columns:
            conn.execute(text(
                f"ALTER TABLE fund_factor ADD COLUMN IF NOT EXISTS {col_name} {col_type}"
            ))
    logger.info("fund_factor 表列已就绪（新列已幂等添加）")


def calc_rolling_factors(batch_size: int = 500) -> None:
    """
    批量计算全量基金的滚动风险指标，结果写入 ``fund_factor`` 表。

    采用分批处理策略，每批读取一批基金的 ``fund_return`` 数据，
    计算指标后通过临时表 + SQL ``ON CONFLICT DO UPDATE`` 写入。

    Args:
        batch_size: 每批处理的基金数量。默认 500。
    """
    logger.info("=== 开始计算滚动风险指标 ===")

    # 0. 确保 fund_factor 表结构最新（幂等添加新列）
    _ensure_fund_factor_columns()

    # 1. 获取基金代码列表（只处理有 fund_return 记录的基金）
    with engine.connect() as conn:
        codes = pd.read_sql(
            text("SELECT DISTINCT ts_code FROM fund_return ORDER BY ts_code"),
            conn
        )['ts_code'].tolist()

    logger.info(f"共 {len(codes):,} 只基金待计算，分批大小 {batch_size}")

    total_rows = 0

    for i in tqdm(range(0, len(codes), batch_size), desc="计算滚动因子"):
        batch_codes = codes[i:i + batch_size]

        # 2. 读取该批基金的 fund_return
        with engine.connect() as conn:
            df = pd.read_sql(
                text("""
                    SELECT ts_code, nav_date, adj_nav_calc, daily_return
                    FROM fund_return
                    WHERE ts_code = ANY(:codes)
                    ORDER BY ts_code, nav_date
                """),
                conn,
                params={'codes': batch_codes}
            )

        if df.empty:
            continue

        # 3. 按基金分组计算
        results = []
        for ts_code, group in df.groupby('ts_code'):
            try:
                calc = _calc_factors_for_single(group)
                if not calc.empty:
                    results.append(calc)
            except Exception as e:
                logger.error(f"计算 {ts_code} 因子失败: {e}")
                continue

        if not results:
            continue

        df_to_write = pd.concat(results, ignore_index=True)
        df_to_write['nav_date'] = pd.to_datetime(df_to_write['nav_date'], errors='coerce')
        df_to_write = df_to_write.dropna(subset=['ts_code', 'nav_date'])

        if df_to_write.empty:
            continue

        # 强制数值类型
        numeric_cols = ['momentum_20d', 'volatility_90d', 'max_drawdown_1y', 'sharpe_ratio',
                        'ret_1m', 'ret_3m', 'ret_6m', 'ret_1y', 'volatility_1y', 'sharpe_1y',
                        'calmar_1y',
                        'ret_3y', 'volatility_3y', 'max_drawdown_3y', 'sharpe_3y', 'calmar_3y',
                        'trading_days_3y',
                        'ret_first_2y_cum', 'momentum_accel', 'composite_momentum', 'win_rate_3y']
        for col in numeric_cols:
            df_to_write[col] = pd.to_numeric(df_to_write[col], errors='coerce')

        # 4. 写入临时表，再用 UPSERT 迁移到 fund_factor
        df_to_write.to_sql(
            'fund_factor_temp',
            engine,
            if_exists='replace',
            index=False,
            chunksize=5000
        )

        with engine.begin() as conn:
            migrated = conn.execute(text("""
                INSERT INTO fund_factor (
                    ts_code, calc_date, momentum_20d, volatility_90d, max_drawdown_1y,
                    sharpe_ratio, ret_1m, ret_3m, ret_6m, ret_1y, volatility_1y, sharpe_1y,
                    calmar_1y,
                    ret_3y, volatility_3y, max_drawdown_3y, sharpe_3y, calmar_3y,
                    trading_days_3y,
                    ret_first_2y_cum, momentum_accel, composite_momentum, win_rate_3y
                )
                SELECT
                    ts_code, nav_date, momentum_20d, volatility_90d, max_drawdown_1y,
                    sharpe_ratio, ret_1m, ret_3m, ret_6m, ret_1y, volatility_1y, sharpe_1y,
                    calmar_1y,
                    ret_3y, volatility_3y, max_drawdown_3y, sharpe_3y, calmar_3y,
                    trading_days_3y,
                    ret_first_2y_cum, momentum_accel, composite_momentum, win_rate_3y
                FROM fund_factor_temp
                ON CONFLICT (ts_code, calc_date) DO UPDATE SET
                    momentum_20d = EXCLUDED.momentum_20d,
                    volatility_90d = EXCLUDED.volatility_90d,
                    max_drawdown_1y = EXCLUDED.max_drawdown_1y,
                    sharpe_ratio = EXCLUDED.sharpe_ratio,
                    ret_1m = EXCLUDED.ret_1m,
                    ret_3m = EXCLUDED.ret_3m,
                    ret_6m = EXCLUDED.ret_6m,
                    ret_1y = EXCLUDED.ret_1y,
                    volatility_1y = EXCLUDED.volatility_1y,
                    sharpe_1y = EXCLUDED.sharpe_1y,
                    calmar_1y = EXCLUDED.calmar_1y,
                    ret_3y = EXCLUDED.ret_3y,
                    volatility_3y = EXCLUDED.volatility_3y,
                    max_drawdown_3y = EXCLUDED.max_drawdown_3y,
                    sharpe_3y = EXCLUDED.sharpe_3y,
                    calmar_3y = EXCLUDED.calmar_3y,
                    trading_days_3y = EXCLUDED.trading_days_3y,
                    ret_first_2y_cum = EXCLUDED.ret_first_2y_cum,
                    momentum_accel = EXCLUDED.momentum_accel,
                    composite_momentum = EXCLUDED.composite_momentum,
                    win_rate_3y = EXCLUDED.win_rate_3y
            """)).rowcount

        total_rows += migrated
        logger.info(f"  批次 {i//batch_size + 1}: 写入 {migrated:,} 条，累计 {total_rows:,}")

    logger.info(f"=== 滚动因子计算完成，共写入 {total_rows:,} 条 ===")
