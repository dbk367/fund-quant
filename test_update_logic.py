#!/usr/bin/env python3
"""模拟 update_fund_div 的完整逻辑，测试是否能成功写入"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.data_ingestion.data_updater import DataUpdater
from src.data_ingestion.tushare_api import get_pro_api
from src.database.database import engine
from sqlalchemy import text
import pandas as pd

def test_update_fund_div_logic():
    print("=== 模拟 update_fund_div 的完整逻辑 ===\n")

    updater = DataUpdater()
    pro = get_pro_api()

    # 获取一个测试基金代码
    test_ts_code = '110005.OF'
    print(f"测试基金: {test_ts_code}")

    # 模拟 update_fund_div 的逻辑
    print("\n1. 获取 Tushare API 数据...")
    try:
        df = pro.fund_div(ts_code=test_ts_code)
        print(f"   API 返回 {len(df)} 条记录")
        if df.empty:
            print("   API 返回空数据!")
            return
    except Exception as e:
        print(f"   API 调用失败: {e}")
        return

    print("\n2. 处理日期列 (_process_date_columns)...")
    try:
        df = updater._process_date_columns(df, ['ann_date', 'base_date', 'ex_date', 'record_date', 'pay_date'])
        print(f"   处理后数据类型:\n{df[['ts_code', 'ann_date', 'ex_date', 'div_cash']].dtypes}")
        print(f"   样本数据:\n{df[['ts_code', 'ann_date', 'ex_date', 'div_cash']].head(3)}")
    except Exception as e:
        print(f"   日期处理失败: {e}")
        return

    print("\n3. 删除 ann_date 或 ex_date 为空的行...")
    df.dropna(subset=['ann_date', 'ex_date'], inplace=True)
    print(f"   删除空值后剩余 {len(df)} 条记录")

    print("\n4. 选择需要的列...")
    fund_div_columns = ['ts_code', 'ann_date', 'ex_date', 'base_date',
                       'record_date', 'pay_date', 'base_unit', 'div_cash']
    df = df[fund_div_columns]
    print(f"   选择的列: {list(df.columns)}")

    print("\n5. 检查数据库中该基金的现有记录...")
    with engine.connect() as conn:
        result = conn.execute(text(f"SELECT COUNT(*) FROM fund_div WHERE ts_code = '{test_ts_code}'"))
        before_count = result.scalar()
        print(f"   写入前有 {before_count} 条记录")

    print("\n6. 执行写入...")
    try:
        from src.database.utils import insert_on_conflict_nothing
        df.to_sql('fund_div', engine, if_exists='append', index=False,
                 chunksize=updater.CHUNKSIZE_DEFAULT, method=insert_on_conflict_nothing)
        print("   写入成功!")
    except Exception as e:
        print(f"   写入失败: {e}")
        return

    print("\n7. 检查写入后的记录数...")
    with engine.connect() as conn:
        result = conn.execute(text(f"SELECT COUNT(*) FROM fund_div WHERE ts_code = '{test_ts_code}'"))
        after_count = result.scalar()
        print(f"   写入后有 {after_count} 条记录")

        if after_count > before_count:
            print(f"   新增 {after_count - before_count} 条记录")
        else:
            print("   没有新增记录（可能主键冲突）")

    # 清理测试数据
    print("\n8. 清理测试数据...")
    with engine.connect() as conn:
        conn.execute(text(f"DELETE FROM fund_div WHERE ts_code = '{test_ts_code}'"))
        conn.commit()
    print("   清理完成")

if __name__ == '__main__':
    test_update_fund_div_logic()