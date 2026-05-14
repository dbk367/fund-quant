#!/usr/bin/env python3
"""
基金净值增量更新脚本（批量模式）
- 对已有净值的基金：按最后更新日期分组，批量拉取最新数据
- 对无净值的基金：全量历史补采
- 采用 ON CONFLICT DO NOTHING 避免重复写入
"""
import os
import sys
import warnings
import logging
from datetime import datetime, timedelta
from collections import defaultdict
from tqdm import tqdm

warnings.filterwarnings('ignore', message="Pandas requires version.*")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from dotenv import load_dotenv
import pandas as pd

from src.data_ingestion import tushare_api
from src.database.database import engine
from src.database.utils import insert_on_conflict_nothing

# --------------------------- 配置 ---------------------------
BATCH_SIZE = 8
DEFAULT_START_DATE = '20200101'
CUTOFF_TIME = "22:00"
# ----------------------------------------------------------

logger = logging.getLogger('incremental_nav')
logger.setLevel(logging.INFO)
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
logger.addHandler(handler)


def get_fund_latest_dates():
    """获取每只基金的最后净值日期"""
    with engine.connect() as conn:
        result = conn.execute(text("SELECT ts_code, MAX(nav_date) FROM fund_nav GROUP BY ts_code"))
        latest = {row[0]: row[1] for row in result}
    return latest


def get_all_fund_codes():
    """获取全部基金代码"""
    with engine.connect() as conn:
        result = conn.execute(text("SELECT ts_code FROM fund_basic"))
        return [row[0] for row in result]


def fetch_and_insert(ts_codes, start_date, end_date):
    """批量查询并写入，返回实际插入记录数"""
    if not ts_codes:
        return 0
    ts_code_str = ','.join(ts_codes)
    try:
        df = tushare_api.fund_nav(ts_code=ts_code_str, start_date=start_date, end_date=end_date)
        if df is None or df.empty:
            return 0

        if 'nav_date' in df.columns:
            df['nav_date'] = pd.to_datetime(df['nav_date'], errors='coerce').dt.date
            df.dropna(subset=['nav_date'], inplace=True)

        if df.empty:
            return 0

        # 计算这批数据实际新增了多少（排除冲突已存在的）
        codes = df['ts_code'].unique().tolist()
        dates = df['nav_date'].unique().tolist()
        with engine.connect() as conn:
            before = conn.execute(
                text("SELECT COUNT(*) FROM fund_nav WHERE ts_code = ANY(:codes) AND nav_date = ANY(:dates)"),
                {'codes': codes, 'dates': dates}
            ).scalar() or 0

        df.to_sql(
            'fund_nav', engine, if_exists='append', index=False,
            chunksize=10000, method=insert_on_conflict_nothing
        )

        with engine.connect() as conn:
            after = conn.execute(
                text("SELECT COUNT(*) FROM fund_nav WHERE ts_code = ANY(:codes) AND nav_date = ANY(:dates)"),
                {'codes': codes, 'dates': dates}
            ).scalar() or 0

        return after - before
    except Exception as e:
        logger.error(f"批次失败 ({len(ts_codes)}只, start={start_date}): {e}")
        return -1


def main():
    load_dotenv()

    # --- 确定目标日期 ---
    now = datetime.now()
    # 凌晨 00:00-05:00 视为新的一天，尝试更新到今天
    # 05:00-22:00 数据尚未发布完整，更新到昨天
    # 22:00 以后尝试更新到今天
    if now.hour < 5:
        target_date = now
        logger.info(f"当前为凌晨时段，数据将尝试更新至今天 {target_date.strftime('%Y-%m-%d')}")
    elif now.strftime('%H:%M') < CUTOFF_TIME:
        target_date = now - timedelta(days=1)
        logger.info(f"当前时间早于 {CUTOFF_TIME}，数据将更新至 {target_date.strftime('%Y-%m-%d')}")
    else:
        target_date = now
        logger.info(f"当前时间晚于 {CUTOFF_TIME}，数据将尝试更新至今天")
    target_date_str = target_date.strftime('%Y%m%d')

    all_codes = get_all_fund_codes()
    latest_dates = get_fund_latest_dates()
    logger.info(f"数据库共 {len(all_codes):,} 只基金，已有净值 {len(latest_dates):,} 只")

    # 分组：无净值的基金
    missing_codes = [c for c in all_codes if c not in latest_dates]
    logger.info(f"完全无净值: {len(missing_codes):,} 只")

    # 分组：有净值的基金按最后日期分组
    grouped = defaultdict(list)
    for code in all_codes:
        if code in latest_dates:
            last_date = latest_dates[code]
            next_date = (last_date + timedelta(days=1)).strftime('%Y%m%d')
            if next_date <= target_date_str:
                grouped[next_date].append(code)

    total_inserted = 0

    # 1. 先处理完全无净值的基金（全量补采）
    if missing_codes:
        logger.info(f"开始全量补采 {len(missing_codes):,} 只无净值基金...")
        batches = (len(missing_codes) + BATCH_SIZE - 1) // BATCH_SIZE
        pbar = tqdm(range(0, len(missing_codes), BATCH_SIZE), desc="无净值补采", total=batches)
        for i in pbar:
            batch = missing_codes[i:i + BATCH_SIZE]
            inserted = fetch_and_insert(batch, DEFAULT_START_DATE, target_date_str)
            if inserted > 0:
                total_inserted += inserted
                pbar.set_postfix({"inserted": total_inserted})

    # 2. 处理有净值但需要增量的基金
    for start_date in sorted(grouped.keys()):
        codes = grouped[start_date]
        logger.info(f"增量更新 {len(codes):,} 只基金 (start_date={start_date})...")
        batches = (len(codes) + BATCH_SIZE - 1) // BATCH_SIZE
        pbar = tqdm(range(0, len(codes), BATCH_SIZE), desc=f"增量 {start_date}", total=batches)
        for i in pbar:
            batch = codes[i:i + BATCH_SIZE]
            inserted = fetch_and_insert(batch, start_date, target_date_str)
            if inserted > 0:
                total_inserted += inserted
                pbar.set_postfix({"inserted": total_inserted})

    # 3. 指数行情增量更新
    logger.info("开始增量更新指数行情...")
    index_codes = ['000300.SH', '000905.SH', 'H11077.CSI', '000852.SH']
    idx_inserted = 0
    for ts_code in index_codes:
        try:
            with engine.connect() as conn:
                query = text("SELECT MAX(trade_date) FROM index_daily WHERE ts_code = :ts_code")
                latest_date = conn.execute(query, {'ts_code': ts_code}).scalar()
            if latest_date:
                start_date = (latest_date + timedelta(days=1)).strftime('%Y%m%d')
            else:
                start_date = DEFAULT_START_DATE
            if start_date > target_date_str:
                continue
            df = tushare_api.index_daily(ts_code=ts_code, start_date=start_date, end_date=target_date_str)
            if df is not None and not df.empty:
                df['trade_date'] = pd.to_datetime(df['trade_date'], errors='coerce').dt.date
                df.dropna(subset=['trade_date'], inplace=True)
                df.to_sql('index_daily', engine, if_exists='append', index=False,
                          chunksize=10, method=insert_on_conflict_nothing)
                idx_inserted += len(df)
                logger.info(f"  {ts_code}: +{len(df)} 条")
        except Exception as e:
            logger.error(f"  {ts_code} 更新失败: {e}")

    logger.info("=" * 50)
    logger.info(f"增量更新完成！净值新增: {total_inserted:,} 条，指数新增: {idx_inserted:,} 条")


if __name__ == '__main__':
    main()
