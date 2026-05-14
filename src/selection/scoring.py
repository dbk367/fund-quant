"""
基金综合评分模块 — Z-Score 标准化 + 加权综合得分

核心原则：
1. 跨子类不能混池评分（因子分布差异大）
2. Z-Score 标准化消除量纲差异后再加权
3. 进攻型/防守型双轨权重（权益类偏风险调整后收益+动量，固收类专注长期平滑度）

进攻型权重（权益类 9 因子）— 风险端 0.50 / 收益端 0.30 / 动量端 0.20：
- sharpe_3y:          0.15  (方向: ↑)  风险端
- calmar_3y:          0.15  (方向: ↑)  风险端
- max_drawdown_3y:    0.10  (方向: ↓)  风险端
- volatility_3y:      0.10  (方向: ↓)  风险端
- ret_3y:             0.10  (方向: ↑)  收益端
- ret_first_2y_cum:   0.10  (方向: ↑)  底子端
- win_rate_3y:        0.10  (方向: ↑)  收益端
- composite_momentum: 0.10  (方向: ↑)  动量端
- momentum_accel:     0.10  (方向: ↑)  动量端

防守型权重（固收类 6 因子）— 不加入任何动量指标：
- sharpe_3y:          0.30  (方向: ↑)
- calmar_3y:          0.25  (方向: ↑)
- max_drawdown_3y:    0.15  (方向: ↓)
- ret_3y:             0.10  (方向: ↑)
- ret_first_2y_cum:   0.10  (方向: ↑)
- win_rate_3y:        0.10  (方向: ↑)

方向处理：↓ 指标取负值后参与 Z-Score，使 Z-Score 高永远 = 好。
"""
import logging
import numpy as np
import pandas as pd

from src.selection.screening import SUB_CLASS_CONFIG

logger = logging.getLogger('scoring')

# 进攻型权重（权益类）
OFFENSIVE_WEIGHTS = {
    'sharpe_3y': 0.15,
    'calmar_3y': 0.15,
    'max_drawdown_3y': 0.10,
    'volatility_3y': 0.10,
    'ret_3y': 0.10,
    'ret_first_2y_cum': 0.10,
    'win_rate_3y': 0.10,
    'composite_momentum': 0.10,
    'momentum_accel': 0.10,
}

# 防守型权重（固收类）
DEFENSIVE_WEIGHTS = {
    'sharpe_3y': 0.30,
    'calmar_3y': 0.25,
    'max_drawdown_3y': 0.15,
    'ret_3y': 0.10,
    'ret_first_2y_cum': 0.10,
    'win_rate_3y': 0.10,
}

# 指标方向：1 = 越高越好，-1 = 越低越好
METRIC_DIRECTION = {
    'sharpe_3y': 1,
    'calmar_3y': 1,
    'max_drawdown_3y': -1,
    'volatility_3y': -1,
    'ret_3y': 1,
    'ret_first_2y_cum': 1,
    'win_rate_3y': 1,
    'composite_momentum': 1,
    'momentum_accel': 1,
}

# Z-Score 截断（防止极端值主导分布）
ZSCORE_CLIP = 3.0


def _get_weights(asset_class: str) -> dict:
    """根据 asset_class 返回对应权重表。"""
    if asset_class == 'fixed_income':
        return DEFENSIVE_WEIGHTS
    return OFFENSIVE_WEIGHTS


def _get_required_metrics() -> list:
    """返回所有可能需要评分的指标列名（进攻+防守的并集）。"""
    return list(set(OFFENSIVE_WEIGHTS.keys()) | set(DEFENSIVE_WEIGHTS.keys()))


def _prepare_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """
    准备评分所需的原始指标，处理缺失值和极端值。
    """
    df = df.copy()

    # 确保所有评分指标存在
    required = _get_required_metrics()
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise KeyError(f"缺少评分指标列: {missing}")

    for col in required:
        df[col] = pd.to_numeric(df[col], errors='coerce')

    # 按 asset_class 分别过滤（固收类不要求动量指标）
    keep_mask = pd.Series(True, index=df.index)
    for ac in df['asset_class'].unique():
        weights = _get_weights(ac)
        ac_required = [c for c in weights if c in df.columns]
        ac_mask = df['asset_class'] == ac
        keep_mask &= ~(ac_mask & df[ac_required].isna().any(axis=1))
    df = df[keep_mask]

    logger.info(f"有效评分样本: {len(df):,} 只基金")

    return df


