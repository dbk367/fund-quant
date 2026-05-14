#!/usr/bin/env python3
"""测试 _process_date_columns 是否会导致写入失败"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.data_ingestion.tushare_api import get_pro_api
from src.database.database import engine
from src.database.utils import insert_on_conflict_nothing
import pandas as pd

def test_process_date_columns_issue():
    print("=== 测试 _process_date_columns 是否导致写入失败 ===\n")

    pro = get_pro_api()
    test_ts_code = '110005.OF'

    # 获取原始数据
    df = pro.fund_div(ts_code=test_ts_code)
    df_subset = df[['ts_code', 'ann_date', 'ex_date', 'div_cash']].head(5).copy()

    # 测试1: 直接使用字符串日期写入
    print("测试1: 直接使用字符串日期写入")
    print(f"  数据类型:\n{df_subset.dtypes}")
    try:
        df_subset.to_sql('fund_div', engine, if_exists='append', index=False,
                        chunksize=1000, method=insert_on_conflict_nothing)
        print("  结果: 写入成功!")
    except Exception as e:
        print(f"  结果: 写入失败 - {e}")

    # 先清理测试数据
    with engine.connect() as conn:
        from sqlalchemy import text
        conn.execute(text(f"DELETE FROM fund_div WHERE ts_code = '{test_ts_code}'"))
        conn.commit()
    print("  已清理测试数据")

    # 测试2: 使用 _process_date_columns 转换后写入
    print("\n测试2: 使用 _process_date_columns 转换后写入")

    # 模拟 _process_date_columns 的逻辑
    df2 = df[['ts_code', 'ann_date', 'ex_date', 'div_cash']].head(5).copy()
    for col in ['ann_date', 'ex_date']:
        df2[col] = pd.to_datetime(df2[col], errors='coerce').dt.date

    print(f"  转换后数据类型:\n{df2.dtypes}")
    print(f"  样本数据:\n{df2.head()}")

    try:
        df2.to_sql('fund_div', engine, if_exists='append', index=False,
                   chunksize=1000, method=insert_on_conflict_nothing)
        print("  结果: 写入成功!")
    except Exception as e:
        print(f"  结果: 写入失败 - {e}")

    # 测试3: 使用 chunksize=10 (小批次) 写入
    print("\n测试3: 使用 _process_date_columns + chunksize=10 写入")

    df3 = df[['ts_code', 'ann_date', 'ex_date', 'div_cash']].head(20).copy()
    for col in ['ann_date', 'ex_date']:
        df3[col] = pd.to_datetime(df3[col], errors='coerce').dt.date

    try:
        df3.to_sql('fund_div', engine, if_exists='append', index=False,
                   chunksize=10, method=insert_on_conflict_nothing)
        print("  结果: 写入成功!")
    except Exception as e:
        print(f"  结果: 写入失败 - {e}")

if __name__ == '__main__':
    test_process_date_columns_issue()