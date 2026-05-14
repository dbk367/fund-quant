#!/usr/bin/env python3
"""调试 fund_div 更新问题"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.data_ingestion.data_updater import DataUpdater, logger
from src.data_ingestion import tushare_api
import traceback

def main():
    updater = DataUpdater()
    
    test_codes = ['000003.OF']
    
    for ts_code in test_codes:
        try:
            # 获取数据
            df = tushare_api.fund_div(ts_code=ts_code)
            print(f"\n基金 {ts_code} 原始数据: {len(df)} 条")
            if not df.empty:
                print(f"列名: {df.columns.tolist()}")
                print(f"前2条:\n{df.head(2)}")
                
                # 处理日期字段
                df = updater._process_date_columns(df, ['ann_date', 'base_date', 'ex_date', 'record_date', 'pay_date'])
                df.dropna(subset=['ann_date', 'ex_date'], inplace=True)
                print(f"\n处理后数据: {len(df)} 条")
                
                # 过滤字段
                fund_div_columns = ['ts_code', 'ann_date', 'ex_date', 'base_date', 
                                   'record_date', 'pay_date', 'base_unit', 'div_cash']
                df = df[fund_div_columns]
                print(f"过滤字段后数据:\n{df}")
                
                # 尝试写入
                from src.database.utils import insert_on_conflict_nothing
                from sqlalchemy import text
                
                # 先清空测试数据
                with updater.engine.connect() as conn:
                    conn.execute(text(f"DELETE FROM fund_div WHERE ts_code = '{ts_code}'"))
                    conn.commit()
                    print(f"已清空 {ts_code} 的现有数据")
                
                # 写入
                df.to_sql('fund_div', updater.engine, if_exists='append', index=False, 
                          chunksize=10, method=insert_on_conflict_nothing)
                print(f"成功写入 {len(df)} 条数据")
                
                # 验证写入
                with updater.engine.connect() as conn:
                    result = conn.execute(text(f"SELECT COUNT(*) FROM fund_div WHERE ts_code = '{ts_code}'"))
                    count = result.scalar()
                    print(f"数据库中 {ts_code} 的记录数: {count}")
                
        except Exception as e:
            print(f"处理基金 {ts_code} 失败: {e}")
            traceback.print_exc()

if __name__ == '__main__':
    main()