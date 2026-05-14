#!/usr/bin/env python3
"""测试 index_daily 更新"""
import warnings
warnings.filterwarnings('ignore', message="Pandas requires version.*")

import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.data_ingestion.data_updater import DataUpdater, logger

def main():
    updater = DataUpdater()
    
    # 只更新一个指数，测试是否成功
    logger.info("--- 测试 index_daily 更新 ---")
    updater.update_index_daily(index_codes=['000300.SH'])
    
    logger.info("--- 测试完成 ---")

if __name__ == '__main__':
    main()