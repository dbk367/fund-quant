#!/usr/bin/env python
# -*- coding: utf-8 -*-

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from data_ingestion.tushare_api import fund_portfolio, fund_manager, fund_div
from sqlalchemy import create_engine, text
from database.database import DATABASE_URL

engine = create_engine(DATABASE_URL)

FUNDS = [
    ('003504.OF', '富国消费主题混合A'),
    ('163806.OF', '泰达宏利红利周期'),
    ('002009.OF', '兴信安盈债券'),
    ('022364.OF', None),
    ('006839.OF', None),
    ('006533.OF', None),
    ('022485.OF', None),
]

def check_db_data(ts_code):
    print(f"\n{'='*70}")
    print(f"[{ts_code}] 数据库数据检查")
    print('='*70)

    with engine.connect() as conn:
        result = conn.execute(text("SELECT COUNT(*) FROM fund_portfolio WHERE ts_code = :ts_code"), {"ts_code": ts_code})
        port_count = result.scalar()
        print(f"DB fund_portfolio: {port_count} 条")

        result = conn.execute(text("SELECT COUNT(*) FROM fund_manager WHERE ts_code = :ts_code"), {"ts_code": ts_code})
        mgr_count = result.scalar()
        print(f"DB fund_manager: {mgr_count} 条")

        result = conn.execute(text("SELECT COUNT(*) FROM fund_div WHERE ts_code = :ts_code"), {"ts_code": ts_code})
        div_count = result.scalar()
        print(f"DB fund_div: {div_count} 条")

def check_fund_portfolio(ts_code):
    print(f"\n{'='*70}")
    print(f"[{ts_code}] fund_portfolio 查询")
    print('='*70)
    try:
        df = fund_portfolio(ts_code=ts_code)
        print(f"Tushare 返回: {len(df)} 条")
        if len(df) > 0:
            print(f"列名: {list(df.columns)}")
            print(df.head().to_string())
        else:
            print("Tushare 返回空数据")
    except Exception as e:
        print(f"查询失败: {e}")

def check_fund_manager(ts_code):
    print(f"\n{'='*70}")
    print(f"[{ts_code}] fund_manager 查询")
    print('='*70)
    try:
        df = fund_manager(ts_code=ts_code)
        print(f"Tushare 返回: {len(df)} 条")
        if len(df) > 0:
            print(f"列名: {list(df.columns)}")
            print(df.to_string())
        else:
            print("Tushare 返回空数据")
    except Exception as e:
        print(f"查询失败: {e}")

def check_fund_div(ts_code):
    print(f"\n{'='*70}")
    print(f"[{ts_code}] fund_div 查询")
    print('='*70)
    try:
        df = fund_div(ts_code=ts_code)
        print(f"Tushare 返回: {len(df)} 条")
        if len(df) > 0:
            print(f"列名: {list(df.columns)}")
            print(df.head(10).to_string())
        else:
            print("Tushare 返回空数据")
    except Exception as e:
        print(f"查询失败: {e}")

def main():
    print("="*70)
    print("Tushare 数据缺失分析")
    print("="*70)

    for ts_code, name in FUNDS:
        print(f"\n>>> 分析基金: {ts_code} {name if name else ''}")

        check_db_data(ts_code)
        check_fund_portfolio(ts_code)
        check_fund_manager(ts_code)
        check_fund_div(ts_code)

    print("\n" + "="*70)
    print("分析完成!")
    print("="*70)

if __name__ == "__main__":
    main()
