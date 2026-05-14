"""
数据校验层：在写入数据库前对 DataFrame 进行质量检查与清洗

该模块为每张业务表定义了独立的校验规则，在 ``DataUpdater`` 调用 ``to_sql`` 之前
自动执行，用于拦截 Tushare 数据源可能返回的脏数据（如 unit_nav=0、重复记录、
超出合理范围的数值等）。

核心组件：
- ``ValidationReport`` — 单次校验结果报告，记录原始/清洗后行数、警告和错误信息。
- ``validate(df, table_name)`` — 统一入口，根据表名自动路由到对应的校验器。

支持校验的表：
- ``fund_nav`` — 净值非空、数值范围 > 0、主键去重（优先保留 unit_nav ≠ 0）
- ``fund_div`` — 分红金额 ≥ 0 且 ≤ 20、关键日期非空
- ``fund_basic`` — ts_code 非空、status ∈ {'L', 'I', 'D'}
- ``index_daily`` — 价格 > 0、涨跌幅在 ±30% 内
- ``fund_portfolio`` — 关键字段非空
- ``fund_manager`` — 姓名和任职日期非空

使用方式:
    from src.data_ingestion.data_validation import validate
    df_clean, report = validate(df_raw, 'fund_nav')
    if report.removed_rows > 0:
        print(report)
"""
import logging
import pandas as pd
from typing import Tuple, List, Dict, Any

logger = logging.getLogger('data_validation')


class ValidationReport:
    """
    单次数据校验报告。

    记录某张表在一次 ``validate`` 调用中的原始行数、清洗后行数、
    剔除行数，以及过程中产生的所有警告和错误信息。

    Attributes:
        table_name (str): 被校验的表名。
        original_rows (int): 校验前的原始行数。
        cleaned_rows (int): 校验后的保留行数。
        removed_rows (int): 被剔除的行数（``original_rows - cleaned_rows``）。
        warnings (List[str]): 警告信息列表（如字段空值、范围超限等）。
        errors (List[str]): 错误信息列表（当前预留）。
    """

    def __init__(self, table_name: str, original_rows: int):
        """
        初始化校验报告。

        Args:
            table_name: 被校验的表名，用于日志前缀。
            original_rows: 传入 DataFrame 的原始行数。
        """
        self.table_name = table_name
        self.original_rows = original_rows
        self.cleaned_rows = original_rows
        self.removed_rows = 0
        self.warnings: List[str] = []
        self.errors: List[str] = []

    def add_warning(self, msg: str):
        """添加一条警告信息，并同步输出到日志（WARNING 级别）。"""
        self.warnings.append(msg)
        logger.warning(f"[{self.table_name}] {msg}")

    def add_error(self, msg: str):
        """添加一条错误信息，并同步输出到日志（ERROR 级别）。"""
        self.errors.append(msg)
        logger.error(f"[{self.table_name}] {msg}")

    def set_cleaned(self, cleaned_rows: int):
        """
        设置清洗后的最终行数，并自动计算 ``removed_rows``。

        Args:
            cleaned_rows: 校验后保留的行数。
        """
        self.cleaned_rows = cleaned_rows
        self.removed_rows = self.original_rows - cleaned_rows

    def __str__(self):
        """生成人类可读的多行报告字符串。"""
        lines = [
            f"  表: {self.table_name}",
            f"  原始: {self.original_rows} 条, 清洗后: {self.cleaned_rows} 条, 剔除: {self.removed_rows} 条",
        ]
        if self.warnings:
            lines.append(f"  警告 ({len(self.warnings)}):")
            for w in self.warnings[:5]:
                lines.append(f"    - {w}")
            if len(self.warnings) > 5:
                lines.append(f"    ... 等共 {len(self.warnings)} 条")
        if self.errors:
            lines.append(f"  错误 ({len(self.errors)}):")
            for e in self.errors[:5]:
                lines.append(f"    - {e}")
            if len(self.errors) > 5:
                lines.append(f"    ... 等共 {len(self.errors)} 条")
        return "\n".join(lines)


