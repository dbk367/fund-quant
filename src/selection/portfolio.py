"""
月度候选池生成与导出模块

从评分结果中按 sub_class 取 Top-N，再汇总为 asset_class 层面的候选池。
权益类总共 Top 20 / 固收类总共 Top 10，按各 sub_class 经过 screening 后的存活数量比例分配配额。
"""
import logging
import os
from datetime import datetime

import pandas as pd

from src.selection.screening import screen_funds, SUB_CLASS_CONFIG
from src.selection.scoring import calculate_composite_score

logger = logging.getLogger('portfolio')

# 默认每类选取数量（按 asset_class 设总量）
DEFAULT_TOP_N = {
    'equity': 20,
    'fixed_income': 10,
}

# 输出目录
DEFAULT_OUTPUT_DIR = 'data/portfolios'


def _allocate_top_n(screened_df: pd.DataFrame, asset_class: str, total_n: int) -> dict[str, int]:
    """
    按各 sub_class 的存活数量比例分配配额。

    策略：
    1. 每个有基金的 sub_class 至少分配 1 只（如果 total_n 足够）
    2. 剩余名额按数量比例分配
    3. 最后处理舍入误差，将多余名额给实际数量最多的 sub_class
    """
    sub_counts = screened_df[screened_df['asset_class'] == asset_class]['sub_class'].value_counts().sort_values(ascending=False)
    n_sub = len(sub_counts)
    if n_sub == 0:
        return {}

    # 先保证每个 sub_class 至少 1 只
    base = 1 if total_n >= n_sub else 0
    allocations = {sub: base for sub in sub_counts.index}
    remaining = total_n - sum(allocations.values())

    # 剩余名额按数量比例分配
    if remaining > 0:
        total = sub_counts.sum()
        for sub, count in sub_counts.items():
            extra = int(remaining * count / total)
            allocations[sub] += extra

        # 处理舍入误差：剩余名额给实际数量/已分配比例最高的
        diff = total_n - sum(allocations.values())
        for sub in sub_counts.index:
            if diff <= 0:
                break
            max_extra = sub_counts[sub] - allocations[sub]
            if max_extra > 0:
                take = min(diff, max_extra)
                allocations[sub] += take
                diff -= take

    return allocations


def generate_monthly_portfolio(
    top_n: dict | None = None,
    latest_date: str | None = None,
    output: str | None = None,
) -> pd.DataFrame:
    """
    执行完整的月度选基流程：初筛 → 评分 → 排名 → 选 Top-N → 导出 CSV。

    Args:
        top_n: 每类选取数量，如 {'equity': 20, 'fixed_income': 10}。
        latest_date: 指定 calc_date，默认取最新。
        output: 输出 CSV 路径，默认自动生成到 data/portfolios/。

    Returns:
        包含所有入选基金的 DataFrame（含评分和排名列）。
    """
    if top_n is None:
        top_n = DEFAULT_TOP_N

    logger.info("=" * 60)
    logger.info("  月度基金候选池生成")
    logger.info("=" * 60)

    # 1. 初筛
    screened = screen_funds(latest_date)
    n_total = len(screened)
    logger.info(f"初筛通过: {n_total:,} 只")

    # 按 asset_class / sub_class 统计
    for asset_key in ['equity', 'fixed_income']:
        n_class = (screened['asset_class'] == asset_key).sum()
        logger.info(f"  {asset_key}: {n_class:,} 只")
        sub_counts = screened[screened['asset_class'] == asset_key]['sub_class'].value_counts()
        for sub_key, cnt in sub_counts.items():
            label = SUB_CLASS_CONFIG.get(sub_key, {}).get('label', sub_key)
            logger.info(f"    {label} ({sub_key}): {cnt:,} 只")

    # 2. 评分
    scored = calculate_composite_score(screened)

    # 3. 选 Top-N（按 asset_class 总量，sub_class 比例分配）
    picks = []
    for asset_key, total_pick in top_n.items():
        asset_df = scored[scored['asset_class'] == asset_key]
        if asset_df.empty:
            logger.warning(f"{asset_key} 无入选基金")
            continue

        # 计算各 sub_class 配额
        allocations = _allocate_top_n(screened, asset_key, total_pick)
        logger.info(f"{asset_key} 总量 Top {total_pick}，配额分配: {allocations}")

        for sub_key, n_pick in allocations.items():
            sub_df = asset_df[asset_df['sub_class'] == sub_key]
            if sub_df.empty:
                continue
            actual_n = min(n_pick, len(sub_df))
            if actual_n < n_pick:
                logger.warning(f"  {sub_key} 配额 {n_pick}，但评分后仅 {len(sub_df)} 只可用，实取 {actual_n}")
            top_picks = sub_df.head(actual_n)
            picks.append(top_picks)
            label = SUB_CLASS_CONFIG.get(sub_key, {}).get('label', sub_key)
            logger.info(
                f"  {label} ({sub_key}) Top {actual_n}: "
                f"score [{top_picks['composite_score'].min():.2f}, {top_picks['composite_score'].max():.2f}]"
            )

    if not picks:
        logger.warning("无任何入选基金")
        return pd.DataFrame()

    portfolio = pd.concat(picks, ignore_index=True)

    # 4. 导出
    if output is None:
        os.makedirs(DEFAULT_OUTPUT_DIR, exist_ok=True)
        calc_date = portfolio['calc_date'].iloc[0]
        if hasattr(calc_date, 'strftime'):
            date_str = calc_date.strftime('%Y%m%d')
        else:
            date_str = str(calc_date).replace('-', '')
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output = os.path.join(
            DEFAULT_OUTPUT_DIR,
            f'portfolio_{date_str}_{timestamp}.csv'
        )

    # 精简输出列
    output_cols = [
        'ts_code', 'name', 'fund_type', 'invest_type', 'sub_class', 'sub_class_label',
        'asset_class',
        'score_rank', 'composite_score', 'score_percentile',
        'sharpe_3y', 'calmar_3y', 'ret_3y', 'ret_1y',
        'max_drawdown_3y', 'volatility_3y',
        'win_rate_3y', 'ret_first_2y_cum',
        'momentum_accel', 'composite_momentum',
        'trading_days_3y',
        'momentum_20d', 'sharpe_ratio',
    ]
    available_cols = [c for c in output_cols if c in portfolio.columns]
    portfolio[available_cols].to_csv(output, index=False, encoding='utf-8-sig')

    logger.info(f"候选池已导出: {output}")
    logger.info(f"共 {len(portfolio)} 只基金 ({len(picks)} 个子类)")

    return portfolio


def get_latest_portfolio() -> pd.DataFrame | None:
    """
    便捷函数：快速获取最新一期候选池（不导出文件）。

    Returns:
        候选池 DataFrame，若无可评分基金则返回 None。
    """
    screened = screen_funds()
    if screened.empty:
        return None

    scored = calculate_composite_score(screened)
    if scored.empty:
        return None

    picks = []
    for asset_key, total_pick in DEFAULT_TOP_N.items():
        asset_df = scored[scored['asset_class'] == asset_key]
        if asset_df.empty:
            continue

        allocations = _allocate_top_n(screened, asset_key, total_pick)
        for sub_key, n_pick in allocations.items():
            sub_df = asset_df[asset_df['sub_class'] == sub_key]
            if not sub_df.empty:
                picks.append(sub_df.head(min(n_pick, len(sub_df))))

    if not picks:
        return None

    return pd.concat(picks, ignore_index=True)
