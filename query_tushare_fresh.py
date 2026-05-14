#!/usr/bin/env python
# -*- coding: utf-8 -*-

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from data_ingestion.tushare_api import fund_portfolio, fund_manager, fund_div
from sqlalchemy import create_engine, text
from database.database import DATABASE_URL
import pandas as pd

engine = create_engine(DATABASE_URL)

def query_tushare_all():
    """直接调用 Tushare API 查询这些基金的所有数据"""

    funds = {
        '003504.OF': '富国消费主题混合A',
        '163806.OF': '泰达宏利红利周期',
        '002009.OF': '兴信安盈债券',
        '022364.OF': None,
        '006839.OF': None,
        '006533.OF': None,
        '022485.OF': None,
    }

    for ts_code, name in funds.items():
        print(f"\n{'='*70}")
        print(f">>> {ts_code} {name if name else ''}")
        print('='*70)

        print("\n[fund_portfolio]")
        try:
            df = fund_portfolio(ts_code=ts_code)
            print(f"  Tushare 返回: {len(df)} 条")
            if len(df) > 0:
                print(f"  前3条: {df.head(3).to_dict('records')}")
        except Exception as e:
            print(f"  错误: {e}")

        print("\n[fund_manager]")
        try:
            df = fund_manager(ts_code=ts_code)
            print(f"  Tushare 返回: {len(df)} 条")
            if len(df) > 0:
                print(f"  数据: {df[['ts_code','name','begin_date','end_date']].to_dict('records')}")
        except Exception as e:
            print(f"  错误: {e}")

        print("\n[fund_div]")
        try:
            df = fund_div(ts_code=ts_code)
            print(f"  Tushare 返回: {len(df)} 条")
            if len(df) > 0:
                print(f"  前5条: {df.head(5).to_dict('records')}")
            else:
                print("  Tushare 返回空数据")
        except Exception as e:
            print(f"  错误: {e}")

def check_future_div_records():
    """检查数据库中是否有未来的分红记录"""
    print(f"\n{'='*70}")
    print("检查数据库中是否有未来的分红记录")
    print('='*70)

    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT ts_code, ann_date, ex_date, div_cash
            FROM fund_div
            WHERE ex_date > '2026-05-08'
            ORDER BY ts_code, ex_date
        """))

        rows = result.fetchall()
        if rows:
            print(f"\n发现 {len(rows)} 条未来日期的分红记录:")
            for row in rows:
                print(f"  {row[0]}: ann={row[1]}, ex={row[2]}, div={row[3]}")
        else:
            print("无未来日期的分红记录")

if __name__ == "__main__":
    query_tushare_all()
    check_future_div_records()