def _check_non_null(df: pd.DataFrame, cols: List[str], report: ValidationReport) -> pd.DataFrame:
    """
    检查关键字段不得为空，为空则删除整行。

    对 ``cols`` 列表中的每一列，若该列存在于 DataFrame 中且存在空值，
    则记录警告并将对应行剔除。

    Args:
        df: 待检查的 DataFrame。
        cols: 关键字段名列表。
        report: 用于记录警告的 ``ValidationReport`` 实例。

    Returns:
        pd.DataFrame: 剔除空值行后的 DataFrame。
    """
    for col in cols:
        if col in df.columns:
            null_mask = df[col].isna()
            null_count = null_mask.sum()
            if null_count > 0:
                report.add_warning(f"字段 '{col}' 有 {null_count} 条空值，已剔除")
                df = df[~null_mask]
    return df


def _check_numeric_range(df: pd.DataFrame, col: str, min_val: float, max_val: float,
                         report: ValidationReport) -> pd.DataFrame:
    """
    检查数值字段是否在合理范围内，超出范围则删除整行。

    仅对非空值进行校验，``NaN`` 不会触发范围检查（由 ``_check_non_null`` 处理）。

    Args:
        df: 待检查的 DataFrame。
        col: 数值字段名。
        min_val: 允许的最小值（含）。
        max_val: 允许的最大值（含）。
        report: 用于记录警告的 ``ValidationReport`` 实例。

    Returns:
        pd.DataFrame: 剔除越界行后的 DataFrame。
    """
    if col not in df.columns:
        return df
    valid_mask = df[col].notna()
    out_of_range = valid_mask & ((df[col] < min_val) | (df[col] > max_val))
    out_count = out_of_range.sum()
    if out_count > 0:
        report.add_warning(
            f"字段 '{col}' 有 {out_count} 条超出范围 [{min_val}, {max_val}]，已剔除"
        )
        df = df[~out_of_range]
    return df


def _check_categorical(df: pd.DataFrame, col: str, allowed: List[str],
                       report: ValidationReport) -> pd.DataFrame:
    """
    检查分类字段取值是否在允许列表内，非法值删除整行。

    Args:
        df: 待检查的 DataFrame。
        col: 分类字段名。
        allowed: 允许的取值列表。
        report: 用于记录警告的 ``ValidationReport`` 实例。

    Returns:
        pd.DataFrame: 剔除非法值行后的 DataFrame。
    """
    if col not in df.columns:
        return df
    invalid_mask = df[col].notna() & ~df[col].isin(allowed)
    invalid_count = invalid_mask.sum()
    if invalid_count > 0:
        bad_values = df.loc[invalid_mask, col].unique()[:5]
        report.add_warning(
            f"字段 '{col}' 有 {invalid_count} 条非法值 (如 {list(bad_values)})，已剔除"
        )
        df = df[~invalid_mask]
    return df


def _deduplicate(df: pd.DataFrame, subset: List[str], report: ValidationReport) -> pd.DataFrame:
    """
    按指定列去重，保留第一条。

    针对 ``fund_nav`` 表有特殊处理：若存在 ``unit_nav`` 列，
    会优先排序保留 ``unit_nav ≠ 0`` 的记录（Tushare 偶发返回 0 脏数据），
    然后再按 ``subset`` 去重。

    Args:
        df: 待去重的 DataFrame。
        subset: 用于判断重复的主键列名列表。
        report: 用于记录警告的 ``ValidationReport`` 实例。

    Returns:
        pd.DataFrame: 去重后的 DataFrame。
    """
    dup_count = df.duplicated(subset=subset, keep=False).sum()
    if dup_count > 0:
        if 'unit_nav' in df.columns:
            sort_col = '__fv_sort_key__'
            df[sort_col] = df['unit_nav'].fillna(0).apply(lambda x: 0 if x == 0 else 1)
            df.sort_values(sort_col, ascending=False, inplace=True)
            df.drop_duplicates(subset=subset, keep='first', inplace=True)
            df.drop(columns=sort_col, inplace=True)
        else:
            df.drop_duplicates(subset=subset, keep='first', inplace=True)
        remaining_dups = df.duplicated(subset=subset, keep=False).sum()
        removed = dup_count - remaining_dups
        report.add_warning(f"主键 {subset} 发现 {dup_count} 条重复/脏数据，已清理 {removed} 条")
    return df


