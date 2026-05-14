"""
Tushare Pro API 封装模块

该模块提供了对 Tushare Pro 数据接口的线程安全、限速、重试封装。
所有 API 函数均通过 `pro_api_method` 装饰器自动获得以下能力：
- 全局单例 API 实例管理（线程安全）
- 自动 API 调用频率控制（限速）
- 失败自动重试（指数退避）
- 空结果自动转为空 DataFrame

使用方式:
    from src.data_ingestion.tushare_api import fund_nav, fund_basic
    df = fund_nav(ts_code='000001.OF', start_date='20240101', end_date='20241231')

环境依赖:
    需在项目根目录的 .env 文件中配置 TUSHARE_TOKEN。
"""
import os
import time
import logging
import threading
import pandas as pd
import tushare as ts
from dotenv import load_dotenv
from functools import wraps
from typing import Any

# --- 全局单例与线程安全组件 ---

_api: Any = None
_api_lock = threading.Lock()
_throttle_lock = threading.Lock()
_last_call_time: float = 0

logger = logging.getLogger(__name__)


def get_pro_api() -> Any:
    """
    获取全局唯一的 Tushare Pro API 实例（线程安全，双重检查锁定）。

    首次调用时会从环境变量 ``TUSHARE_TOKEN`` 读取 Token 并初始化 ``ts.pro_api()``。
    后续调用直接返回已缓存的实例，避免重复初始化。

    Raises:
        ValueError: 当 .env 文件中未配置 ``TUSHARE_TOKEN`` 时抛出。

    Returns:
        Any: Tushare Pro API 实例对象（tushare.pro.client.DataApi）。
    """
    global _api
    if _api is None:
        with _api_lock:
            if _api is None:
                load_dotenv()
                token = os.getenv("TUSHARE_TOKEN")
                if not token:
                    raise ValueError("未在 .env 文件中找到 TUSHARE_TOKEN")
                _api = ts.pro_api(token)
    return _api


def _throttle(rate_limit: float):
    """
    线程安全的 API 调用频率控制器。

    通过全局锁确保多线程环境下调用间隔不小于 ``rate_limit`` 秒，
    防止触发 Tushare 接口的频次限制。

    Args:
        rate_limit: 两次调用之间的最小间隔（秒）。
    """
    with _throttle_lock:
        global _last_call_time
        elapsed = time.time() - _last_call_time
        if elapsed < rate_limit:
            time.sleep(rate_limit - elapsed)
        _last_call_time = time.time()


