"""
PostgreSQL UPSERT 工具函数

提供两个专为 ``pandas.DataFrame.to_sql`` 设计的 ``method`` 参数函数：
- ``insert_on_conflict_nothing`` — 冲突时忽略（适用于 append-only 表，如净值、指数行情）
- ``insert_on_conflict_update`` — 冲突时更新非主键列（适用于需要全量刷新的表，如 fund_basic）

两个函数均支持三级主键探测策略：
1. 从 ``SQLAlchemy Table.primary_key`` 直接读取；
2. 通过 ``sqlalchemy.inspect`` 反射获取；
3. 根据表名硬编码推断（兜底）。

使用方式（在 ``to_sql`` 中传入 method 参数）::

    from src.database.utils import insert_on_conflict_nothing
    df.to_sql(
        'fund_nav', engine, if_exists='append', index=False,
        method=insert_on_conflict_nothing
    )
"""
import logging

from sqlalchemy import inspect
from sqlalchemy.dialects.postgresql import insert

logger = logging.getLogger(__name__)


def _resolve_primary_key(table) -> list:
    """
    解析目标表的主键列名列表。

    采用三级回退策略：
    1. 从 ``table.table.primary_key`` 直接读取；
    2. 通过 ``inspect(table.table)`` 反射获取；
    3. 根据表名字符串进行硬编码匹配。

    Args:
        table: ``pandas.io.sql.SQLTable`` 对象，由 ``to_sql`` 内部传入。

    Returns:
        List[str]: 主键列名列表；若无法解析则返回空列表。
    """
    primary_key_cols = []

    if hasattr(table, 'table') and hasattr(table.table, 'primary_key'):
        primary_key_cols = [c.name for c in table.table.primary_key.columns]

    if not primary_key_cols:
        try:
            inspector = inspect(table.table)
            primary_key_cols = [c.name for c in inspector.primary_key]
        except Exception:
            pass

    if not primary_key_cols:
        table_name = table.table.name if hasattr(table, 'table') else str(table)
        if 'fund_basic' in table_name:
            primary_key_cols = ['ts_code']
        elif 'fund_nav' in table_name:
            primary_key_cols = ['ts_code', 'nav_date']
        elif 'index_daily' in table_name:
            primary_key_cols = ['ts_code', 'trade_date']
        elif 'fund_portfolio' in table_name:
            primary_key_cols = ['ts_code', 'end_date', 'symbol']
        elif 'fund_manager' in table_name:
            primary_key_cols = ['ts_code', 'name', 'begin_date']
        elif 'fund_div' in table_name:
            primary_key_cols = ['ts_code', 'ann_date', 'ex_date']
        elif 'fund_factor' in table_name:
            primary_key_cols = ['ts_code', 'calc_date']
        elif 'fund_return' in table_name:
            primary_key_cols = ['ts_code', 'nav_date']
        elif 'fund_share' in table_name:
            primary_key_cols = ['ts_code', 'trade_date']
        elif 'fund_holder' in table_name:
            primary_key_cols = ['ts_code', 'ann_date', 'holder_type']

    if not primary_key_cols:
        logger.warning(f"无法解析表 {table_name} 的主键，ON CONFLICT 将退化为普通 INSERT")

    return primary_key_cols


def _sanitize_row(keys, row):
    """
    将 pandas to_sql 传入的一行数据转为 SQLAlchemy 友好的字典。

    处理以下边界情况：
    - ``np.nan`` / ``pd.NA`` → ``None``
    - ``pd.Timestamp`` → ``datetime.datetime``
    - ``datetime.date`` → 保持不变（PostgreSQL 可接受）
    """
    d = {}
    for k, v in zip(keys, row):
        if v is None or (isinstance(v, float) and v != v):  # np.nan check
            d[k] = None
        elif hasattr(v, 'to_pydatetime'):
            d[k] = v.to_pydatetime()
        else:
            d[k] = v
    return d


def insert_on_conflict_nothing(table, conn, keys, data_iter):
    """
    批量插入：遇到主键冲突时忽略（``ON CONFLICT DO NOTHING``）。

    专为 ``pandas.DataFrame.to_sql(..., method=insert_on_conflict_nothing)`` 设计。
    适用于净值、指数行情等 append-only 场景，避免重复数据导致写入失败。

    Args:
        table: ``pandas.io.sql.SQLTable`` 对象。
        conn: SQLAlchemy ``Connection`` 或 ``Engine`` 对象。
        keys: 列名列表。
        data_iter: 行数据迭代器（元组形式）。
    """
    data = [_sanitize_row(keys, row) for row in data_iter]
    stmt = insert(table.table).values(data)

    primary_key_cols = _resolve_primary_key(table)

    if not primary_key_cols:
        conn.execute(stmt)
        return

    on_conflict_stmt = stmt.on_conflict_do_nothing(
        index_elements=primary_key_cols
    )
    conn.execute(on_conflict_stmt)


def insert_on_conflict_update(table, conn, keys, data_iter):
    """
    批量插入：遇到主键冲突时更新非主键列（``ON CONFLICT DO UPDATE``）。

    专为 ``pandas.DataFrame.to_sql(..., method=insert_on_conflict_update)`` 设计。
    适用于 ``fund_basic`` 等需要定期全量刷新、同时保留历史数据的表。

    如果表有主键但没有可更新的非主键列（如只有一列），则自动降级为
    ``ON CONFLICT DO NOTHING``。

    Args:
        table: ``pandas.io.sql.SQLTable`` 对象。
        conn: SQLAlchemy ``Connection`` 或 ``Engine`` 对象。
        keys: 列名列表。
        data_iter: 行数据迭代器（元组形式）。
    """
    data = [_sanitize_row(keys, row) for row in data_iter]
    stmt = insert(table.table).values(data)

    primary_key_cols = _resolve_primary_key(table)

    if not primary_key_cols:
        conn.execute(stmt)
        return

    update_dict = {c.name: c for c in stmt.excluded if c.name not in primary_key_cols}

    if primary_key_cols and update_dict:
        on_conflict_stmt = stmt.on_conflict_do_update(
            index_elements=primary_key_cols,
            set_=update_dict
        )
    elif primary_key_cols:
        on_conflict_stmt = stmt.on_conflict_do_nothing(
            index_elements=primary_key_cols
        )
    else:
        on_conflict_stmt = stmt

    conn.execute(on_conflict_stmt)