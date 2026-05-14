#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
调试脚本：检查缺失数据的基金，分析 Tushare 返回的原始数据
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from data_ingestion import tushare_api as ts_api
from sqlalchemy import create_engine, text
from database.database import DATABASE_URL
import pandas as pd

engine = create_engine(DATABASE_URL)

# 选择几只缺失严重的基金进行调试
MISSING_FUNDS = [
    '110011.OF',  # 缺失率 71.4%
    '100038.OF',  # 缺失率 66.7%
    '001216.OF',  # 缺失率 66.7%
    '000186.OF',  # 缺失率 60.2%
    '110017.OF',  # 缺失率 57.7%
]

def debug_missing_data():
    """调试缺失数据的原因"""
    print("=" * 80)
    print("调试缺失数据的原因")
    print("=" * 80)
    
    for ts_code in MISSING_FUNDS:
        print(f"\n{'=' * 80}")
        print(f"基金代码: {ts_code}")
        print(f"{'=' * 80}")
        
        # 从 Tushare 获取原始数据
        print("\n【1】从 Tushare 获取原始数据...")
        df = ts_api.fund_div(ts_code=ts_code)
        
        if df is None or df.empty:
            print("  Tushare 无数据")
            continue
        
        print(f"  Tushare 返回总记录数: {len(df)}")
        print(f"\n  原始数据前5行:")
        print(df.head())
        
        print(f"\n  原始数据列名: {df.columns.tolist()}")
        print(f"\n  原始数据类型:")
        print(df.dtypes)
        
        # 检查空值情况
        print(f"\n  空值统计:")
        print(df.isnull().sum())
        
        # 检查 ann_date 和 ex_date 的空值
        ann_date_null = df['ann_date'].isnull().sum()
        ex_date_null = df['ex_date'].isnull().sum()
        both_null = df[['ann_date', 'ex_date']].isnull().all(axis=1).sum()
        
        print(f"\n  ann_date 为空: {ann_date_null} 条")
        print(f"  ex_date 为空: {ex_date_null} 条")
        print(f"  两者都为空: {both_null} 条")
        
        # 模拟 retry_fund_div.py 的处理逻辑
        print(f"\n【2】模拟 retry_fund_div.py 的处理逻辑...")
        df_filtered = df.copy()
        df_filtered.dropna(subset=['ann_date', 'ex_date'], inplace=True)
        print(f"  删除空值后剩余: {len(df_filtered)} 条")
        print(f"  被删除的记录数: {len(df) - len(df_filtered)} 条")
        
        # 查看被删除的记录
        if len(df) > len(df_filtered):
            print(f"\n  被删除的记录示例:")
            dropped = df[df[['ann_date', 'ex_date']].isnull().any(axis=1)]
            print(dropped.head())
        
        # 从数据库查询已有的数据
        print(f"\n【3】从数据库查询已有数据...")
        with engine.connect() as conn:
            query = text("SELECT COUNT(*) FROM fund_div WHERE ts_code = :ts_code")
            db_count = conn.execute(query, {'ts_code': ts_code}).scalar()
            print(f"  数据库中的记录数: {db_count}")
            
            if db_count > 0:
                query = text("""
                    SELECT ts_code, ann_date, ex_date, div_cash
                    FROM fund_div 
                    WHERE ts_code = :ts_code 
                    ORDER BY ann_date DESC 
                    LIMIT 5
                """)
                result = conn.execute(query, {'ts_code': ts_code})
                print(f"\n  数据库中最新的5条记录:")
                for row in result:
                    print(f"    {row[0]} | {row[1]} | {row[2]} | {row[3]}")
        
        # 对比分析
        print(f"\n【4】对比分析")
        print(f"  Tushare 总记录数: {len(df)}")
        print(f"  过滤后记录数: {len(df_filtered)}")
        print(f"  数据库记录数: {db_count}")
        print(f"  预期记录数: {len(df)}")
        print(f"  缺失记录数: {len(df) - db_count}")
        print(f"  缺失率: {(len(df) - db_count) / len(df) * 100:.1f}%")
        
        if len(df_filtered) < len(df):
            print(f"\n  ⚠️  警告: 有 {len(df) - len(df_filtered)} 条记录因空值被过滤掉！")
            print(f"  这可能是数据缺失的主要原因。")

if __name__ == "__main__":
    debug_missing_data()
