#!/usr/bin/env python
# -*- coding: utf-8 -*-

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from sqlalchemy import create_engine, text
from database.database import DATABASE_URL

engine = create_engine(DATABASE_URL)

FUNDS = ['003504', '163806', '002009', '022364', '006839', '006533', '022485']

def add_ts_code(fund_code):
    if '.' in fund_code:
        return fund_code
    if fund_code.startswith('00') or fund_code.startswith('02'):
        return f"{fund_code}.OF"
    elif fund_code.startswith('16'):
        return f"{fund_code}.OF"
    elif fund_code.startswith('50') or fund_code.startswith('51'):
        return f"{fund_code}.SH"
    elif fund_code.startswith('00'):
        return f"{fund_code}.SZ"
    else:
        return f"{fund_code}.OF"

def verify_fund_basic(conn, ts_codes):
    print("\n" + "=" * 70)
    print("[1] fund_basic")
    print("=" * 70)

    placeholders = ','.join([f"'{c}'" for c in ts_codes])
    query = f"SELECT ts_code, name, fund_type, status, found_date, list_date FROM fund_basic WHERE ts_code IN ({placeholders})"
    result = conn.execute(text(query))

    for row in result:
        print(f"\n[{row[0]}]")
        print(f"  name: {row[1]}")
        print(f"  type: {row[2]}")
        print(f"  status: {row[3]}")
        print(f"  found_date: {row[4]}")
        print(f"  list_date: {row[5]}")

def verify_fund_nav(conn, ts_codes):
    print("\n" + "=" * 70)
    print("[2] fund_nav")
    print("=" * 70)

    for ts_code in ts_codes:
        query = text("""
            SELECT COUNT(*) as cnt, MIN(nav_date) as min_date, MAX(nav_date) as max_date,
                   MIN(unit_nav) as min_nav, MAX(unit_nav) as max_nav
            FROM fund_nav WHERE ts_code = :ts_code
        """)
        result = conn.execute(query, {"ts_code": ts_code}).fetchone()
        cnt, min_date, max_date, min_nav, max_nav = result[0], result[1], result[2], result[3], result[4]

        print(f"\n[{ts_code}]")
        print(f"  nav_count: {cnt}")
        print(f"  nav_date_range: {min_date} ~ {max_date}")
        print(f"  unit_nav_range: {min_nav:.4f} ~ {max_nav:.4f}")

def verify_fund_portfolio(conn, ts_codes):
    print("\n" + "=" * 70)
    print("[3] fund_portfolio")
    print("=" * 70)

    for ts_code in ts_codes:
        query = text("""
            SELECT COUNT(*) as cnt, COUNT(DISTINCT symbol) as stock_cnt,
                   MIN(ann_date) as min_date, MAX(ann_date) as max_date
            FROM fund_portfolio WHERE ts_code = :ts_code
        """)
        result = conn.execute(query, {"ts_code": ts_code}).fetchone()
        cnt, stock_cnt, min_date, max_date = result[0], result[1], result[2], result[3]

        print(f"\n[{ts_code}]")
        print(f"  portfolio_count: {cnt}")
        print(f"  stock_count: {stock_cnt}")
        print(f"  ann_date_range: {min_date} ~ {max_date}")

        if cnt > 0:
            top_stocks = conn.execute(text("""
                SELECT symbol, name, stk_mkv_ratio
                FROM fund_portfolio
                WHERE ts_code = :ts_code
                ORDER BY stk_mkv_ratio DESC LIMIT 5
            """), {"ts_code": ts_code})
            print("  top_5_stocks:")
            for row in top_stocks:
                print(f"    - {row[0]} {row[1]}: {row[2]:.2f}%")

def verify_fund_manager(conn, ts_codes):
    print("\n" + "=" * 70)
    print("[4] fund_manager")
    print("=" * 70)

    for ts_code in ts_codes:
        query = text("""
            SELECT name, begin_date, end_date, ann_date
            FROM fund_manager WHERE ts_code = :ts_code
            ORDER BY begin_date DESC
        """)
        result = conn.execute(query, {"ts_code": ts_code})

        rows = result.fetchall()
        print(f"\n[{ts_code}]")
        if rows:
            print("  manager_history:")
            for row in rows:
                print(f"    - {row[0]}: {row[1]} ~ {row[2]} (ann: {row[3]})")
        else:
            print("  no_manager_record")

def verify_fund_div(conn, ts_codes):
    print("\n" + "=" * 70)
    print("[5] fund_div")
    print("=" * 70)

    for ts_code in ts_codes:
        query = text("""
            SELECT ann_date, ex_date, record_date, pay_date, div_cash, base_unit
            FROM fund_div WHERE ts_code = :ts_code
            ORDER BY ex_date DESC LIMIT 10
        """)
        result = conn.execute(query, {"ts_code": ts_code})

        rows = result.fetchall()
        print(f"\n[{ts_code}]")
        if rows:
            print("  div_records (recent 10):")
            header = "ann_date     ex_date      record_date  pay_date     div_cash    base_unit"
            print(f"  {header}")
            print(f"  {'-' * 60}")
            for row in rows:
                ann = str(row[0]) if row[0] else 'None'
                ex = str(row[1]) if row[1] else 'None'
                rec = str(row[2]) if row[2] else 'None'
                pay = str(row[3]) if row[3] else 'None'
                div = f"{row[4]:.4f}" if row[4] else 'None'
                bu = str(row[5]) if row[5] else 'None'
                print(f"  {ann:<12} {ex:<12} {rec:<12} {pay:<12} {div:<12} {bu}")
        else:
            print("  no_div_record")

def main():
    print("=" * 70)
    print("Sample Fund Detail Query")
    print("=" * 70)
    print(f"Fund list: {', '.join(FUNDS)}")

    ts_codes = [add_ts_code(f) for f in FUNDS]
    print(f"Full codes: {', '.join(ts_codes)}")

    with engine.connect() as conn:
        verify_fund_basic(conn, ts_codes)
        verify_fund_nav(conn, ts_codes)
        verify_fund_portfolio(conn, ts_codes)
        verify_fund_manager(conn, ts_codes)
        verify_fund_div(conn, ts_codes)

    print("\n" + "=" * 70)
    print("Done!")
    print("=" * 70)

if __name__ == "__main__":
    main()
