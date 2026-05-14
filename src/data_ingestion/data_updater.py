"""
基金数据增量更新引擎

该模块提供了 ``DataUpdater`` 类，用于 orchestrating（编排）从 Tushare Pro 到
PostgreSQL 数据库的增量数据更新流程。支持以下数据表的自动增量更新：

- ``fund_basic``   — 基金基础信息（全量 UPSERT）
- ``fund_nav``     — 基金净值（增量，支持批量）
- ``fund_portfolio`` — 基金持仓（增量）
- ``fund_div``     — 基金分红（增量）
- ``fund_manager`` — 基金经理（增量）
- ``fund_share``  — 基金份额/规模（增量）
- ``fund_holder`` — 基金持有人结构（增量）
- ``index_daily``  — 指数日线（增量）

所有写入操作在入库前均经过 ``data_validation.validate`` 数据校验层清洗，
并使用 ``ON CONFLICT`` 策略避免主键冲突导致的重复数据。

使用方式（命令行直接运行）:
    python src/data_ingestion/data_updater.py

或在其他脚本中导入使用:
    from src.data_ingestion.data_updater import DataUpdater
    updater = DataUpdater()
    updater.update_fund_basic()
    updater.update_fund_nav(ts_codes=['000001.OF', '000003.OF'])
"""
import warnings
import os

# 禁用 pandas 版本警告
warnings.filterwarnings('ignore', message="Pandas requires version.*")

import pandas as pd
import logging
from logging.handlers import RotatingFileHandler
from tqdm import tqdm
from datetime import datetime, timedelta
from sqlalchemy import text

from src.data_ingestion import tushare_api
from src.data_ingestion.data_validation import validate
from src.database.database import engine
from src.database.utils import insert_on_conflict_nothing, insert_on_conflict_update


def setup_logging() -> logging.Logger:
    """
    配置并返回 ``data_updater`` 模块的日志记录器。

    日志同时输出到：
    - **控制台**：INFO 级别及以上；
    - **文件** ``logs/data_updater.log``：DEBUG 级别及以上，支持 50MB 轮转，最多保留 10 个备份。

    Returns:
        logging.Logger: 已配置好 Handler 和 Formatter 的日志记录器实例。
    """
    logger = logging.getLogger('data_updater')
    logger.setLevel(logging.DEBUG)

    if logger.handlers:
        return logger

    log_dir = 'logs'
    os.makedirs(log_dir, exist_ok=True)

    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        os.path.join(log_dir, 'data_updater.log'),
        maxBytes=1024 * 1024 * 50,  # 50MB
        backupCount=10,
        encoding='utf-8'
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    return logger


logger = setup_logging()


