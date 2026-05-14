#!/usr/bin/env python3
"""测试 fund_div 更新（使用修复后的方法）"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.data_ingestion.data_updater import DataUpdater, logger

def main():
    updater = DataUpdater()
    
    # 测试更新少量基金的分红数据
    test_codes = ['000001.OF', '000002.OF', '000003.OF']
    
    logger.info("--- 测试 fund_div 更新 ---")
    
    try:
        updater.update_fund_div(test_codes)
        logger.info("--- 测试完成 ---")
    except Exception as e:
        logger.error(f"测试失败: {e}", exc_info=True)

if __name__ == '__main__':
    main()