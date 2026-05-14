#!/usr/bin/env python3
"""
重新更新 fund_div 数据的脚本
专门用于补充之前缺失的分红数据
"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.data_ingestion.data_updater import DataUpdater
from src.data_ingestion import tushare_api
from src.database.database import engine
from src.database.utils import insert_on_conflict_nothing
from sqlalchemy import text
from tqdm import tqdm
import pandas as pd
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('logs/fund_div_update.log', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)

def retry_update_fund_div():
    """重新更新 fund_div 数据（全量更新，使用 DO NOTHING 避免重复）"""
    logger.info("=" * 60)
    logger.info("开始重新更新 fund_div 数据")
    logger.info("=" * 60)

    updater = DataUpdater()

    # 获取所有活跃基金
    with engine.connect() as conn:
        result = conn.execute(text("SELECT ts_code FROM fund_basic WHERE status = 'L'"))
        all_codes = [row[0] for row in result]
    logger.info(f"共有 {len(all_codes)} 只活跃基金需要更新分红数据")

    # 获取当前数据库中的记录数
    with engine.connect() as conn:
        result = conn.execute(text("SELECT COUNT(*) FROM fund_div"))
        before_total = result.scalar()
    logger.info(f"更新前 fund_div 总记录数: {before_total}")

    # 更新所有基金（使用 insert_on_conflict_nothing 避免重复）
    total_new = 0
    total_failed = 0
    processed = 0

    for ts_code in tqdm(all_codes, desc="更新基金分红"):
        processed += 1
        try:
            # 使用封装的 tushare_api（有限流和重试机制）
            df = tushare_api.fund_div(ts_code=ts_code)
            if df is None or df.empty:
                continue

            # 处理日期列
            df = updater._process_date_columns(df, ['ann_date', 'base_date', 'ex_date', 'record_date', 'pay_date'])

            # 删除空值
            df.dropna(subset=['ann_date', 'ex_date'], inplace=True)
            if df.empty:
                continue

            # 选择需要的列
            fund_div_columns = ['ts_code', 'ann_date', 'ex_date', 'base_date',
                               'record_date', 'pay_date', 'base_unit', 'div_cash']
            df = df[fund_div_columns]

            # 写入数据库（DO NOTHING 模式，已存在的记录不会重复插入）
            df.to_sql('fund_div', engine, if_exists='append', index=False,
                     chunksize=1000, method=insert_on_conflict_nothing)

            total_new += len(df)

        except Exception as e:
            logger.error(f"更新基金 {ts_code} 失败: {e}")
            total_failed += 1

        # 每1000只基金显示一次进度
        if processed % 1000 == 0:
            with engine.connect() as conn:
                result = conn.execute(text("SELECT COUNT(*) FROM fund_div"))
                current_total = result.scalar()
            logger.info(f"进度: {processed}/{len(all_codes)}, 当前总记录数: {current_total}")

    # 最终统计
    with engine.connect() as conn:
        result = conn.execute(text("SELECT COUNT(*) FROM fund_div"))
        after_total = result.scalar()

    logger.info("\n" + "=" * 60)
    logger.info("fund_div 更新完成!")
    logger.info(f"处理基金数: {processed}")
    logger.info(f"更新前总记录数: {before_total}")
    logger.info(f"更新后总记录数: {after_total}")
    logger.info(f"新增记录数: {after_total - before_total}")
    logger.info(f"更新失败基金数: {total_failed}")
    logger.info("=" * 60)

if __name__ == '__main__':
    retry_update_fund_div()
