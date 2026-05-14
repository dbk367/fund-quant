#!/usr/bin/env python3
"""测试日期转换问题"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.data_ingestion.tushare_api import get_pro_api
import pandas as pd

def test_date_conversion():
    print("=== 测试日期转换 ===\n")

    pro = get_pro_api()
    test_ts_code = '110005.OF'

    print("1. 从 Tushare API 获取原始数据")
    df = pro.fund_div(ts_code=test_ts_code)
    print(f"   原始数据类型:")
    print(df.dtypes)
    print(f"\n   前3行原始数据:")
    print(df.head(3))

    print("\n2. 测试 _process_date_columns 的转换效果")
    df2 = df.copy()
    for col in ['ann_date', 'base_date', 'ex_date', 'record_date', 'pay_date']:
        if col in df2.columns:
            print(f"\n   {col} 转换前类型: {df2[col].dtype}")
            print(f"   {col} 转换前样本值: {df2[col].iloc[0]} (type: {type(df2[col].iloc[0])})")

            # 模拟 _process_date_columns 的转换逻辑
            df2[col] = pd.to_datetime(df2[col], errors='coerce').dt.date

            print(f"   {col} 转换后类型: {df2[col].dtype}")
            print(f"   {col} 转换后样本值: {df2[col].iloc[0]} (type: {type(df2[col].iloc[0])})")

    print("\n3. 直接测试写入数据库")
    from src.database.database import engine
    from src.database.utils import insert_on_conflict_nothing

    test_df = df[['ts_code', 'ann_date', 'ex_date', 'div_cash']].head(5).copy()

    print(f"   测试数据:")
    print(test_df)

    print(f"\n   尝试直接写入...")
    try:
        test_df.to_sql('fund_div', engine, if_exists='append', index=False,
                       chunksize=1000, method=insert_on_conflict_nothing)
        print("   写入成功!")
    except Exception as e:
        print(f"   写入失败: {e}")

    # 检查数据库中是否有数据
    with engine.connect() as conn:
        from sqlalchemy import text
        result = conn.execute(text(f"SELECT COUNT(*) FROM fund_div WHERE ts_code = '{test_ts_code}'"))
        count = result.scalar()
        print(f"\n   数据库中该基金记录数: {count}")

if __name__ == '__main__':
    test_date_conversion()