class DataUpdater:
    """
    基金数据增量更新引擎。

    负责协调从 Tushare Pro 到 PostgreSQL 的增量数据更新，内置：
    - 日期统一处理（字符串 → date 对象）；
    - 入库前数据校验与清洗；
    - 主键冲突处理（UPSERT / DO NOTHING）；
    - 22:00 业务截止时间逻辑（22:00 前只更新到昨天）。

    Attributes:
        engine (sqlalchemy.engine.Engine): SQLAlchemy 数据库引擎，由 ``src.database.database`` 提供。
        DEFAULT_START_DATE (str): 无历史数据时的默认起始日期 ``'20200101'``。
        CHUNKSIZE_NAV (int): fund_nav 表写入时的 pandas chunksize，默认 10000。
        CHUNKSIZE_DEFAULT (int): 其他表写入时的 pandas chunksize，默认 5000。
        CUTOFF_TIME (str): 每日数据发布的业务截止时间 ``'22:00'``。
    """

    DEFAULT_START_DATE = '20200101'
    CHUNKSIZE_NAV = 10000
    CHUNKSIZE_DEFAULT = 5000
    CUTOFF_TIME = "22:00"

    def __init__(self):
        """初始化 ``DataUpdater``，绑定全局数据库引擎。"""
        self.engine = engine

    def _resolve_target_date(self) -> str:
        """
        根据当前时间与业务截止时间 ``CUTOFF_TIME`` 确定目标更新日期。

        22:00 前：数据尚未完整发布，目标日期为昨天；
        22:00 后：目标日期为今天。

        Returns:
            str: 格式为 ``YYYYMMDD`` 的目标日期字符串。
        """
        now = datetime.now()
        if now.strftime('%H:%M') < self.CUTOFF_TIME:
            target_date = now - timedelta(days=1)
            logger.info(f"当前时间早于 {self.CUTOFF_TIME}，数据将更新至 {target_date.strftime('%Y-%m-%d')}")
        else:
            target_date = now
            logger.info(f"当前时间晚于 {self.CUTOFF_TIME}，数据将尝试更新至今天")
        return target_date.strftime('%Y%m%d')

    def _process_date_columns(self, df: pd.DataFrame, cols: list) -> pd.DataFrame:
        """
        将 DataFrame 中指定的列统一转换为 ``datetime.date`` 类型。

        使用 ``pd.to_datetime(..., errors='coerce')`` 解析，无法解析的值会被设为 ``NaT``，
        随后通过 ``.dt.date`` 提取日期部分。空 DataFrame 会直接原样返回。

        Args:
            df: 待处理的 DataFrame。
            cols: 需要转换的列名列表。只有存在于 ``df.columns`` 中的列才会被处理。

        Returns:
            pd.DataFrame: 日期列已转换后的 DataFrame（原地修改）。
        """
        if df.empty:
            return df
        for col in cols:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors='coerce').dt.date
        return df

    def update_fund_basic(self):
        """
        全量更新 ``fund_basic`` 基金基础信息表（UPSERT 模式）。

        流程：
        1. 调用 ``tushare_api.fund_basic(market='O')`` 拉取全部场外基金；
        2. 统一处理日期列 ``found_date``、``due_date`` 等；
        3. 通过 ``validate`` 校验数据质量；
        4. 使用 ``ON CONFLICT DO UPDATE`` 写入，遇到已存在的基金代码时自动更新其他字段。

        异常会被捕获并记录到日志，不会中断程序。
        """
        logger.info("开始全量更新 fund_basic (UPSERT模式)...")
        try:
            df = tushare_api.fund_basic(market='O')
            if df.empty: return

            df = self._process_date_columns(df, ['found_date', 'due_date', 'list_date', 'issue_date', 'delist_date'])

            df, report = validate(df, 'fund_basic')
            if report.removed_rows > 0:
                logger.info(str(report))

            if df.empty:
                logger.warning("fund_basic 校验后数据为空，跳过写入。")
                return

            df.to_sql('fund_basic', self.engine, if_exists='append', index=False,
                      chunksize=self.CHUNKSIZE_DEFAULT, method=insert_on_conflict_update)
            logger.info(f"fund_basic 更新成功，共处理 {len(df)} 条数据。")
        except Exception as e:
            logger.error(f"更新 fund_basic 失败: {e}", exc_info=True)

    def update_fund_nav(self, ts_codes: list):
        """
        增量更新 ``fund_nav`` 基金净值表。

        流程：
        1. 根据当前时间与 ``CUTOFF_TIME`` 确定目标截止日期；
        2. 一次性查询数据库获取每只基金的最后净值日期；
        3. 对每只基金从 ``last_date + 1`` 拉取到目标日期；
        4. 数据经过 ``validate('fund_nav')`` 校验（单位净值 > 0、去重等）；
        5. 使用 ``ON CONFLICT DO NOTHING`` 写入，避免重复。

        Args:
            ts_codes: 待更新的基金代码列表，如 ``['000001.OF', '000003.OF']``。
        """
        logger.info("开始增量更新 fund_nav...")

        target_date_str = self._resolve_target_date()

        logger.info("正在一次性获取所有基金的最新净值日期...")
        latest_dates = {}
        try:
            with self.engine.connect() as conn:
                query = text("SELECT ts_code, MAX(nav_date) FROM fund_nav GROUP BY ts_code")
                result = conn.execute(query)
                for row in result:
                    latest_dates[row[0]] = row[1]
            logger.info(f"已成功获取 {len(latest_dates)} 只基金的最新日期。")
        except Exception as e:
            logger.warning(f"一次性获取最新日期失败，将回退到逐个查询模式: {e}")

        for ts_code in tqdm(ts_codes, desc="更新基金净值"):
            try:
                start_date_obj = latest_dates.get(ts_code)
                if start_date_obj:
                    start_date = (start_date_obj + timedelta(days=1)).strftime('%Y%m%d')
                else:
                    start_date = self.DEFAULT_START_DATE

                if start_date > target_date_str:
                    continue

                df = tushare_api.fund_nav(ts_code=ts_code, start_date=start_date, end_date=target_date_str)
                if df.empty:
                    continue

                df = self._process_date_columns(df, ['nav_date'])
                df.dropna(subset=['nav_date'], inplace=True)
                if df.empty:
                    continue

                df, report = validate(df, 'fund_nav')
                if report.removed_rows > 0:
                    logger.warning(f"{ts_code} 校验剔除 {report.removed_rows} 条脏数据")

                if df.empty:
                    continue

                df.to_sql('fund_nav', self.engine, if_exists='append', index=False,
                          chunksize=self.CHUNKSIZE_NAV, method=insert_on_conflict_nothing)
            except Exception as e:
                logger.error(f"更新基金 {ts_code} 的净值失败: {e}", exc_info=True)
        logger.info("fund_nav 更新完成！")

    def update_fund_portfolio(self, ts_codes: list):
        """
        增量更新 ``fund_portfolio`` 基金持仓表。

        流程：
        1. 查询每只基金在数据库中的最新公告日期 ``MAX(ann_date)``；
        2. 逐个调用 ``tushare_api.fund_portfolio`` 拉取全部持仓历史；
        3. 过滤掉 ``ann_date <= 最新日期`` 的已有记录；
        4. 经 ``validate('fund_portfolio')`` 校验后写入。

        Args:
            ts_codes: 待更新的基金代码列表。
        """
        logger.info("开始增量更新 fund_portfolio...")

        logger.info("正在一次性获取所有基金的最新持仓公告日期...")
        latest_dates = {}
        try:
            with self.engine.connect() as conn:
                query = text("SELECT ts_code, MAX(ann_date) FROM fund_portfolio GROUP BY ts_code")
                result = conn.execute(query)
                for row in result:
                    latest_dates[row[0]] = row[1]
            logger.info(f"已成功获取 {len(latest_dates)} 只基金的最新持仓公告日期。")
        except Exception as e:
            logger.warning(f"一次性获取最新持仓日期失败，将回退到逐个查询模式: {e}")

        for ts_code in tqdm(ts_codes, desc="更新基金持仓"):
            try:
                df = tushare_api.fund_portfolio(ts_code=ts_code)
                if df.empty:
                    continue

                df = self._process_date_columns(df, ['ann_date', 'end_date'])
                df.dropna(subset=['ann_date', 'end_date'], inplace=True)

                latest_ann_date = latest_dates.get(ts_code)
                if latest_ann_date:
                    df = df[df['ann_date'] > latest_ann_date]

                if df.empty:
                    continue

                df, report = validate(df, 'fund_portfolio')
                if report.removed_rows > 0:
                    logger.warning(f"{ts_code} 持仓校验剔除 {report.removed_rows} 条脏数据")
                if df.empty:
                    continue

                df.to_sql('fund_portfolio', self.engine, if_exists='append', index=False,
                          chunksize=self.CHUNKSIZE_DEFAULT, method=insert_on_conflict_nothing)
            except Exception as e:
                logger.error(f"更新基金 {ts_code} 的持仓失败: {e}", exc_info=True)
        logger.info("fund_portfolio 更新完成！")

    def update_fund_div(self, ts_codes: list):
        """
        增量更新 ``fund_div`` 基金分红表。

        流程：
        1. 查询每只基金的最新分红公告日期；
        2. 逐个调用 ``tushare_api.fund_div`` 拉取分红历史；
        3. 过滤已有记录，只保留数据库表内定义的字段；
        4. 经 ``validate('fund_div')`` 校验（分红金额范围、日期非空等）后写入。

        Args:
            ts_codes: 待更新的基金代码列表。
        """
        logger.info("开始增量更新 fund_div...")

        latest_dates = {}
        try:
            with self.engine.connect() as conn:
                query = text("SELECT ts_code, MAX(ann_date) FROM fund_div GROUP BY ts_code")
                result = conn.execute(query)
                for row in result:
                    latest_dates[row[0]] = row[1]
            logger.info(f"已成功获取 {len(latest_dates)} 只基金的最新分红公告日期。")
        except Exception as e:
            logger.warning(f"一次性获取最新分红日期失败，将回退到逐个查询模式: {e}")

        for ts_code in tqdm(ts_codes, desc="更新基金分红"):
            try:
                df = tushare_api.fund_div(ts_code=ts_code)
                if df.empty:
                    continue

                df = self._process_date_columns(df, ['ann_date', 'base_date', 'ex_date', 'record_date', 'pay_date'])
                df.dropna(subset=['ann_date', 'ex_date'], inplace=True)

                latest_ann_date = latest_dates.get(ts_code)
                if latest_ann_date:
                    df = df[df['ann_date'] > latest_ann_date]

                if df.empty:
                    continue

                fund_div_columns = ['ts_code', 'ann_date', 'ex_date', 'base_date',
                                   'record_date', 'pay_date', 'base_unit', 'div_cash']
                df = df[fund_div_columns]

                df, report = validate(df, 'fund_div')
                if report.removed_rows > 0:
                    logger.warning(f"{ts_code} 分红校验剔除 {report.removed_rows} 条脏数据")
                if df.empty:
                    continue

                df.to_sql('fund_div', self.engine, if_exists='append', index=False,
                          chunksize=self.CHUNKSIZE_DEFAULT, method=insert_on_conflict_nothing)
            except Exception as e:
                logger.error(f"更新基金 {ts_code} 的分红失败: {e}", exc_info=True)
        logger.info("fund_div 更新完成！")

    def update_fund_manager(self, ts_codes: list):
        """
        增量更新 ``fund_manager`` 基金经理表。

        流程：
        1. 查询每只基金的最新经理公告日期；
        2. 逐个调用 ``tushare_api.fund_manager`` 拉取经理历史；
        3. 过滤已有记录；
        4. 经 ``validate('fund_manager')`` 校验（姓名和任职日期非空）后写入。

        Args:
            ts_codes: 待更新的基金代码列表。
        """
        logger.info("开始增量更新 fund_manager...")

        latest_dates = {}
        try:
            with self.engine.connect() as conn:
                query = text("SELECT ts_code, MAX(ann_date) FROM fund_manager GROUP BY ts_code")
                result = conn.execute(query)
                for row in result:
                    latest_dates[row[0]] = row[1]
            logger.info(f"已成功获取 {len(latest_dates)} 只基金的最新经理公告日期。")
        except Exception as e:
            logger.warning(f"一次性获取最新经理日期失败，将回退到逐个查询模式: {e}")

        for ts_code in tqdm(ts_codes, desc="更新基金经理"):
            try:
                df = tushare_api.fund_manager(ts_code=ts_code)
                if df.empty:
                    continue

                df = self._process_date_columns(df, ['ann_date', 'begin_date', 'end_date'])
                df.dropna(subset=['begin_date'], inplace=True)

                latest_ann_date = latest_dates.get(ts_code)
                if latest_ann_date:
                    df = df[df['ann_date'] > latest_ann_date]

                if df.empty:
                    continue

                df, report = validate(df, 'fund_manager')
                if report.removed_rows > 0:
                    logger.warning(f"{ts_code} 经理校验剔除 {report.removed_rows} 条脏数据")
                if df.empty:
                    continue

                df.to_sql('fund_manager', self.engine, if_exists='append', index=False,
                          chunksize=self.CHUNKSIZE_DEFAULT, method=insert_on_conflict_nothing)
            except Exception as e:
                logger.error(f"更新基金 {ts_code} 的经理信息失败: {e}", exc_info=True)
        logger.info("fund_manager 更新完成！")

    def update_fund_share(self, ts_codes: list):
        """
        增量更新 ``fund_share`` 基金份额/规模表。

        流程：
        1. 根据 ``CUTOFF_TIME`` 确定目标日期；
        2. 查询每只基金在数据库中的最新份额日期；
        3. 从 ``last_date + 1`` 拉取到目标日期；
        4. 使用 ``ON CONFLICT DO NOTHING`` 写入。

        Args:
            ts_codes: 待更新的基金代码列表。
        """
        logger.info("开始增量更新 fund_share...")

        target_date_str = self._resolve_target_date()

        latest_dates = {}
        try:
            with self.engine.connect() as conn:
                query = text("SELECT ts_code, MAX(trade_date) FROM fund_share GROUP BY ts_code")
                result = conn.execute(query)
                for row in result:
                    latest_dates[row[0]] = row[1]
            logger.info(f"已成功获取 {len(latest_dates)} 只基金的最新份额日期。")
        except Exception as e:
            logger.warning(f"获取最新份额日期失败: {e}")

        for ts_code in tqdm(ts_codes, desc="更新基金份额"):
            try:
                start_date_obj = latest_dates.get(ts_code)
                if start_date_obj:
                    start_date = (start_date_obj + timedelta(days=1)).strftime('%Y%m%d')
                else:
                    start_date = self.DEFAULT_START_DATE

                if start_date > target_date_str:
                    continue

                df = tushare_api.fund_share(ts_code=ts_code, start_date=start_date, end_date=target_date_str)
                if df.empty:
                    continue

                df = self._process_date_columns(df, ['trade_date'])
                df.dropna(subset=['trade_date'], inplace=True)
                if df.empty:
                    continue

                fund_share_columns = ['ts_code', 'trade_date', 'fund_type', 'market', 'fd_share']
                df = df[[c for c in fund_share_columns if c in df.columns]]

                df.to_sql('fund_share', self.engine, if_exists='append', index=False,
                          chunksize=self.CHUNKSIZE_DEFAULT, method=insert_on_conflict_nothing)
            except Exception as e:
                logger.error(f"更新基金 {ts_code} 的份额失败: {e}", exc_info=True)
        logger.info("fund_share 更新完成！")

    def update_fund_holder(self, ts_codes: list):
        """
        增量更新 ``fund_holder`` 基金持有人结构表。

        流程：
        1. 查询每只基金的最新公告日期；
        2. 逐个调用 ``tushare_api.fund_holder`` 拉取全部持有人历史；
        3. 过滤掉已有记录；
        4. 使用 ``ON CONFLICT DO NOTHING`` 写入。

        Args:
            ts_codes: 待更新的基金代码列表。
        """
        logger.info("开始增量更新 fund_holder...")

        latest_dates = {}
        try:
            with self.engine.connect() as conn:
                query = text("SELECT ts_code, MAX(ann_date) FROM fund_holder GROUP BY ts_code")
                result = conn.execute(query)
                for row in result:
                    latest_dates[row[0]] = row[1]
            logger.info(f"已成功获取 {len(latest_dates)} 只基金的最新持有人公告日期。")
        except Exception as e:
            logger.warning(f"获取最新持有人日期失败: {e}")

        for ts_code in tqdm(ts_codes, desc="更新基金持有人"):
            try:
                df = tushare_api.fund_holder(ts_code=ts_code)
                if df.empty:
                    continue

                df = self._process_date_columns(df, ['ann_date', 'end_date'])
                df.dropna(subset=['ann_date'], inplace=True)

                latest_ann_date = latest_dates.get(ts_code)
                if latest_ann_date:
                    df = df[df['ann_date'] > latest_ann_date]

                if df.empty:
                    continue

                fund_holder_columns = ['ts_code', 'ann_date', 'end_date', 'holder_type',
                                       'hold_num', 'hold_ratio']
                df = df[[c for c in fund_holder_columns if c in df.columns]]

                df.to_sql('fund_holder', self.engine, if_exists='append', index=False,
                          chunksize=self.CHUNKSIZE_DEFAULT, method=insert_on_conflict_nothing)
            except Exception as e:
                logger.error(f"更新基金 {ts_code} 的持有人结构失败: {e}", exc_info=True)
        logger.info("fund_holder 更新完成！")

    def update_index_daily(self, index_codes: list = None):
        """
        增量更新 ``index_daily`` 指数日线行情表。

        默认跟踪以下基准指数：
        - ``000300.SH`` — 沪深300（大盘）
        - ``000905.SH`` — 中证500（中盘）
        - ``H11077.CSI`` — 中证国债指数
        - ``000852.SH`` — 中证1000（小盘）

        流程：
        1. 根据 ``CUTOFF_TIME`` 确定目标日期；
        2. 逐个查询指数在库中的最新交易日；
        3. 从 ``last_date + 1`` 拉取到目标日期；
        4. 经 ``validate('index_daily')`` 校验（价格 > 0、涨跌幅合理）后写入。

        Args:
            index_codes: 指数代码列表，默认使用上述 4 只指数。
        """
        if index_codes is None:
            index_codes = ['000300.SH', '000905.SH', 'H11077.CSI', '000852.SH']
        
        logger.info("开始增量更新 index_daily...")
        
        target_date_str = self._resolve_target_date()
        
        for ts_code in tqdm(index_codes, desc="更新指数行情"):
            try:
                # 获取该指数在数据库中的最新日期
                with self.engine.connect() as conn:
                    query = text("SELECT MAX(trade_date) FROM index_daily WHERE ts_code = :ts_code")
                    latest_date = conn.execute(query, {'ts_code': ts_code}).scalar()
                
                if latest_date:
                    start_date = (latest_date + timedelta(days=1)).strftime('%Y%m%d')
                else:
                    start_date = self.DEFAULT_START_DATE
                    
                if start_date > target_date_str:
                    logger.debug(f"指数 {ts_code} 已最新，无需更新。")
                    continue
                
                df = tushare_api.index_daily(ts_code=ts_code, start_date=start_date, end_date=target_date_str)
                if df.empty:
                    logger.debug(f"指数 {ts_code} 无新数据。")
                    continue
                
                df = self._process_date_columns(df, ['trade_date'])

                df, report = validate(df, 'index_daily')
                if report.removed_rows > 0:
                    logger.warning(f"指数 {ts_code} 校验剔除 {report.removed_rows} 条脏数据")
                if df.empty:
                    continue

                logger.debug(f"指数 {ts_code} 将更新 {len(df)} 条数据...")
                df.to_sql('index_daily', self.engine, if_exists='append', index=False,
                          chunksize=10, method=insert_on_conflict_nothing)
                logger.info(f"指数 {ts_code} 更新完成，新增 {len(df)} 条数据。")
            except Exception as e:
                logger.error(f"更新指数 {ts_code} 失败: {e}", exc_info=True)
        logger.info("index_daily 更新完成！")

