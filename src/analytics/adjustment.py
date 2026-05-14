"""
复权净值与日收益率计算模块

基于 fund_nav.unit_nav + fund_div.div_cash 自行计算精确复权因子和日收益率，
不依赖 Tushare 提供的 adj_nav（尤其解决货币基金 adj_nav 不标准的问题）。

核心算法（后向复权因子 / Backward Adjustment）：
    1. 初始 adj_factor = 1.0
    2. 按 nav_date 升序遍历每只基金的净值序列
    3. 若某日有分红除息（ex_date == nav_date 且 div_cash > 0）：
       找到除息前最后一个交易日的 unit_nav（prev_nav）
       adj_factor *= prev_nav / (prev_nav - div_cash)
    4. adj_nav_calc = unit_nav * adj_factor
    5. daily_return = adj_nav_calc_today / adj_nav_calc_yesterday - 1

该算法保证分红前后复权净值连续，日收益率不受分红事件干扰。

特殊处理：
    - 货币基金（fund_type = '货币市场型'）：unit_nav 恒为 1，adj_nav 为 NULL，
      日收益率优先取 adj_nav/10000（Tushare 对货币基金 adj_nav 返回万份收益），
      若 adj_nav 不可用则尝试 accum_nav.pct_change() 近似，否则取 0。
    - 无分红记录的基金：adj_factor 始终为 1.0。
"""
import logging
import pandas as pd
import numpy as np
from typing import Tuple, Optional
from sqlalchemy import text
from tqdm import tqdm

from src.database.database import engine
from src.database.models import FundReturn
from src.database.utils import insert_on_conflict_nothing

logger = logging.getLogger('adjustment')


def _calc_adjusted_for_single(
    nav_df: pd.DataFrame,
    div_df: pd.DataFrame
) -> pd.DataFrame:
    """
    对单只基金计算复权因子和日收益率（向量化实现）。

    Args:
        nav_df: 某只基金的净值 DataFrame，必须包含 ``nav_date``, ``unit_nav``,
            可选 ``accum_nav``。已按 ``nav_date`` 升序排列。
        div_df: 同只基金的分红 DataFrame，必须包含 ``ex_date``, ``div_cash``。
            已按 ``ex_date`` 升序排列，且 ``div_cash > 0``。

    Returns:
        pd.DataFrame: 输入 DataFrame 追加 ``adj_factor``, ``adj_nav_calc``,
        ``daily_return`` 三列后的结果。
    """
    nav = nav_df.sort_values('nav_date').copy()

    if nav.empty:
        return nav

    # 没有分红的基金直接返回 unit_nav 作为复权净值
    if div_df.empty:
        nav['adj_factor'] = 1.0
        nav['adj_nav_calc'] = nav['unit_nav'].astype(float)
        nav['daily_return'] = nav['adj_nav_calc'].pct_change()
        return nav

    # 1. 用 merge_asof 为每个分红日找到除息前最近一个交易日的 unit_nav
    #    注意：必须使用 allow_exact_matches=False，确保匹配到的是除息前最后一个交易日
    #    （除息日当天的净值已经是扣除分红后的，不能作为 prev_nav）
    div = div_df.sort_values('ex_date').copy()
    nav_for_merge = nav[['nav_date', 'unit_nav']].copy()

    # merge_asof 要求 key 列同类型
    if not pd.api.types.is_datetime64_any_dtype(nav_for_merge['nav_date']):
        nav_for_merge['nav_date'] = pd.to_datetime(nav_for_merge['nav_date'])
    if not pd.api.types.is_datetime64_any_dtype(div['ex_date']):
        div['ex_date'] = pd.to_datetime(div['ex_date'])

    merged = pd.merge_asof(
        div,
        nav_for_merge,
        left_on='ex_date',
        right_on='nav_date',
        direction='backward',
        allow_exact_matches=False
    )

    # 过滤掉找不到前序净值的异常分红（如基金成立前的历史分红公告）
    valid = merged['unit_nav'].notna() & (merged['unit_nav'] > merged['div_cash'])
    if not valid.all():
        bad = merged[~valid]
        logger.warning(f"  跳过 {len(bad)} 条无效分红（前序净值缺失或 div_cash >= unit_nav）")
        merged = merged[valid]

    if merged.empty:
        nav['adj_factor'] = 1.0
        nav['adj_nav_calc'] = nav['unit_nav'].astype(float)
        nav['daily_return'] = nav['adj_nav_calc'].pct_change()
        return nav

    # 2. 计算每个分红日的复权乘数
    #    同日多笔分红（异常数据），分红金额应相加后统一计算乘数
    merged = merged.groupby('ex_date').agg({
        'unit_nav': 'first',   # 除息前最后一个交易日的净值（同日相同）
        'div_cash': 'sum'      # 同日多笔分红金额相加
    }).reset_index()
    merged['adj_mult'] = merged['unit_nav'] / (merged['unit_nav'] - merged['div_cash'])

    # 3. 将分红乘数合并回净值表
    if not pd.api.types.is_datetime64_any_dtype(nav['nav_date']):
        nav['nav_date'] = pd.to_datetime(nav['nav_date'])

    nav = nav.merge(
        merged[['ex_date', 'adj_mult']],
        left_on='nav_date',
        right_on='ex_date',
        how='left'
    )
    nav['adj_mult'] = nav['adj_mult'].fillna(1.0)

    # 4. 累积乘积得到复权因子
    nav['adj_factor'] = nav['adj_mult'].cumprod()
    nav['adj_nav_calc'] = nav['unit_nav'].astype(float) * nav['adj_factor']

    # 5. 日收益率
    nav['daily_return'] = nav['adj_nav_calc'].pct_change()

    # 清理临时列
    nav = nav.drop(columns=['ex_date', 'adj_mult'], errors='ignore')

    return nav


