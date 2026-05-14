"""
基金初筛模块 — 硬过滤条件

在评分之前剔除不合格基金，减少评分池规模，避免低质量基金干扰 Z-Score 分布。

硬过滤条件：
1. trading_days_3y >= 500（近3年至少有约2年有效交易数据）
2. sharpe_3y >= 0（风险调整后收益为正）
3. max_drawdown_3y 按 sub_class 相对排名，剔除后 20%

子类划分（按 fund_type + invest_type 精确匹配，无重叠）：
- 权益类 sub_class:
  - stock_passive:   股票型 + 被动指数型
  - stock_enhanced:  股票型 + 增强指数型
  - stock_active:    股票型 + 主动型（股票型/普通股票型/成长型/主题型/积极型/稳健增长型/增强回报型/优选增长型）
  - mixed_flexible:  混合型 + 灵活配置型
  - mixed_general:   混合型 + 其他所有 invest_type
- 固收类 sub_class:
  - bond_active:     债券型 + 主动型
  - bond_index:      债券型 + (被动指数型/增强指数型)
- 货币/保本/商品/另类/QDII: 不参与筛选
"""
import logging
import pandas as pd
from sqlalchemy import text

from src.database.database import engine

logger = logging.getLogger('screening')

# 子类配置：fund_type + invest_type → sub_class
# 规则精确匹配，无重叠
SUB_CLASS_CONFIG = {
    'stock_passive': {
        'label': '权益-被动指数',
        'asset_class': 'equity',
        'rules': [('股票型', '被动指数型')],
    },
    'stock_enhanced': {
        'label': '权益-增强指数',
        'asset_class': 'equity',
        'rules': [('股票型', '增强指数型')],
    },
    'stock_active': {
        'label': '权益-主动股票',
        'asset_class': 'equity',
        'rules': [
            ('股票型', '股票型'),
            ('股票型', '普通股票型'),
            ('股票型', '成长型'),
            ('股票型', '主题型'),
            ('股票型', '积极型'),
            ('股票型', '稳健增长型'),
            ('股票型', '增强回报型'),
            ('股票型', '优选增长型'),
        ],
    },
    'mixed_flexible': {
        'label': '混合-灵活配置',
        'asset_class': 'equity',
        'rules': [('混合型', '灵活配置型')],
    },
    'mixed_general': {
        'label': '混合-一般型',
        'asset_class': 'equity',
        'rules': [
            ('混合型', '混合型'),
            ('混合型', '平衡型'),
            ('混合型', '成长型'),
            ('混合型', '稳健增长型'),
            ('混合型', '增值型'),
            ('混合型', '稳定增值型'),
            ('混合型', '稳健型'),
            ('混合型', '价值型'),
            ('混合型', '股票型'),
            ('混合型', '稳定型'),
            ('混合型', '收益型'),
            ('混合型', '成长收益复合型'),
            ('混合型', '价值增长型'),
            ('混合型', '增长型'),
            ('混合型', '积极成长型'),
            ('混合型', '平稳型'),
            ('混合型', '创新型'),
            ('混合型', '股债配置型'),
        ],
    },
    'bond_active': {
        'label': '债券-主动',
        'asset_class': 'fixed_income',
        'rules': [
            ('债券型', '债券型'),
            ('债券型', '稳健增长型'),
            ('债券型', '增强型'),
            ('债券型', '强化收益型'),
            ('债券型', '收益型'),
            ('债券型', '增强债券型'),
            ('债券型', '稳定增值型'),
            ('债券型', '优化增强型'),
            ('债券型', '价值型'),
            ('债券型', '优选增长型'),
            ('债券型', '增强收益型'),
            ('债券型', '稳健型'),
            ('债券型', '平稳型'),
            ('债券型', '增利型'),
            ('债券型', '积极配置型'),
            ('债券型', '优选稳健型'),
        ],
    },
    'bond_index': {
        'label': '债券-指数',
        'asset_class': 'fixed_income',
        'rules': [
            ('债券型', '被动指数型'),
            ('债券型', '增强指数型'),
        ],
    },
}

# 统一硬过滤条件
MIN_TRADING_DAYS_3Y = 500
MIN_SHARPE_3Y = 0.0

# 预构建 (fund_type, invest_type) → sub_class 查表，避免逐行 O(n_rules) 遍历
_SUB_CLASS_LOOKUP: dict[tuple[str, str], str] = {}
for _sub_key, _config in SUB_CLASS_CONFIG.items():
    for _ft, _it in _config['rules']:
        _SUB_CLASS_LOOKUP[(_ft, _it)] = _sub_key


def _resolve_sub_class(fund_type: str, invest_type: str) -> str | None:
    """根据 fund_type + invest_type 映射到 sub_class（O(1) 查表）"""
    if pd.isna(fund_type) or pd.isna(invest_type):
        return None
    return _SUB_CLASS_LOOKUP.get((fund_type, invest_type))


