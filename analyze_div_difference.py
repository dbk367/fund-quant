#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
分析数据库中已有的记录和 Tushare 返回的记录的差异
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from data_ingestion import tushare_api as ts_api
from sqlalchemy import create_engine, text
from database.database import DATABASE_URL
from data_ingestion.data_updater import DataUpdater
import pandas as pd

engine = create_engine(DATABASE_URL)

# 选择一只缺失严重的基金进行详细分析
TEST_FUND = '000186.OF'  # 缺失率 60.2%

def analyze_difference():
    """分析数据库和 Tushare 的差异"""
    print("=" * 80)
    print(f"分析基金 {TEST_FUND} 的数据差异")
    print("=" * 80)
    
    # 从 Tushare 获取数据
    print("\n【1】从 Tushare 获取数据...")
    df_ts = ts_api.fund_div(ts_code=TEST_FUND)
    print(f"  Tushare 返回总记录数: {len(df_ts)}")
    
    # 处理日期列（模拟 retry_fund_div.py 的处理）
    updater = DataUpdater()
    df_ts_processed = updater._process_date_columns(df_ts, ['ann_date', 'base_date', 'ex_date', 'record_date', 'pay_date'])
    df_ts_processed.dropna(subset=['ann_date', 'ex_date'], inplace=True)
    
    # 选择需要的列
    fund_div_columns = ['ts_code', 'ann_date', 'ex_date', 'base_date',
                       'record_date', 'pay_date', 'base_unit', 'div_cash']
    df_ts_processed = df_ts_processed[fund_div_columns]
    
    print(f"  处理后记录数: {len(df_ts_processed)}")
    print(f"\n  Tushare 数据示例（前5条）:")
    print(df_ts_processed.head())
    
    # 从数据库获取数据
    print(f"\n【2】从数据库获取数据...")
    with engine.connect() as conn:
        query = text("""
            SELECT ts_code, ann_date, ex_date, base_date, record_date, pay_date, base_unit, div_cash
            FROM fund_div 
            WHERE ts_code = :ts_code 
            ORDER BY ann_date
        """)
        result = conn.execute(query, {'ts_code': TEST_FUND})
        db_rows = [dict(row._mapping) for row in result]
    
    df_db = pd.DataFrame(db_rows)
    print(f"  数据库记录数: {len(df_db)}")
    print(f"\n  数据库数据示例（前5条）:")
    print(df_db.head())
    
    # 对比分析
    print(f"\n【3】对比分析")
    
    # 创建主键用于对比
    df_ts_processed['pk'] = df_ts_processed['ts_code'] + '|' + df_ts_processed['ann_date'].astype(str) + '|' + df_ts_processed['ex_date'].astype(str)
    df_db['pk'] = df_db['ts_code'] + '|' + df_db['ann_date'].astype(str) + '|' + df_db['ex_date'].astype(str)
    
    # 找出 Tushare 有但数据库没有的记录
    ts_pks = set(df_ts_processed['pk'].tolist())
    db_pks = set(df_db['pk'].tolist())
    
    missing_in_db = ts_pks - db_pks
    extra_in_db = db_pks - ts_pks
    
    print(f"  Tushare 有但数据库没有的记录数: {len(missing_in_db)}")
    print(f"  数据库有但 Tushare 没有的记录数: {len(extra_in_db)}")
    
    # 显示缺失的记录
    if missing_in_db:
        print(f"\n【4】缺失的记录（前10条）:")
        missing_df = df_ts_processed[df_ts_processed['pk'].isin(list(missing_in_db)[:10])]
        print(missing_df[['ann_date', 'ex_date', 'div_cash', 'base_unit']])
    
    # 显示数据库独有的记录
    if extra_in_db:
        print(f"\n【5】数据库独有的记录（前10条）:")
        extra_df = df_db[df_db['pk'].isin(list(extra_in_db)[:10])]
        print(extra_df[['ann_date', 'ex_date', 'div_cash', 'base_unit']])
    
    # 检查日期格式
    print(f"\n【6】日期格式检查")
    print(f"  Tushare ann_date 类型: {df_ts_processed['ann_date'].dtype}")
    print(f"  数据库 ann_date 类型: {df_db['ann_date'].dtype}")
    print(f"\n  Tushare ex_date 类型: {df_ts_processed['ex_date'].dtype}")
    print(f"  数据库 ex_date 类型: {df_db['ex_date'].dtype}")
    
    # 检查是否有重复的主键
    print(f"\n【7】主键重复检查")
    ts_pk_counts = df_ts_processed['pk'].value_counts()
    db_pk_counts = df_db['pk'].value_counts()
    
    ts_duplicates = ts_pk_counts[ts_pk_counts > 1]
    db_duplicates = db_pk_counts[db_pk_counts > 1]
    
    print(f"  Tushare 中重复的主键数: {len(ts_duplicates)}")
    print(f"  数据库中重复的主键数: {len(db_duplicates)}")
    
    if not ts_duplicates.empty:
        print(f"\n  Tushare 重复的主键示例:")
        print(ts_duplicates.head())
    
    if not db_duplicates.empty:
        print(f"\n  数据库重复的主键示例:")
        print(db_duplicates.head())

if __name__ == "__main__":
    analyze_difference()