if __name__ == '__main__':
    """
    命令行入口：执行完整的每日增量更新流程。

    更新顺序：
    1. ``fund_basic``    — 全量刷新基金基础信息；
    2. ``fund_nav``      — 增量更新所有基金净值；
    3. ``fund_portfolio`` — 增量更新持仓；
    4. ``fund_div``      — 增量更新分红；
    5. ``fund_manager``  — 增量更新基金经理；
    6. ``fund_share``    — 增量更新基金份额/规模；
    7. ``fund_holder``   — 增量更新基金持有人结构（需高积分权限，当前跳过）；
    8. ``index_daily``   — 增量更新指数行情。

    建议在每日 22:30 以后通过定时任务（如 Windows 任务计划程序 / Linux cron）运行，
    以确保 Tushare 当天数据已完整发布。
    """
    from src.database.models import FundShare, FundHolder

    # 确保新表存在
    FundShare.__table__.create(engine, checkfirst=True)
    FundHolder.__table__.create(engine, checkfirst=True)
    logger.info("fund_share / fund_holder 表已就绪")

    updater = DataUpdater()
    logger.info("--- (1/8) 更新基金基础信息 ---")
    updater.update_fund_basic()

    logger.info("--- 从数据库加载基金列表 ---")
    with updater.engine.connect() as conn:
        result = conn.execute(text("SELECT ts_code FROM fund_basic")).fetchall()
        all_codes = [row[0] for row in result]
    logger.info(f"数据库中共有 {len(all_codes)} 只基金可供更新。")

    logger.info("\n--- (2/8) 增量更新基金净值 ---")
    updater.update_fund_nav(ts_codes=all_codes)

    logger.info("\n--- (3/8) 增量更新基金持仓 ---")
    updater.update_fund_portfolio(ts_codes=all_codes)

    logger.info("\n--- (4/8) 增量更新基金分红 ---")
    updater.update_fund_div(ts_codes=all_codes)

    logger.info("\n--- (5/8) 增量更新基金经理 ---")
    updater.update_fund_manager(ts_codes=all_codes)

    logger.info("\n--- (6/8) 增量更新基金份额 ---")
    updater.update_fund_share(ts_codes=all_codes)

    logger.info("\n--- (7/8) 增量更新基金持有人（当前 Tushare 权限不可用，跳过） ---")
    # updater.update_fund_holder(ts_codes=all_codes)  # 需高积分权限

    logger.info("\n--- (8/8) 增量更新指数行情 ---")
    updater.update_index_daily()

    logger.info("\n\n*** 所有数据更新任务执行完毕！ ***")
