#!/usr/bin/env python
# -*- coding: utf-8 -*-

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from sqlalchemy import create_engine, text
from database.database import DATABASE_URL

engine = create_engine(DATABASE_URL)

def check_db_div_for_funds():
    """检查数据库中这些基金的分红数据"""

    funds = ['003504.OF', '163806.OF', '002009.OF']

    with engine.connect() as conn:
        for ts_code in funds:
            print(f"\n[{ts_code}]")
            result = conn.execute(text("""
                SELECT COUNT(*) FROM fund_div WHERE ts_code = :ts_code
            """), {"ts_code": ts_code})
            count = result.scalar()
            print(f"  fund_div count: {count}")

            if count > 0:
                result = conn.execute(text("""
                    SELECT ann_date, ex_date, div_cash FROM fund_div
                    WHERE ts_code = :ts_code ORDER BY ex_date DESC LIMIT 5
                """), {"ts_code": ts_code})
                for row in result:
                    print(f"    {row[0]} | {row[1]} | {row[2]}")

def check_nav_count():
    """检查净值记录数"""
    print("\n" + "="*60)
    print("净值记录数检查")
    print("="*60)

    funds = ['003504.OF', '163806.OF', '002009.OF', '022364.OF', '006839.OF', '006533.OF', '022485.OF']

    with engine.connect() as conn:
        for ts_code in funds:
            result = conn.execute(text("""
                SELECT COUNT(*) FROM fund_nav WHERE ts_code = :ts_code
            """), {"ts_code": ts_code})
            count = result.scalar()
            print(f"  {ts_code}: {count}")

def check_when_data_updated():
    """检查数据库中数据的更新时间"""
    print("\n" + "="*60)
    print("数据更新检查")
    print("="*60)

    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT ts_code, MAX(nav_date) as latest_nav_date
            FROM fund_nav
            WHERE ts_code IN ('003504.OF', '163806.OF', '002009.OF')
            GROUP BY ts_code
        """))
        print("\n净值最新日期:")
        for row in result:
            print(f"  {row[0]}: {row[1]}")

        result = conn.execute(text("""
            SELECT ts_code, MAX(ann_date) as latest_ann_date
            FROM fund_portfolio
            WHERE ts_code IN ('006839.OF', '006533.OF')
            GROUP BY ts_code
        """))
        print("\n持仓最新公告日期:")
        for row in result:
            print(f"  {row[0]}: {row[1]}")

if __name__ == "__main__":
    check_db_div_for_funds()
    check_nav_count()
    check_when_data_updated()