# ---------------------------------------------------------------------------
# 各表专用校验函数
# ---------------------------------------------------------------------------

def validate_fund_nav(df: pd.DataFrame) -> Tuple[pd.DataFrame, ValidationReport]:
    """
    ``fund_nav`` 表专用校验器。

    规则：
    1. ``ts_code``、``nav_date``、``unit_nav``、``accum_nav`` 不得为空；
    2. ``unit_nav``、``accum_nav``、``adj_nav`` 必须 > 0.0001 且 ≤ 1000；
    3. 按 ``(ts_code, nav_date)`` 去重，优先保留 ``unit_nav ≠ 0`` 的记录。

    Args:
        df: Tushare ``fund_nav`` 接口返回的原始 DataFrame。

    Returns:
        Tuple[pd.DataFrame, ValidationReport]: 清洗后的 DataFrame 和校验报告。
    """
    report = ValidationReport('fund_nav', len(df))
    if df.empty:
        return df, report

    df = _check_non_null(df, ['ts_code', 'nav_date', 'unit_nav', 'accum_nav'], report)
    df = _check_numeric_range(df, 'unit_nav', 0.0001, 1000, report)
    df = _check_numeric_range(df, 'accum_nav', 0.0001, 1000, report)
    if 'adj_nav' in df.columns:
        df = _check_numeric_range(df, 'adj_nav', 0.0001, 1000, report)
    df = _deduplicate(df, ['ts_code', 'nav_date'], report)

    report.set_cleaned(len(df))
    return df, report


def validate_fund_div(df: pd.DataFrame) -> Tuple[pd.DataFrame, ValidationReport]:
    """
    ``fund_div`` 表专用校验器。

    规则：
    1. ``ts_code``、``ann_date``、``ex_date`` 不得为空；
    2. ``div_cash`` 必须 ≥ 0 且 ≤ 20（超出此范围视为异常分红）；
    3. 按 ``(ts_code, ann_date, ex_date)`` 去重。

    Args:
        df: Tushare ``fund_div`` 接口返回的原始 DataFrame。

    Returns:
        Tuple[pd.DataFrame, ValidationReport]: 清洗后的 DataFrame 和校验报告。
    """
    report = ValidationReport('fund_div', len(df))
    if df.empty:
        return df, report

    df = _check_non_null(df, ['ts_code', 'ann_date', 'ex_date'], report)
    df = _check_numeric_range(df, 'div_cash', 0, 20, report)
    df = _deduplicate(df, ['ts_code', 'ann_date', 'ex_date'], report)

    report.set_cleaned(len(df))
    return df, report


def validate_fund_basic(df: pd.DataFrame) -> Tuple[pd.DataFrame, ValidationReport]:
    """
    ``fund_basic`` 表专用校验器。

    规则：
    1. ``ts_code`` 不得为空；
    2. ``status`` 必须是 ``'L'``（上市）、``'I'``（发行）或 ``'D'``（退市）；
    3. 按 ``ts_code`` 去重。

    Args:
        df: Tushare ``fund_basic`` 接口返回的原始 DataFrame。

    Returns:
        Tuple[pd.DataFrame, ValidationReport]: 清洗后的 DataFrame 和校验报告。
    """
    report = ValidationReport('fund_basic', len(df))
    if df.empty:
        return df, report

    df = _check_non_null(df, ['ts_code'], report)
    df = _check_categorical(df, 'status', ['L', 'I', 'D'], report)
    df = _deduplicate(df, ['ts_code'], report)

    report.set_cleaned(len(df))
    return df, report


