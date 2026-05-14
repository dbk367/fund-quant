#!/usr/bin/env python3
"""检查表结构"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.database.database import engine
from sqlalchemy import text

with engine.connect() as conn:
    print("=== fund_div 表结构 ===")
    result = conn.execute(text("""
        SELECT column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_name = 'fund_div'
        ORDER BY ordinal_position
    """))
    for row in result:
        print(f"  {row[0]}: {row[1]} (nullable: {row[2]})")

    print("\n=== fund_nav 表结构 ===")
    result = conn.execute(text("""
        SELECT column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_name = 'fund_nav'
        ORDER BY ordinal_position
    """))
    for row in result:
        print(f"  {row[0]}: {row[1]} (nullable: {row[2]})")

    print("\n=== index_daily 表结构 ===")
    result = conn.execute(text("""
        SELECT column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_name = 'index_daily'
        ORDER BY ordinal_position
    """))
    for row in result:
        print(f"  {row[0]}: {row[1]} (nullable: {row[2]})")