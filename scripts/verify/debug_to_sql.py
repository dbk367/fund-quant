"""诊断 to_sql 报错原因"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

from src.analytics.adjustment import _calc_adjusted_for_single

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

with engine.connect() as conn:
    nav = pd.read_sql(
        text("SELECT ts_code, nav_date, unit_nav, accum_nav FROM fund_nav WHERE ts_code = '000001.OF' ORDER BY nav_date"),
        conn
    )
    div = pd.read_sql(
        text("SELECT ts_code, ex_date, div_cash FROM fund_div WHERE ts_code = '000001.OF' AND div_cash > 0 ORDER BY ex_date"),
        conn
    )

calc = _calc_adjusted_for_single(nav, div)
print('=== dtypes ===')
print(calc.dtypes)
print('\n=== head ===')
print(calc.head())
print('\n=== nav_date sample ===')
print(type(calc['nav_date'].iloc[0]), calc['nav_date'].iloc[0])

# 尝试写入
try:
    calc[['ts_code', 'nav_date', 'unit_nav', 'accum_nav', 'adj_factor', 'adj_nav_calc', 'daily_return']].to_sql(
        'fund_return', engine, if_exists='append', index=False, chunksize=1000
    )
    print('直接 to_sql 成功')
except Exception as e:
    print(f'直接 to_sql 失败: {e}')
