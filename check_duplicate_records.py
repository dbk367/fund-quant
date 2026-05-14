#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
检查重复记录的具体内容
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from data_ingestion import tushare_api as ts_api
from data_ingestion.data_updater import DataUpdater
import pandas as pd

# 选择一只有重复记录的基金
TEST_FUND = '000186.OF'

def check_duplicates():
    """检查重复记录"""
    print("=" * 80)
    print(f"检查基金 {TEST_FUND} 的重复记录")
    print("=" * 80)
    
    # 从 Tushare 获取数据
    df = ts_api.fund_div(ts_code=TEST_FUND)
    
    # 处理日期列
    updater = DataUpdater()
    df = updater._process_date_columns(df, ['ann_date', 'base_date', 'ex_date', 'record_date', 'pay_date'])
    df.dropna(subset=['ann_date', 'ex_date'], inplace=True)
    
    # 选择需要的列
    fund_div_columns = ['ts_code', 'ann_date', 'ex_date', 'base_date',
                       'record_date', 'pay_date', 'base_unit', 'div_cash']
    df = df[fund_div_columns]
    
    # 创建主键
    df['pk'] = df['ts_code'] + '|' + df['ann_date'].astype(str) + '|' + df['ex_date'].astype(str)
    
    # 找出重复的主键
    pk_counts = df['pk'].value_counts()
    duplicates = pk_counts[pk_counts > 1]
    
    print(f"\n重复的主键数量: {len(duplicates)}")
    print(f"重复记录总数: {duplicates.sum()}")
    
    # 显示重复记录的详细信息
    for pk in duplicates.index[:5]:  # 只显示前5个
        print(f"\n{'=' * 80}")
        print(f"主键: {pk}")
        print(f"重复次数: {duplicates[pk]}")
        print(f"{'=' * 80}")
        
        duplicate_rows = df[df['pk'] == pk]
        print(duplicate_rows.to_string())
        
        # 检查这些记录是否完全相同
        if len(duplicate_rows) > 1:
            # 删除主键列，比较其他列
            cols_to_compare = [c for c in duplicate_rows.columns if c != 'pk']
            first_row = duplicate_rows[cols_to_compare].iloc[0]
            
            all_same = True
            for i in range(1, len(duplicate_rows)):
                current_row = duplicate_rows[cols_to_compare].iloc[i]
                if not first_row.equals(current_row):
                    all_same = False
                    break
            
            if all_same:
                print(f"\n  >>> 这些记录完全相同，可以安全去重")
            else:
                print(f"\n  >>> 这些记录不完全相同，需要进一步分析")
                # 显示差异
                for i in range(1, len(duplicate_rows)):
                    diff_cols = []
                    for col in cols_to_compare:
                        if pd.isna(first_row[col]) and pd.isna(duplicate_rows[cols_to_compare].iloc[i][col]):
                            continue
                        elif first_row[col] != duplicate_rows[cols_to_compare].iloc[i][col]:
                            diff_cols.append(col)
                    
                    if diff_cols:
                        print(f"\n  记录 {i} 与记录 0 的差异列: {diff_cols}")
                        for col in diff_cols:
                            print(f"    {col}: 记录0={first_row[col]}, 记录{i}={duplicate_rows[cols_to_compare].iloc[i][col]}")

if __name__ == "__main__":
    check_duplicates()