def _zscore_normalize(df: pd.DataFrame, sub_class: str, metrics: list) -> pd.DataFrame:
    """
    对单个子类内的基金做截面 Z-Score 标准化。

    方向处理：↓ 指标先取负再算 Z-Score，统一为 Z-Score 高 = 好。
    极端值截断到 [-ZSCORE_CLIP, ZSCORE_CLIP]。
    """
    z = pd.DataFrame(index=df.index)

    for col in metrics:
        raw = df[col].copy()
        # 方向调整：↓ 指标取负
        if METRIC_DIRECTION[col] == -1:
            raw = -raw
        mean_val = raw.mean()
        std_val = raw.std(ddof=0)  # 总体标准差（截面标准化用 ddof=0 更合理）
        if std_val == 0 or np.isnan(std_val):
            z[col] = 0.0
        else:
            z[col] = ((raw - mean_val) / std_val).clip(-ZSCORE_CLIP, ZSCORE_CLIP).fillna(0)

    n_funds = len(df)
    label = SUB_CLASS_CONFIG.get(sub_class, {}).get('label', sub_class)
    logger.info(
        f"  {label} ({sub_class}): {n_funds:,} 只基金完成 Z-Score 标准化，"
        f"sharpe=[{z['sharpe_3y'].min():.2f}, {z['sharpe_3y'].max():.2f}], "
        f"calmar=[{z['calmar_3y'].min():.2f}, {z['calmar_3y'].max():.2f}]"
    )

    return z


def calculate_composite_score(df: pd.DataFrame) -> pd.DataFrame:
    """
    对已通过硬筛选的基金计算综合评分。

    流程：
    1. 准备指标
    2. 按 sub_class 分别做 Z-Score 标准化
    3. 按 asset_class 适用进攻型/防守型权重，加权求和
    4. 在 sub_class 内百分位排名

    Args:
        df: apply_hard_filters() 输出的 DataFrame，含 sub_class / asset_class 列。

    Returns:
        追加 composite_score / score_rank / score_percentile 的 DataFrame，
        按 sub_class + score_rank 排序（1=最佳）。
    """
    logger.info("=== 开始综合评分 ===")

    df = _prepare_metrics(df)
    if df.empty:
        logger.warning("无有效评分样本")
        return df

    results = []

    for sub_key in sorted(df['sub_class'].unique()):
        sub_df = df[df['sub_class'] == sub_key].copy()
        if len(sub_df) < 3:
            logger.warning(f"{sub_key} 样本量不足 ({len(sub_df)})，跳过 Z-Score")
            sub_df['composite_score'] = np.nan
            results.append(sub_df)
            continue

        # 确定该子类适用的权重和指标
        asset_class = sub_df['asset_class'].iloc[0]
        weights = _get_weights(asset_class)
        metrics = list(weights.keys())

        z = _zscore_normalize(sub_df, sub_key, metrics)

        # 加权求和
        sub_df['composite_score'] = sum(
            z[col] * weight for col, weight in weights.items()
        )

        results.append(sub_df)

    df = pd.concat(results, ignore_index=True)

    # 百分位排名（0-100），按 sub_class 分组
    df['score_percentile'] = df.groupby('sub_class')['composite_score'].rank(
        pct=True
    ) * 100

    # 整数排名（1=最佳）
    df['score_rank'] = df.groupby('sub_class')['composite_score'].rank(
        ascending=False, method='min'
    ).astype(int)

    df = df.sort_values(['sub_class', 'score_rank'])

    logger.info(
        f"评分完成: {len(df):,} 只基金，"
        f"score 范围 [{df['composite_score'].min():.2f}, {df['composite_score'].max():.2f}]"
    )
    return df