def load_latest_factors(latest_date: str | None = None) -> pd.DataFrame:
    """
    加载全量基金的最新一期因子数据，附带基金类型和子类。

    Args:
        latest_date: 指定 calc_date（YYYY-MM-DD），默认取 fund_factor 表最大日期。

    Returns:
        DataFrame with columns: ts_code, calc_date, all factor columns,
        fund_type, invest_type, sub_class, asset_class, sub_class_label, name
    """
    if latest_date is None:
        with engine.connect() as conn:
            latest_date = conn.execute(
                text("SELECT MAX(calc_date) FROM fund_factor")
            ).scalar()
        if latest_date is None:
            raise RuntimeError("fund_factor 表为空，请先运行 run_calc_factors.py")
        latest_date = latest_date.strftime('%Y-%m-%d')

    logger.info(f"加载因子数据，calc_date = {latest_date}")

    with engine.connect() as conn:
        df = pd.read_sql(text("""
            SELECT f.*, b.name, b.fund_type, b.invest_type
            FROM fund_factor f
            JOIN fund_basic b ON f.ts_code = b.ts_code
            WHERE f.calc_date = :calc_date
        """), conn, params={'calc_date': latest_date})

    df['sub_class'] = df.apply(
        lambda row: _resolve_sub_class(row['fund_type'], row['invest_type']), axis=1
    )
    df['asset_class'] = df['sub_class'].map(
        lambda x: SUB_CLASS_CONFIG[x]['asset_class'] if pd.notna(x) else None
    )
    df['sub_class_label'] = df['sub_class'].map(
        lambda x: SUB_CLASS_CONFIG[x]['label'] if pd.notna(x) else None
    )

    eligible = df['sub_class'].notna()
    logger.info(
        f"共 {len(df):,} 只基金，其中参与筛选 {eligible.sum():,} 只，"
        f"其他 {(~eligible).sum():,} 只（不参与筛选）"
    )

    # 按 asset_class / sub_class 统计
    for ac in ['equity', 'fixed_income']:
        n_ac = (df['asset_class'] == ac).sum()
        if n_ac > 0:
            logger.info(f"  {ac}: {n_ac:,} 只")
            sub_counts = df[df['asset_class'] == ac]['sub_class'].value_counts()
            for sub_key, cnt in sub_counts.items():
                label = SUB_CLASS_CONFIG[sub_key]['label']
                logger.info(f"    {label} ({sub_key}): {cnt:,} 只")

    return df


def apply_hard_filters(df: pd.DataFrame) -> pd.DataFrame:
    """
    应用硬过滤条件，返回符合条件的基金。

    过滤条件：
    - trading_days_3y >= MIN_TRADING_DAYS_3Y
    - sharpe_3y >= MIN_SHARPE_3Y
    - max_drawdown_3y 按 sub_class 相对排名，剔除后 20%

    Args:
        df: load_latest_factors() 的输出。

    Returns:
        通过筛选的基金 DataFrame。
    """
    before = len(df)

    # 只保留有 sub_class 的基金
    df = df[df['sub_class'].notna()].copy()
    dropped_noclass = before - len(df)
    if dropped_noclass:
        logger.info(f"  排除无 sub_class: {dropped_noclass:,} 只")

    # 1. 交易日数
    before = len(df)
    df = df[df['trading_days_3y'] >= MIN_TRADING_DAYS_3Y]
    logger.info(f"  交易日数 >= {MIN_TRADING_DAYS_3Y}: 排除 {before - len(df):,} 只，剩余 {len(df):,}")

    # 2. 夏普比率
    before = len(df)
    df = df[df['sharpe_3y'] >= MIN_SHARPE_3Y]
    logger.info(f"  sharpe_3y >= {MIN_SHARPE_3Y}: 排除 {before - len(df):,} 只，剩余 {len(df):,}")

    # 3. 最大回撤（按 sub_class 相对排名，剔除后 20%）
    before = len(df)
    df_list = []
    for sub_key in sorted(df['sub_class'].unique()):
        sub_df = df[df['sub_class'] == sub_key].copy()
        n_class = len(sub_df)
        if n_class == 0:
            continue

        # 按 max_drawdown_3y 升序排名（值越大=回撤越小=越好），保留前 80%
        # rank(pct=True) 返回 0~1，1 表示最大（最好）
        sub_df['dd_rank_pct'] = sub_df['max_drawdown_3y'].rank(pct=True)
        sub_df_pass = sub_df[sub_df['dd_rank_pct'] >= 0.20].copy()
        n_pass = len(sub_df_pass)

        label = SUB_CLASS_CONFIG[sub_key]['label']
        logger.info(f"  {label} ({sub_key}): 回撤排名剔除后 20% → {n_pass:,}/{n_class:,} 通过")
        df_list.append(sub_df_pass)

    if df_list:
        df = pd.concat(df_list, ignore_index=True)
        df.drop(columns=['dd_rank_pct'], inplace=True)
    else:
        df = pd.DataFrame(columns=df.columns)

    logger.info(f"  回撤过滤: 排除 {before - len(df):,} 只，剩余 {len(df):,}")

    logger.info(f"硬过滤完成: 最终 {len(df):,} 只基金入选评分池")
    return df


def screen_funds(latest_date: str | None = None) -> pd.DataFrame:
    """
    执行完整初筛流程：加载因子 → 应用硬过滤 → 返回入选基金。

    Args:
        latest_date: 指定 calc_date，默认取最新。

    Returns:
        通过筛选的基金 DataFrame（含因子 + sub_class + asset_class）。
    """
    logger.info("=== 开始基金初筛 ===")
    df = load_latest_factors(latest_date)
    df = apply_hard_filters(df)
    return df
