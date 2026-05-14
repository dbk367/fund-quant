#!/usr/bin/env python3
"""检查 fund_div 数据完整性"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.database.database import engine
from sqlalchemy import text

def check_fund_div_completeness():
    print("=== fund_div 数据完整性检查 ===\n")
    
    with engine.connect() as conn:
        # 1. 基本统计
        result = conn.execute(text("SELECT COUNT(*) FROM fund_div"))
        div_count = result.scalar()
        
        result = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_div"))
        funds_with_div = result.scalar()
        
        result = conn.execute(text("SELECT COUNT(*) FROM fund_basic WHERE status = 'L'"))
        active_funds = result.scalar()
        
        print(f"fund_div 总记录数: {div_count:,}")
        print(f"有分红记录的基金数: {funds_with_div:,}")
        print(f"当前上市基金总数: {active_funds:,}")
        print(f"覆盖率: {funds_with_div/active_funds*100:.2f}%")
        
        # 2. 检查是否有基金应该有分红但没有
        print("\n检查分红基金与基金基础表的匹配情况:")
        result = conn.execute(text("""
            SELECT COUNT(*) FROM fund_basic fb
            WHERE fb.status = 'L' 
            AND fb.fund_type IN ('股票型', '混合型', '债券型')
            AND NOT EXISTS (
                SELECT 1 FROM fund_div fd WHERE fd.ts_code = fb.ts_code
            )
        """))
        missing_div = result.scalar()
        print(f"股票/混合/债券型基金中无分红记录的: {missing_div:,} 只")
        
        # 3. 按基金类型统计分红情况
        print("\n按基金类型统计分红情况:")
        result = conn.execute(text("""
            SELECT fb.fund_type, 
                   COUNT(DISTINCT fb.ts_code) as total,
                   COUNT(DISTINCT fd.ts_code) as has_div
            FROM fund_basic fb
            LEFT JOIN fund_div fd ON fb.ts_code = fd.ts_code
            WHERE fb.status = 'L' AND fb.fund_type IS NOT NULL
            GROUP BY fb.fund_type
            ORDER BY total DESC
        """))
        for row in result:
            coverage = row[2]/row[1]*100 if row[1] > 0 else 0
            print(f"   {row[0]}: 总数 {row[1]:,}, 有分红 {row[2]:,} ({coverage:.1f}%)")
        
        # 4. 日期范围
        result = conn.execute(text("SELECT MIN(ann_date), MAX(ann_date) FROM fund_div"))
        min_date, max_date = result.fetchone()
        print(f"\n分红公告日期范围: {min_date} 至 {max_date}")
        
        # 5. 最近一年的分红记录数
        result = conn.execute(text("""
            SELECT COUNT(*) FROM fund_div 
            WHERE ann_date >= CURRENT_DATE - INTERVAL '1 year'
        """))
        recent_div = result.scalar()
        print(f"最近一年分红记录数: {recent_div:,}")

    print("\n=== 检查完成 ===")

if __name__ == '__main__':
    check_fund_div_completeness()