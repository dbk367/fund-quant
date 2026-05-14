#!/usr/bin/env python3
"""测试 fund_div 更新"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.data_ingestion.data_updater import DataUpdater, logger
import traceback

def main():
    updater = DataUpdater()
    
    try:
        # 测试获取少量基金的分红数据
        test_codes = ['000001.OF', '000002.OF', '000003.OF']
        
        logger.info("--- 测试 fund_div 更新 ---")
        
        for ts_code in test_codes:
            try:
                import sys
                sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
                from src.data_ingestion import tushare_api
                
                df = tushare_api.fund_div(ts_code=ts_code)
                logger.info(f"基金 {ts_code} 分红数据: {len(df)} 条")
                
                if not df.empty:
                    logger.info(f"数据列名: {df.columns.tolist()}")
                    logger.info(f"前2条数据:\n{df.head(2)}")
                    
                    # 尝试写入数据库
                    df = updater._process_date_columns(df, ['ann_date', 'base_date', 'ex_date', 'record_date', 'pay_date'])
                    df.dropna(subset=['ann_date', 'ex_date'], inplace=True)
                    
                    if not df.empty:
                        from src.database.utils import insert_on_conflict_nothing
                        df.to_sql('fund_div', updater.engine, if_exists='append', index=False, 
                                  chunksize=10, method=insert_on_conflict_nothing)
                        logger.info(f"成功写入 {len(df)} 条数据")
                    else:
                        logger.info("数据为空（过滤后）")
                else:
                    logger.info("Tushare 返回空数据")
                    
            except Exception as e:
                logger.error(f"处理基金 {ts_code} 失败: {e}")
                traceback.print_exc()
        
        logger.info("--- 测试完成 ---")
        
    except Exception as e:
        logger.error(f"测试失败: {e}")
        traceback.print_exc()

if __name__ == '__main__':
    main()