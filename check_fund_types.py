#!/usr/bin/env python3
"""统计数据库中各类型基金数量"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.database.database import engine
from sqlalchemy import text

def check_fund_types():
    print("=== 基金类型分布统计 ===\n")
    
    with engine.connect() as conn:
        # 按基金类型统计
        print("1. 按基金类型统计:")
        result = conn.execute(text("""
            SELECT fund_type, COUNT(*) as count
            FROM fund_basic
            WHERE fund_type IS NOT NULL
            GROUP BY fund_type
            ORDER BY count DESC
        """))
        total = 0
        for row in result:
            print(f"   {row[0]}: {row[1]:,} 只")
            total += row[1]
        print(f"   ---")
        print(f"   合计: {total:,} 只")
        
        # 按基金状态统计
        print("\n2. 按基金状态统计:")
        result = conn.execute(text("""
            SELECT status, COUNT(*) as count,
                   ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM fund_basic), 2) as percentage
            FROM fund_basic
            GROUP BY status
            ORDER BY count DESC
        """))
        status_map = {'L': '上市交易中', 'I': '发行中', 'D': '已退市'}
        for row in result:
            status_name = status_map.get(row[0], row[0])
            print(f"   {status_name} ({row[0]}): {row[1]:,} 只 ({row[2]}%)")
        
        # 按投资类型统计（股票型、混合型、债券型等）
        print("\n3. 按投资类型统计:")
        result = conn.execute(text("""
            SELECT invest_type, COUNT(*) as count
            FROM fund_basic
            WHERE invest_type IS NOT NULL
            GROUP BY invest_type
            ORDER BY count DESC
        """))
        for row in result:
            print(f"   {row[0]}: {row[1]:,} 只")

    print("\n=== 统计完成 ===")

if __name__ == '__main__':
    check_fund_types()