def pro_api_method(rate_limit: float = 0.2, max_retries: int = 3, retry_delay: int = 1):
    """
    Tushare API 方法的装饰器工厂，集成了限速、重试和日志功能。

    被装饰的函数签名即为 Tushare Pro 接口的同名方法。装饰器内部：
    1. 调用 ``get_pro_api()`` 获取全局 API 实例；
    2. 通过 ``_throttle`` 控制调用频率；
    3. 失败时按指数退避策略（``retry_delay * 2^attempt``）自动重试；
    4. 将 ``None`` 结果转换为空 ``pd.DataFrame``，方便下游统一处理。

    Args:
        rate_limit: API 调用最小间隔（秒）。默认 0.2 秒（约 5 QPS）。
        max_retries: 最大重试次数。默认 3 次，即总共最多尝试 4 次。
        retry_delay: 首次重试的基础等待秒数。每次重试后翻倍。

    Returns:
        callable: 装饰器函数。
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs) -> pd.DataFrame:
            api = get_pro_api()
            target_method = getattr(api, func.__name__)
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    _throttle(rate_limit)
                    df = target_method(*args, **kwargs)
                    return df if df is not None else pd.DataFrame()
                except Exception as e:
                    last_exception = e
                    logger.warning(f"调用 {func.__name__} 失败 (尝试 {attempt + 1}/{max_retries + 1}): {e}")
                    if attempt < max_retries:
                        sleep_time = retry_delay * (2 ** attempt)
                        logger.info(f"将在 {sleep_time:.1f} 秒后重试...")
                        time.sleep(sleep_time)

            logger.error(f"调用 {func.__name__} 最终失败。")
            raise last_exception
        return wrapper
    return decorator


# --- API 接口封装 ---
# 以下函数仅声明签名，具体调用逻辑由装饰器完成。
# 参数与返回值定义与 Tushare Pro 官方文档保持一致。

@pro_api_method(rate_limit=0.5)
def fund_basic(**kwargs) -> pd.DataFrame:
    """
    获取公募基金基础信息。

    对应 Tushare 接口 ``fund_basic``，返回基金列表、类型、成立日期、
    管理公司、费率等基本信息。

    常用参数:
        market (str): 交易市场，'E' 为场内，'O' 为场外。默认 'E'。
        status (str): 存续状态，'L' 上市，'I' 发行，'D' 退市。可选。

    Returns:
        pd.DataFrame: 基金基础信息表，包含 ``ts_code``、``name``、
        ``fund_type``、``found_date`` 等字段。
    """
    ...


@pro_api_method(rate_limit=0.2)
def fund_nav(**kwargs) -> pd.DataFrame:
    """
    获取公募基金净值数据。

    对应 Tushare 接口 ``fund_nav``，返回单位净值、累计净值、复权净值等。

    常用参数:
        ts_code (str): 基金代码，如 ``'000001.OF'``。支持多代码逗号分隔批量查询。
        start_date (str): 开始日期，格式 ``YYYYMMDD``。
        end_date (str): 结束日期，格式 ``YYYYMMDD``。
        fields (str): 指定返回字段，逗号分隔。默认返回全部。

    Returns:
        pd.DataFrame: 净值数据表，包含 ``ts_code``、``nav_date``、
        ``unit_nav``、``accum_nav``、``adj_nav`` 等字段。
    """
    ...


@pro_api_method(rate_limit=0.5)
def fund_portfolio(**kwargs) -> pd.DataFrame:
    """
    获取公募基金持仓数据。

    对应 Tushare 接口 ``fund_portfolio``，返回基金季报/年报披露的股票持仓明细。

    常用参数:
        ts_code (str): 基金代码。

    Returns:
        pd.DataFrame: 持仓明细表，包含 ``ts_code``、``ann_date``、
        ``symbol``、``mkv``、``amount`` 等字段。
    """
    ...


@pro_api_method(rate_limit=0.5)
def fund_div(**kwargs) -> pd.DataFrame:
    """
    获取公募基金分红数据。

    对应 Tushare 接口 ``fund_div``，返回分红公告日、除息日、分红金额等。

    常用参数:
        ts_code (str): 基金代码。
        ann_date (str): 公告日期，格式 ``YYYYMMDD``。可选。

    Returns:
        pd.DataFrame: 分红记录表，包含 ``ts_code``、``ann_date``、
        ``ex_date``、``div_cash`` 等字段。
    """
    ...


@pro_api_method(rate_limit=0.5)
def fund_manager(**kwargs) -> pd.DataFrame:
    """
    获取公募基金经理数据。

    对应 Tushare 接口 ``fund_manager``，返回基金经理姓名、任职开始/结束日期等。

    常用参数:
        ts_code (str): 基金代码。

    Returns:
        pd.DataFrame: 基金经理表，包含 ``ts_code``、``name``、
        ``begin_date``、``end_date`` 等字段。
    """
    ...


@pro_api_method(rate_limit=0.2)
def index_daily(**kwargs) -> pd.DataFrame:
    """
    获取指数日线行情数据。

    对应 Tushare 接口 ``index_daily``，返回指数开盘价、收盘价、涨跌幅等。

    常用参数:
        ts_code (str): 指数代码，如 ``'000300.SH'``（沪深300）。
        start_date (str): 开始日期，格式 ``YYYYMMDD``。
        end_date (str): 结束日期，格式 ``YYYYMMDD``。

    Returns:
        pd.DataFrame: 指数行情表，包含 ``ts_code``、``trade_date``、
        ``open``、``close``、``high``、``low``、``pct_chg`` 等字段。
    """
    ...


@pro_api_method(rate_limit=0.5)
def fund_share(**kwargs) -> pd.DataFrame:
    """
    获取公募基金份额/规模数据。

    对应 Tushare 接口 ``fund_share``，返回基金总份额、总规模等。

    常用参数:
        ts_code (str): 基金代码，如 ``'000001.OF'``。
        start_date (str): 开始日期，格式 ``YYYYMMDD``。
        end_date (str): 结束日期，格式 ``YYYYMMDD``。
        trade_date (str): 指定交易日期，格式 ``YYYYMMDD``。

    Returns:
        pd.DataFrame: 基金规模表，包含 ``ts_code``、``trade_date``、
        ``fund_type``、``fd_share``、``fund_size`` 等字段。
    """
    ...


@pro_api_method(rate_limit=0.5)
def fund_holder(**kwargs) -> pd.DataFrame:
    """
    获取公募基金持有人结构数据。

    对应 Tushare 接口 ``fund_holder``，返回机构/个人/内部持有份额及比例。

    常用参数:
        ts_code (str): 基金代码，如 ``'000001.OF'``。
        ann_date (str): 公告日期，格式 ``YYYYMMDD``。
        start_date (str): 开始日期，格式 ``YYYYMMDD``。
        end_date (str): 结束日期，格式 ``YYYYMMDD``。

    Returns:
        pd.DataFrame: 持有人结构表，包含 ``ts_code``、``ann_date``、
        ``end_date``、``holder_type``、``hold_num``、``hold_ratio`` 等字段。
    """
    ...
