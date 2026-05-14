#!/usr/bin/env python3
"""检查 fund_div 数据质量"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.database.database import engine
from sqlalchemy import text
import pandas as pd

def check_fund_div():
    print("=== 检查 fund_div 数据质量 ===\n")

    with engine.connect() as conn:
        # 1. 记录总数
        result = conn.execute(text("SELECT COUNT(*) FROM fund_div"))
        total = result.scalar()
        print(f"1. 分红记录总数: {total:,}")

        # 2. 有分红记录的基金数
        result = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_div"))
        funds_with_div = result.scalar()
        print(f"2. 有分红记录的基金数: {funds_with_div:,}")

        # 3. 日期范围
        result = conn.execute(text("SELECT MIN(ann_date), MAX(ann_date) FROM fund_div"))
        min_date, max_date = result.fetchone()
        print(f"3. 分红公告日期范围: {min_date} 至 {max_date}")

        # 4. 每只基金平均分红次数
        result = conn.execute(text("""
            SELECT AVG(div_count) FROM (
                SELECT ts_code, COUNT(*) as div_count
                FROM fund_div
                GROUP BY ts_code
            ) sub
        """))
        avg_div = result.scalar()
        print(f"4. 每只基金平均分红次数: {avg_div:.2f}")

        # 5. 分红次数最多的前10只基金
        print("\n5. 分红次数最多的前10只基金:")
        result = conn.execute(text("""
            SELECT ts_code, COUNT(*) as div_count, MAX(div_cash) as max_div_cash
            FROM fund_div
            GROUP BY ts_code
            ORDER BY div_count DESC
            LIMIT 10
        """))
        for row in result:
            print(f"   {row[0]}: {row[1]}次分红, 最高分红金额: {row[2]:.4f}")

        # 6. 关键字段空值统计
        print("\n6. 关键字段空值统计:")
        fields = ['ts_code', 'ann_date', 'ex_date', 'base_date', 'record_date', 'pay_date', 'base_unit', 'div_cash']
        for field in fields:
            result = conn.execute(text(f"SELECT COUNT(*) FROM fund_div WHERE {field} IS NULL"))
            null_count = result.scalar()
            print(f"   {field}空值: {null_count}")

        # 7. 分红金额统计
        print("\n7. 分红金额(div_cash)统计:")
        result = conn.execute(text("""
            SELECT MIN(div_cash), MAX(div_cash), AVG(div_cash), STDDEV(div_cash)
            FROM fund_div
            WHERE div_cash IS NOT NULL
        """))
        min_div, max_div, avg_div, std_div = result.fetchone()
        print(f"   最小值: {min_div:.4f}")
        print(f"   最大值: {max_div:.4f}")
        print(f"   平均值: {avg_div:.4f}")
        print(f"   标准差: {std_div:.4f}")

        # 8. 重复记录检查
        print("\n8. 重复记录检查:")
        result = conn.execute(text("""
            SELECT ts_code, ann_date, ex_date, COUNT(*) as cnt
            FROM fund_div
            GROUP BY ts_code, ann_date, ex_date
            HAVING COUNT(*) > 1
        """))
        duplicates = result.fetchall()
        if duplicates:
            print(f"   发现 {len(duplicates)} 条重复记录!")
            for d in duplicates[:5]:
                print(f"   {d[0]}, {d[1]}, {d[2]}: {d[3]}次")
        else:
            print("   无重复记录，数据质量良好!")

    print("\n=== fund_div 数据质量检查完成 ===")

if __name__ == '__main__':
    check_fund_div()