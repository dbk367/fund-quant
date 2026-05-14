#!/usr/bin/env python3
"""诊断 fund_div 写入问题"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.database.database import engine
from src.data_ingestion.tushare_api import get_pro_api
from src.database.utils import insert_on_conflict_nothing
from sqlalchemy import text
import pandas as pd

def debug_fund_div():
    print("=== 诊断 fund_div 写入问题 ===\n")

    pro = get_pro_api()

    # 测试基金：易方达积极成长混合 (110005.OF)
    test_ts_code = '110005.OF'

    print(f"1. 从 Tushare API 获取分红数据...")
    api_data = pro.fund_div(ts_code=test_ts_code)
    print(f"   API 返回: {len(api_data)} 条记录")
    if api_data is not None and not api_data.empty:
        print(f"   前3条: {api_data.head(3)[['ts_code', 'ann_date', 'ex_date', 'div_cash']].to_dict('records')}")

    print(f"\n2. 检查 insert_on_conflict_nothing 函数...")
    print(f"   检查 fund_div 表结构...")
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_name = 'fund_div'
            ORDER BY ordinal_position
        """))
        columns = result.fetchall()
        print(f"   表字段: {[c[0] for c in columns]}")

        result = conn.execute(text("""
            SELECT column_name
            FROM information_schema.key_column_usage
            WHERE table_name = 'fund_div'
            AND constraint_name LIKE '%pkey%'
        """))
        pk_cols = [r[0] for r in result.fetchall()]
        print(f"   主键列: {pk_cols}")

    print(f"\n3. 模拟写入测试...")

    # 模拟 update_fund_div 的数据处理流程
    if api_data is not None and not api_data.empty:
        df = api_data.copy()

        # 处理日期列
        for col in ['ann_date', 'base_date', 'ex_date', 'record_date', 'pay_date']:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col]).dt.strftime('%Y%m%d').astype('Int64')

        # 删除 ann_date 或 ex_date 为空的行
        df.dropna(subset=['ann_date', 'ex_date'], inplace=True)
        print(f"   处理后记录数: {len(df)}")

        # 只保留需要的列
        fund_div_columns = ['ts_code', 'ann_date', 'ex_date', 'base_date',
                           'record_date', 'pay_date', 'base_unit', 'div_cash']
        df = df[fund_div_columns]
        print(f"   选择的列: {list(df.columns)}")

        # 尝试写入数据库
        print(f"\n4. 执行写入测试...")
        try:
            # 先检查数据库中是否已有该基金的分红数据
            with engine.connect() as conn:
                result = conn.execute(text(f"SELECT COUNT(*) FROM fund_div WHERE ts_code = '{test_ts_code}'"))
                before_count = result.scalar()
                print(f"   写入前数据库中该基金分红记录数: {before_count}")

            # 尝试写入
            df.to_sql('fund_div', engine, if_exists='append', index=False,
                     chunksize=1000, method=insert_on_conflict_nothing)

            # 再次检查
            with engine.connect() as conn:
                result = conn.execute(text(f"SELECT COUNT(*) FROM fund_div WHERE ts_code = '{test_ts_code}'"))
                after_count = result.scalar()
                print(f"   写入后数据库中该基金分红记录数: {after_count}")

            if after_count > before_count:
                print(f"   [OK] 成功写入 {after_count - before_count} 条记录！")
            else:
                print(f"   [WARNING] 没有新增记录，可能存在主键冲突（DO NOTHING）")

        except Exception as e:
            print(f"   [ERROR] 写入失败: {e}")

    # 检查 insert_on_conflict_nothing 函数中的主键检测逻辑
    print(f"\n5. 检查主键检测逻辑...")
    with engine.connect() as conn:
        # 直接检查 fund_div 表的主键
        result = conn.execute(text("""
            SELECT a.attname as column_name
            FROM pg_index i
            JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
            WHERE i.indrelid = 'fund_div'::regclass
            AND i.indisprimary
        """))
        pk = [r[0] for r in result.fetchall()]
        print(f"   PostgreSQL 主键检测结果: {pk}")

        # 检查是否有重复的主键记录
        result = conn.execute(text("""
            SELECT ts_code, ann_date, ex_date, COUNT(*) as cnt
            FROM fund_div
            WHERE ts_code = '110005.OF'
            GROUP BY ts_code, ann_date, ex_date
            HAVING COUNT(*) > 1
        """))
        duplicates = result.fetchall()
        if duplicates:
            print(f"   发现重复主键记录: {duplicates}")
        else:
            print(f"   无重复主键记录")

    print("\n=== 诊断完成 ===")

if __name__ == '__main__':
    debug_fund_div()