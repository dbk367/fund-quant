#!/usr/bin/env python3
"""更新所有基金的分红数据"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.data_ingestion.data_updater import DataUpdater, logger

def main():
    updater = DataUpdater()
    
    # 获取所有基金代码
    with updater.engine.connect() as conn:
        from sqlalchemy import text
        result = conn.execute(text("SELECT ts_code FROM fund_basic"))
        all_codes = [row[0] for row in result]
    
    logger.info(f"--- 更新 fund_div 数据 ---")
    logger.info(f"待更新基金数量: {len(all_codes)}")
    
    updater.update_fund_div(all_codes)
    
    # 检查最终数据
    with updater.engine.connect() as conn:
        result = conn.execute(text("SELECT COUNT(*) FROM fund_div"))
        count = result.scalar()
        logger.info(f"fund_div 表总记录数: {count}")
    
    logger.info("--- fund_div 更新完成 ---")

if __name__ == '__main__':
    main()