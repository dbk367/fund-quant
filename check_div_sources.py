#!/usr/bin/env python
# -*- coding: utf-8 -*-

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from sqlalchemy import create_engine, text
from database.database import DATABASE_URL

engine = create_engine(DATABASE_URL)

FUNDS = ['003504.OF', '163806.OF', '002009.OF', '022364.OF', '006839.OF', '006533.OF', '022485.OF']

def check_div_sources():
    print("=" * 80)
    print("检查数据库中分红记录的详细信息")
    print("=" * 80)

    for ts_code in FUNDS:
        print(f"\n[{ts_code}]")
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT ann_date, ex_date, record_date, pay_date, div_cash, base_unit
                FROM fund_div WHERE ts_code = :ts_code ORDER BY ex_date DESC
            """), {"ts_code": ts_code})

            rows = result.fetchall()
            if rows:
                print(f"  共 {len(rows)} 条分红记录:")
                for row in rows[:5]:
                    print(f"    ann={row[0]}, ex={row[1]}, record={row[2]}, pay={row[3]}, div={row[4]:.4f}, base={row[5]}")
            else:
                print("  无分红记录")

if __name__ == "__main__":
    check_div_sources()
