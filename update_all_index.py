#!/usr/bin/env python3
"""更新所有指数数据"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.data_ingestion.data_updater import DataUpdater, logger

def main():
    updater = DataUpdater()
    
    # 更新所有指数
    logger.info("--- 更新所有指数数据 ---")
    updater.update_index_daily()
    
    logger.info("--- 指数更新完成 ---")

if __name__ == '__main__':
    main()