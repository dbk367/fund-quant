#!/usr/bin/env python3
"""更新剩余的数据表: fund_div 和 index_daily"""
import warnings
warnings.filterwarnings('ignore', message="Pandas requires version.*")

import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.data_ingestion.data_updater import DataUpdater, logger
from sqlalchemy import text

def main():
    updater = DataUpdater()
    
    # 从数据库获取基金列表
    logger.info("--- 从数据库加载基金列表 ---")
    with updater.engine.connect() as conn:
        result = conn.execute(text("SELECT ts_code FROM fund_basic")).fetchall()
        all_codes = [row[0] for row in result]
    logger.info(f"数据库中共有 {len(all_codes)} 只基金可供更新。")
    
    # 更新基金分红
    logger.info("\n--- 更新 fund_div (基金分红) ---")
    updater.update_fund_div(ts_codes=all_codes)
    
    # 更新指数行情
    logger.info("\n--- 更新 index_daily (指数行情) ---")
    updater.update_index_daily()
    
    logger.info("\n--- 所有数据更新完成！---")

if __name__ == '__main__':
    main()