def validate_index_daily(df: pd.DataFrame) -> Tuple[pd.DataFrame, ValidationReport]:
    """
    ``index_daily`` 表专用校验器。

    规则：
    1. ``ts_code``、``trade_date``、``close``、``pre_close`` 不得为空；
    2. ``close``、``open``、``high``、``low``、``pre_close`` 必须 > 0.01 且 ≤ 20000；
    3. ``pct_chg``（涨跌幅）必须在 ``[-30%, +30%]`` 范围内；
    4. 按 ``(ts_code, trade_date)`` 去重。

    Args:
        df: Tushare ``index_daily`` 接口返回的原始 DataFrame。

    Returns:
        Tuple[pd.DataFrame, ValidationReport]: 清洗后的 DataFrame 和校验报告。
    """
    report = ValidationReport('index_daily', len(df))
    if df.empty:
        return df, report

    df = _check_non_null(df, ['ts_code', 'trade_date', 'close', 'pre_close'], report)
    df = _check_numeric_range(df, 'close', 0.01, 20000, report)
    df = _check_numeric_range(df, 'open', 0.01, 20000, report)
    df = _check_numeric_range(df, 'high', 0.01, 20000, report)
    df = _check_numeric_range(df, 'low', 0.01, 20000, report)
    df = _check_numeric_range(df, 'pre_close', 0.01, 20000, report)
    if 'pct_chg' in df.columns:
        df = _check_numeric_range(df, 'pct_chg', -30, 30, report)
    df = _deduplicate(df, ['ts_code', 'trade_date'], report)

    report.set_cleaned(len(df))
    return df, report


def validate_fund_portfolio(df: pd.DataFrame) -> Tuple[pd.DataFrame, ValidationReport]:
    """
    ``fund_portfolio`` 表专用校验器。

    规则：
    1. ``ts_code``、``ann_date``、``end_date``、``symbol`` 不得为空；
    2. 按 ``(ts_code, end_date, symbol)`` 去重。

    Args:
        df: Tushare ``fund_portfolio`` 接口返回的原始 DataFrame。

    Returns:
        Tuple[pd.DataFrame, ValidationReport]: 清洗后的 DataFrame 和校验报告。
    """
    report = ValidationReport('fund_portfolio', len(df))
    if df.empty:
        return df, report

    df = _check_non_null(df, ['ts_code', 'ann_date', 'end_date', 'symbol'], report)
    df = _deduplicate(df, ['ts_code', 'end_date', 'symbol'], report)

    report.set_cleaned(len(df))
    return df, report


def validate_fund_manager(df: pd.DataFrame) -> Tuple[pd.DataFrame, ValidationReport]:
    """
    ``fund_manager`` 表专用校验器。

    规则：
    1. ``ts_code``、``name``、``begin_date`` 不得为空；
    2. 按 ``(ts_code, name, begin_date)`` 去重。

    Args:
        df: Tushare ``fund_manager`` 接口返回的原始 DataFrame。

    Returns:
        Tuple[pd.DataFrame, ValidationReport]: 清洗后的 DataFrame 和校验报告。
    """
    report = ValidationReport('fund_manager', len(df))
    if df.empty:
        return df, report

    df = _check_non_null(df, ['ts_code', 'name', 'begin_date'], report)
    df = _deduplicate(df, ['ts_code', 'name', 'begin_date'], report)

    report.set_cleaned(len(df))
    return df, report


# 统一入口映射表：表名 → 校验函数
VALIDATORS: Dict[str, Any] = {
    'fund_nav': validate_fund_nav,
    'fund_div': validate_fund_div,
    'fund_basic': validate_fund_basic,
    'index_daily': validate_index_daily,
    'fund_portfolio': validate_fund_portfolio,
    'fund_manager': validate_fund_manager,
}


def validate(df: pd.DataFrame, table_name: str) -> Tuple[pd.DataFrame, ValidationReport]:
    """
    对指定表的数据进行校验与清洗的统一入口。

    根据 ``table_name`` 自动路由到对应的专用校验器。如果未找到对应校验器，
    则返回原始 DataFrame 并附带一条跳过校验的警告。

    Args:
        df: 待校验的原始 DataFrame。
        table_name: 目标数据库表名，如 ``'fund_nav'``、``'index_daily'``。

    Returns:
        Tuple[pd.DataFrame, ValidationReport]: 清洗后的 DataFrame 和完整校验报告。
    """
    validator = VALIDATORS.get(table_name)
    if validator is None:
        report = ValidationReport(table_name, len(df))
        report.add_warning(f"未找到表 '{table_name}' 的校验器，跳过校验")
        return df, report
    return validator(df)
