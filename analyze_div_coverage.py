#!/usr/bin/env python
# -*- coding: utf-8 -*-

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from sqlalchemy import create_engine, text
from database.database import DATABASE_URL
from data_ingestion.tushare_api import fund_div

engine = create_engine(DATABASE_URL)

def analyze_div_missing_pattern():
    """分析分红数据缺失的模式"""
    
    print("="*80)
    print("分红数据缺失深度分析")
    print("="*80)

    with engine.connect() as conn:
        # 1. 统计各类型基金的分红覆盖情况
        print("\n[1] 各类型基金分红覆盖率")
        print("-"*60)
        
        result = conn.execute(text("""
            SELECT f.fund_type,
                   COUNT(DISTINCT f.ts_code) as total_funds,
                   COUNT(DISTINCT d.ts_code) as has_div,
                   ROUND(CAST(COUNT(DISTINCT d.ts_code) AS NUMERIC) / COUNT(DISTINCT f.ts_code) * 100, 2) as coverage_rate
            FROM fund_basic f
            LEFT JOIN fund_div d ON f.ts_code = d.ts_code
            WHERE f.status = 'L'
            GROUP BY f.fund_type
            ORDER BY total_funds DESC
        """))
        
        print(f"{'类型':<15} {'总数':<8} {'有分红':<8} {'覆盖率(%)'}")
        print("-"*60)
        for row in result:
            print(f"{row[0][:13]:<15} {row[1]:<8} {row[2]:<8} {row[3]:<8}")

        # 2. 找出有持仓但无分红的基金（按净值记录数排序）
        print("\n[2] 有持仓但无分红的基金（可能是API限制导致）")
        print("-"*60)
        
        result = conn.execute(text("""
            SELECT f.ts_code, f.name, f.fund_type,
                   (SELECT COUNT(*) FROM fund_nav n WHERE n.ts_code = f.ts_code) as nav_count,
                   (SELECT COUNT(*) FROM fund_portfolio p WHERE p.ts_code = f.ts_code) as port_count
            FROM fund_basic f
            WHERE f.status = 'L'
              AND EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = f.ts_code)
              AND EXISTS (SELECT 1 FROM fund_portfolio p WHERE p.ts_code = f.ts_code)
              AND NOT EXISTS (SELECT 1 FROM fund_div d WHERE d.ts_code = f.ts_code)
            ORDER BY nav_count DESC
            LIMIT 30
        """))
        
        print(f"{'代码':<12} {'名称':<20} {'类型':<10} {'净值数':<8} {'持仓数'}")
        print("-"*60)
        funds_to_check = []
        for row in result:
            funds_to_check.append(row[0])
            print(f"{row[0]:<12} {row[1][:18]:<20} {row[2][:8]:<10} {row[3]:<8} {row[4]}")

        # 3. 调用Tushare API验证这些基金是否真的没有分红数据
        print("\n[3] 调用Tushare API验证分红数据")
        print("-"*60)
        
        print(f"{'代码':<12} {'名称':<20} {'DB分红数':<10} {'Tushare分红数':<15} {'状态'}")
        print("-"*60)
        
        missing_in_db_but_has_in_tushare = []
        
        for ts_code in funds_to_check[:10]:  # 限制查询数量避免触发限流
            # 查询数据库
            result = conn.execute(text("SELECT COUNT(*) FROM fund_div WHERE ts_code = :ts_code"), {"ts_code": ts_code})
            db_count = result.scalar()
            
            # 查询Tushare
            try:
                df = fund_div(ts_code=ts_code)
                tushare_count = len(df)
                
                # 获取基金名称
                result = conn.execute(text("SELECT name FROM fund_basic WHERE ts_code = :ts_code"), {"ts_code": ts_code})
                name = result.scalar() or "未知"
                
                if tushare_count > 0 and db_count == 0:
                    status = "[缺失]"
                    missing_in_db_but_has_in_tushare.append((ts_code, name, tushare_count))
                elif tushare_count == 0 and db_count == 0:
                    status = "[确实无]"
                else:
                    status = "[正常]"
                
                print(f"{ts_code:<12} {name[:18]:<20} {db_count:<10} {tushare_count:<15} {status}")
                
            except Exception as e:
                print(f"{ts_code:<12} {'API错误':<20} {db_count:<10} {'-':<15} [API错误: {str(e)[:20]}...]")

        # 4. 输出需要补全的基金列表
        if missing_in_db_but_has_in_tushare:
            print("\n[4] 需要补全分红数据的基金")
            print("-"*60)
            print(f"共 {len(missing_in_db_but_has_in_tushare)} 只基金在Tushare有分红但数据库缺失:")
            for ts_code, name, count in missing_in_db_but_has_in_tushare:
                print(f"  {ts_code} {name}: {count} 条分红记录")

    return missing_in_db_but_has_in_tushare

def analyze_div_time_distribution():
    """分析分红数据的时间分布"""
    print("\n[5] 分红数据时间分布分析")
    print("="*60)

    with engine.connect() as conn:
        # 按年份统计
        result = conn.execute(text("""
            SELECT EXTRACT(YEAR FROM ann_date) as year,
                   COUNT(*) as total_records,
                   COUNT(DISTINCT ts_code) as fund_count
            FROM fund_div
            GROUP BY year
            ORDER BY year DESC
        """))
        
        print("年度分红记录统计:")
        print(f"{'年份':<8} {'记录数':<12} {'基金数':<10}")
        print("-"*35)
        for row in result:
            print(f"{int(row[0]):<8} {row[1]:<12} {row[2]:<10}")

        # 检查最近一年的分红记录
        result = conn.execute(text("""
            SELECT COUNT(*) as recent_div,
                   COUNT(DISTINCT ts_code) as recent_funds
            FROM fund_div
            WHERE ann_date >= CURRENT_DATE - INTERVAL '1 year'
        """))
        row = result.fetchone()
        print(f"\n最近一年分红记录: {row[0]} 条, 涉及 {row[1]} 只基金")

if __name__ == "__main__":
    missing_funds = analyze_div_missing_pattern()
    analyze_div_time_distribution()
    
    if missing_funds:
        print(f"\n总结: 发现 {len(missing_funds)} 只基金在Tushare有分红数据但数据库缺失")
        print("建议运行数据更新脚本补全这些基金的分红数据")