def calc_adjusted_returns(
    batch_size: int = 500,
    fund_type_filter: Optional[str] = None
) -> None:
    """
    批量计算全量基金的复权净值和日收益率，结果写入 ``fund_return`` 表。

    处理流程：
    1. 从 ``fund_basic`` 获取基金代码列表；
    2. 分批读取 ``fund_nav`` 和 ``fund_div``；
    3. 对每只基金调用 ``_calc_adjusted_for_single`` 向量化计算；
    4. 将结果追加写入 ``fund_return`` 表（``ON CONFLICT DO NOTHING``）。

    Args:
        batch_size: 每批处理的基金数量。默认 500，可根据内存调整。
        fund_type_filter: 若指定，仅处理该类型的基金（如 ``'股票型'``）。
            默认 ``None`` 处理全部非货币基金 + 货币基金（分别走不同逻辑）。
    """
    logger.info("=== 开始计算复权净值与日收益率 ===")

    # 0. 创建 fund_return 表（如不存在）
    _create_fund_return_table()

    # 1. 获取基金代码列表
    with engine.connect() as conn:
        if fund_type_filter:
            codes = pd.read_sql(
                text("SELECT ts_code FROM fund_basic WHERE fund_type = :ft ORDER BY ts_code"),
                conn,
                params={'ft': fund_type_filter}
            )['ts_code'].tolist()
        else:
            codes = pd.read_sql(
                text("SELECT ts_code FROM fund_basic ORDER BY ts_code"),
                conn
            )['ts_code'].tolist()

    logger.info(f"共 {len(codes):,} 只基金待处理，分批大小 {batch_size}")

    total_rows = 0

    for i in tqdm(range(0, len(codes), batch_size), desc="计算复权净值"):
        batch_codes = codes[i:i + batch_size]

        # 2. 读取该批基金的净值
        with engine.connect() as conn:
            nav = pd.read_sql(
                text("""
                    SELECT n.ts_code, n.nav_date, n.unit_nav, n.accum_nav, n.adj_nav, b.fund_type
                    FROM fund_nav n
                    JOIN fund_basic b ON n.ts_code = b.ts_code
                    WHERE n.ts_code = ANY(:codes)
                    ORDER BY n.ts_code, n.nav_date
                """),
                conn,
                params={'codes': batch_codes}
            )

            div = pd.read_sql(
                text("""
                    SELECT ts_code, ex_date, div_cash
                    FROM fund_div
                    WHERE ts_code = ANY(:codes) AND div_cash > 0
                    ORDER BY ts_code, ex_date
                """),
                conn,
                params={'codes': batch_codes}
            )

        if nav.empty:
            continue

        # 3. 按基金分组计算
        results = []

        for ts_code, group_nav in nav.groupby('ts_code'):
            group_div = div[div['ts_code'] == ts_code]
            fund_type = group_nav['fund_type'].iloc[0]

            try:
                if fund_type == '货币市场型':
                    # 货币基金：unit_nav 恒为 1，Tushare 的 adj_nav 返回万份收益
                    calc = group_nav.sort_values('nav_date').copy()
                    calc['adj_factor'] = 1.0
                    calc['adj_nav_calc'] = 1.0

                    # Tushare 对货币基金 adj_nav 返回万份收益累计值（如 10000, 10000.6）
                    # daily_return = 当日万份收益 / 10000 = diff(adj_nav) / 10000
                    if 'adj_nav' in calc.columns and calc['adj_nav'].notna().any():
                        calc['daily_return'] = (calc['adj_nav'].diff() / 10000).astype(float)
                    elif calc['accum_nav'].notna().any():
                        # fallback：用 accum_nav 的日变化近似
                        calc['daily_return'] = calc['accum_nav'].astype(float).pct_change()
                    else:
                        calc['daily_return'] = 0.0
                else:
                    calc = _calc_adjusted_for_single(
                        group_nav[['ts_code', 'nav_date', 'unit_nav', 'accum_nav']],
                        group_div[['ts_code', 'ex_date', 'div_cash']]
                    )

                # 只保留需要入库的列
                calc = calc[['ts_code', 'nav_date', 'unit_nav', 'accum_nav',
                             'adj_factor', 'adj_nav_calc', 'daily_return']].copy()
                results.append(calc)
            except Exception as e:
                logger.error(f"计算 {ts_code} 失败: {e}")
                continue

        if not results:
            continue

        df_to_write = pd.concat(results, ignore_index=True)

        # 强制类型转换：避免因不同基金推断类型不同导致 object 列
        numeric_cols = ['unit_nav', 'accum_nav', 'adj_factor', 'adj_nav_calc', 'daily_return']
        for col in numeric_cols:
            df_to_write[col] = pd.to_numeric(df_to_write[col], errors='coerce')
        df_to_write['nav_date'] = pd.to_datetime(df_to_write['nav_date'], errors='coerce')
        df_to_write = df_to_write.dropna(subset=['ts_code', 'nav_date'])

        if df_to_write.empty:
            continue

        # 4. 写入数据库：先写入临时表，再用 SQL ON CONFLICT DO NOTHING 迁移
        # （避免 pandas to_sql 自定义 method 与 SQLAlchemy 2.0 大数据块不兼容）
        df_to_write.to_sql(
            'fund_return_temp',
            engine,
            if_exists='replace',
            index=False,
            chunksize=5000
        )
        with engine.begin() as conn:
            migrated = conn.execute(text("""
                INSERT INTO fund_return
                SELECT ts_code, nav_date, unit_nav, accum_nav, adj_factor, adj_nav_calc, daily_return
                FROM fund_return_temp
                ON CONFLICT (ts_code, nav_date) DO NOTHING
            """)).rowcount
        total_rows += migrated
        logger.info(f"  批次 {i//batch_size + 1}: 写入 {migrated:,} 条新记录，累计 {total_rows:,}")

    logger.info(f"=== 复权净值计算完成，共写入 {total_rows:,} 条 ===")


def _create_fund_return_table() -> None:
    """创建 fund_return 表（如果不存在），使用 ORM 定义保证与 models.py 一致。"""
    FundReturn.__table__.create(engine, checkfirst=True)
    logger.info("fund_return 表已就绪")
