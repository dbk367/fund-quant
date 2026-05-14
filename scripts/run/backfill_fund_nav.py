#!/usr/bin/env python3
"""
基金净值缺失数据一次性补采脚本（路径A：批量查询）
对数据库中所有没有净值记录的基金，按批次批量拉取历史净值。
"""
import os
import sys
import warnings
import logging
from datetime import datetime
from collections import Counter
from tqdm import tqdm

warnings.filterwarnings('ignore', message="Pandas requires version.*")

# 将项目根目录加入 Python 路径，以便导入 src
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from dotenv import load_dotenv
import pandas as pd

from src.data_ingestion import tushare_api
from src.database.database import engine
from src.database.utils import insert_on_conflict_nothing

# --------------------------- 配置 ---------------------------
BATCH_SIZE = 8               # 每批查询基金数量（保守值，避免触发 Tushare 15k 条返回限制）
DEFAULT_START_DATE = '20200101'
# ----------------------------------------------------------

logger = logging.getLogger('backfill_nav')
logger.setLevel(logging.INFO)
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
logger.addHandler(handler)


def get_missing_funds(status_filter=None):
    """获取没有净值记录的基金列表"""
    sql = """
        SELECT b.ts_code, b.name, b.status, b.fund_type
        FROM fund_basic b
        WHERE NOT EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = b.ts_code)
    """
    params = {}
    if status_filter:
        if isinstance(status_filter, str):
            status_filter = [status_filter]
        sql += " AND b.status = ANY(:statuses)"
        params['statuses'] = status_filter
    sql += " ORDER BY b.ts_code"

    with engine.connect() as conn:
        result = conn.execute(text(sql), params)
        rows = result.fetchall()
    return rows


def backfill_batch(ts_codes, start_date, end_date):
    """
    批量补采一批基金的净值。
    返回实际插入的记录数；返回 -1 表示该批次失败。
    """
    ts_code_str = ','.join(ts_codes)
    try:
        df = tushare_api.fund_nav(ts_code=ts_code_str, start_date=start_date, end_date=end_date)
        if df is None or df.empty:
            return 0

        # 统一处理日期列
        if 'nav_date' in df.columns:
            df['nav_date'] = pd.to_datetime(df['nav_date'], errors='coerce').dt.date
            df.dropna(subset=['nav_date'], inplace=True)

        if df.empty:
            return 0

        df.to_sql(
            'fund_nav', engine, if_exists='append', index=False,
            chunksize=10000, method=insert_on_conflict_nothing
        )
        return len(df)
    except Exception as e:
        logger.error(f"批次失败 {ts_codes[0]}...({len(ts_codes)}只): {e}")
        return -1


def retry_single(ts_code, start_date, end_date):
    """对单只基金进行补采（用于批量失败后的降级重试）"""
    try:
        df = tushare_api.fund_nav(ts_code=ts_code, start_date=start_date, end_date=end_date)
        if df is None or df.empty:
            return 0
        if 'nav_date' in df.columns:
            df['nav_date'] = pd.to_datetime(df['nav_date'], errors='coerce').dt.date
            df.dropna(subset=['nav_date'], inplace=True)
        if df.empty:
            return 0
        df.to_sql(
            'fund_nav', engine, if_exists='append', index=False,
            chunksize=10000, method=insert_on_conflict_nothing
        )
        return len(df)
    except Exception as e:
        logger.error(f"单只重试失败 {ts_code}: {e}")
        return -1


def main():
    load_dotenv()
    end_date = datetime.now().strftime('%Y%m%d')

    # 1. 查询缺失净值的基金
    logger.info("正在查询缺失净值数据的基金列表...")
    missing = get_missing_funds()
    logger.info(f"共有 {len(missing):,} 只基金完全缺失净值数据")

    if not missing:
        logger.info("没有缺失数据，脚本结束。")
        return

    # 打印分布
    status_dist = Counter(r[2] for r in missing)
    type_dist = Counter(r[3] for r in missing)
    logger.info(f"状态分布: {dict(status_dist)}")
    logger.info(f"类型分布 TOP5: {type_dist.most_common(5)}")

    # 2. 分批补采
    ts_codes = [r[0] for r in missing]
    total_batches = (len(ts_codes) + BATCH_SIZE - 1) // BATCH_SIZE
    total_inserted = 0
    failed_batches = []

    pbar = tqdm(range(0, len(ts_codes), BATCH_SIZE), desc="补采净值", total=total_batches)
    for i in pbar:
        batch = ts_codes[i:i + BATCH_SIZE]
        inserted = backfill_batch(batch, DEFAULT_START_DATE, end_date)

        if inserted == -1:
            failed_batches.extend(batch)
        else:
            total_inserted += inserted
            pbar.set_postfix({"inserted": total_inserted, "batch_ok": len(batch)})

    # 3. 对批量失败的基金降级为单只重试
    if failed_batches:
        logger.info(f"批量失败 {len(failed_batches)} 只，降级为单只重试...")
        retry_success = 0
        for ts_code in tqdm(failed_batches, desc="单只重试"):
            inserted = retry_single(ts_code, DEFAULT_START_DATE, end_date)
            if inserted >= 0:
                retry_success += 1
                total_inserted += inserted
        logger.info(f"单只重试成功: {retry_success}/{len(failed_batches)}")

    # 4. 最终统计
    logger.info("=" * 50)
    logger.info(f"补采完成！总插入记录: {total_inserted:,}")
    logger.info(f"覆盖基金: {len(ts_codes) - len(failed_batches):,} 批成功 + {retry_success if failed_batches else 0} 只单只重试")


if __name__ == '__main__':
    main()
