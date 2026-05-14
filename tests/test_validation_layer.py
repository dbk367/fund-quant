"""快速验证数据校验层集成是否正常工作"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pandas as pd
from datetime import date
from src.data_ingestion.data_validation import validate

# 测试 1: fund_nav 脏数据清洗
print("=== 测试 1: fund_nav 脏数据清洗 ===")
dirty_nav = pd.DataFrame({
    'ts_code': ['000001.OF', '000001.OF', '000002.OF', '000003.OF'],
    'nav_date': [date(2024, 1, 1), date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 3)],
    'unit_nav': [1.0, 0.0, -0.5, 1.2],
    'accum_nav': [1.5, 1.5, 1.8, 1.3],
    'adj_nav': [1.2, 1.2, 1.6, 1500.0],
})
print(f"原始数据: {len(dirty_nav)} 条")
print(dirty_nav.to_string(index=False))

clean, report = validate(dirty_nav, 'fund_nav')
print(f"\n清洗后: {len(clean)} 条")
print(clean.to_string(index=False))
print(f"\n{report}")
assert len(clean) == 1, f"期望剩余1条，实际 {len(clean)}"
assert clean.iloc[0]['ts_code'] == '000001.OF' and clean.iloc[0]['unit_nav'] == 1.0
print("  [PASS] fund_nav 校验逻辑正确\n")

# 测试 2: fund_div 负分红清洗
print("=== 测试 2: fund_div 异常分红清洗 ===")
dirty_div = pd.DataFrame({
    'ts_code': ['000001.OF', '000002.OF'],
    'ann_date': [date(2024, 1, 1), date(2024, 1, 2)],
    'ex_date': [date(2024, 1, 3), date(2024, 1, 4)],
    'div_cash': [0.5, -0.1],
})
clean, report = validate(dirty_div, 'fund_div')
print(f"原始: {len(dirty_div)} 条, 清洗后: {len(clean)} 条")
assert len(clean) == 1
assert clean.iloc[0]['div_cash'] == 0.5
print("  [PASS] fund_div 校验逻辑正确\n")

# 测试 3: fund_basic 非法 status
print("=== 测试 3: fund_basic 非法 status 清洗 ===")
dirty_basic = pd.DataFrame({
    'ts_code': ['000001.OF', '000002.OF', '000003.OF'],
    'status': ['L', 'X', 'D'],
})
clean, report = validate(dirty_basic, 'fund_basic')
print(f"原始: {len(dirty_basic)} 条, 清洗后: {len(clean)} 条")
assert len(clean) == 2
print("  [PASS] fund_basic 校验逻辑正确\n")

# 测试 4: index_daily 涨跌幅异常
print("=== 测试 4: index_daily 涨跌幅异常清洗 ===")
dirty_idx = pd.DataFrame({
    'ts_code': ['000300.SH', '000300.SH'],
    'trade_date': [date(2024, 1, 1), date(2024, 1, 2)],
    'close': [3500.0, 3600.0],
    'pre_close': [3400.0, 3500.0],
    'pct_chg': [2.94, -35.0],
})
clean, report = validate(dirty_idx, 'index_daily')
print(f"原始: {len(dirty_idx)} 条, 清洗后: {len(clean)} 条")
assert len(clean) == 1
print("  [PASS] index_daily 校验逻辑正确\n")

print("=== 所有校验层测试通过 ===")
