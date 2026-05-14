#!/usr/bin/env python3
"""使用 fund_basic 中已有的基金代码测试 fund_div 更新"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.data_ingestion.data_updater import DataUpdater, logger
from src.data_ingestion import tushare_api
from sqlalchemy import text
import traceback

def main():
    updater = DataUpdater()
    
    # 从 fund_basic 表获取一些基金代码
    with updater.engine.connect() as conn:
        result = conn.execute(text("SELECT ts_code FROM fund_basic LIMIT 10"))
        test_codes = [row[0] for row in result]
    
    print(f"测试基金代码: {test_codes}")
    
    for ts_code in test_codes:
        try:
            # 获取数据
            df = tushare_api.fund_div(ts_code=ts_code)
            print(f"\n基金 {ts_code} 分红数据: {len(df)} 条")
            
            if not df.empty:
                # 处理日期字段
                df = updater._process_date_columns(df, ['ann_date', 'base_date', 'ex_date', 'record_date', 'pay_date'])
                df.dropna(subset=['ann_date', 'ex_date'], inplace=True)
                
                if not df.empty:
                    # 过滤字段
                    fund_div_columns = ['ts_code', 'ann_date', 'ex_date', 'base_date', 
                                       'record_date', 'pay_date', 'base_unit', 'div_cash']
                    df = df[fund_div_columns]
                    
                    # 写入
                    from src.database.utils import insert_on_conflict_nothing
                    df.to_sql('fund_div', updater.engine, if_exists='append', index=False, 
                              chunksize=10, method=insert_on_conflict_nothing)
                    print(f"成功写入 {len(df)} 条数据")
                else:
                    print("数据为空（过滤后）")
                    
        except Exception as e:
            print(f"处理基金 {ts_code} 失败: {e}")
            traceback.print_exc()
    
    # 检查最终数据
    with updater.engine.connect() as conn:
        result = conn.execute(text("SELECT COUNT(*) FROM fund_div"))
        count = result.scalar()
        print(f"\nfund_div 表总记录数: {count}")

if __name__ == '__main__':
    main()