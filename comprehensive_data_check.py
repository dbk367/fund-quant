#!/usr/bin/env python
# -*- coding: utf-8 -*-

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from sqlalchemy import create_engine, text
from database.database import DATABASE_URL

engine = create_engine(DATABASE_URL)

def check_all_fund_data():
    """全面检查所有基金的数据完整性"""
    
    print("="*80)
    print("全面数据完整性检查")
    print("="*80)

    with engine.connect() as conn:
        # 获取所有活跃基金
        result = conn.execute(text("SELECT ts_code, name FROM fund_basic WHERE status = 'L'"))
        active_funds = result.fetchall()
        print(f"\n总活跃基金数: {len(active_funds)}")

        # 统计各表数据
        result = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_nav"))
        nav_funds = result.scalar()
        print(f"有净值数据的基金: {nav_funds}")

        result = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_portfolio"))
        port_funds = result.scalar()
        print(f"有持仓数据的基金: {port_funds}")

        result = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_manager"))
        mgr_funds = result.scalar()
        print(f"有基金经理数据的基金: {mgr_funds}")

        result = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_div"))
        div_funds = result.scalar()
        print(f"有分红数据的基金: {div_funds}")

        # 找出缺少持仓数据的基金（但有净值数据）
        print("\n" + "="*80)
        print("缺少持仓数据的基金（有净值但无持仓）")
        print("="*80)
        
        result = conn.execute(text("""
            SELECT f.ts_code, f.name, f.fund_type, 
                   (SELECT COUNT(*) FROM fund_nav n WHERE n.ts_code = f.ts_code) as nav_count
            FROM fund_basic f
            WHERE f.status = 'L'
              AND EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = f.ts_code)
              AND NOT EXISTS (SELECT 1 FROM fund_portfolio p WHERE p.ts_code = f.ts_code)
            ORDER BY nav_count DESC
            LIMIT 50
        """))
        
        missing_port = result.fetchall()
        print(f"共有 {len(missing_port)} 只基金有净值但无持仓数据")
        print("\n前20只:")
        print(f"{'代码':<12} {'名称':<20} {'类型':<10} {'净值记录数'}")
        print("-"*60)
        for row in missing_port[:20]:
            print(f"{row[0]:<12} {row[1][:18]:<20} {row[2][:8]:<10} {row[3]}")

        # 找出缺少基金经理数据的基金
        print("\n" + "="*80)
        print("缺少基金经理数据的基金（有净值但无经理）")
        print("="*80)
        
        result = conn.execute(text("""
            SELECT f.ts_code, f.name, f.fund_type,
                   (SELECT COUNT(*) FROM fund_nav n WHERE n.ts_code = f.ts_code) as nav_count
            FROM fund_basic f
            WHERE f.status = 'L'
              AND EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = f.ts_code)
              AND NOT EXISTS (SELECT 1 FROM fund_manager m WHERE m.ts_code = f.ts_code)
            ORDER BY nav_count DESC
            LIMIT 50
        """))
        
        missing_mgr = result.fetchall()
        print(f"共有 {len(missing_mgr)} 只基金有净值但无经理数据")
        print("\n前20只:")
        print(f"{'代码':<12} {'名称':<20} {'类型':<10} {'净值记录数'}")
        print("-"*60)
        for row in missing_mgr[:20]:
            print(f"{row[0]:<12} {row[1][:18]:<20} {row[2][:8]:<10} {row[3]}")

        # 分析基金类型与数据完整性的关系
        print("\n" + "="*80)
        print("基金类型数据完整性分析")
        print("="*80)
        
        result = conn.execute(text("""
            SELECT f.fund_type, 
                   COUNT(DISTINCT f.ts_code) as total,
                   COUNT(DISTINCT n.ts_code) as has_nav,
                   COUNT(DISTINCT p.ts_code) as has_portfolio,
                   COUNT(DISTINCT m.ts_code) as has_manager,
                   COUNT(DISTINCT d.ts_code) as has_div
            FROM fund_basic f
            LEFT JOIN fund_nav n ON f.ts_code = n.ts_code
            LEFT JOIN fund_portfolio p ON f.ts_code = p.ts_code
            LEFT JOIN fund_manager m ON f.ts_code = m.ts_code
            LEFT JOIN fund_div d ON f.ts_code = d.ts_code
            WHERE f.status = 'L'
            GROUP BY f.fund_type
            ORDER BY total DESC
        """))
        
        print(f"{'类型':<15} {'总数':<6} {'净值':<6} {'持仓':<6} {'经理':<6} {'分红':<6}")
        print("-"*60)
        for row in result:
            print(f"{row[0][:13]:<15} {row[1]:<6} {row[2]:<6} {row[3]:<6} {row[4]:<6} {row[5]:<6}")

        # 检查近期成立的基金数据完整性
        print("\n" + "="*80)
        print("2024年之后成立的新基金数据完整性")
        print("="*80)
        
        result = conn.execute(text("""
            SELECT f.ts_code, f.name, f.found_date, f.fund_type,
                   CASE WHEN EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = f.ts_code) THEN 'Y' ELSE 'N' END as has_nav,
                   CASE WHEN EXISTS (SELECT 1 FROM fund_portfolio p WHERE p.ts_code = f.ts_code) THEN 'Y' ELSE 'N' END as has_portfolio,
                   CASE WHEN EXISTS (SELECT 1 FROM fund_manager m WHERE m.ts_code = f.ts_code) THEN 'Y' ELSE 'N' END as has_manager,
                   CASE WHEN EXISTS (SELECT 1 FROM fund_div d WHERE d.ts_code = f.ts_code) THEN 'Y' ELSE 'N' END as has_div
            FROM fund_basic f
            WHERE f.status = 'L' AND f.found_date >= '2024-01-01'
            ORDER BY f.found_date DESC
            LIMIT 30
        """))
        
        print(f"{'代码':<12} {'名称':<20} {'成立日期':<12} {'类型':<10} {'净值'} {'持仓'} {'经理'} {'分红'}")
        print("-"*80)
        for row in result:
            print(f"{row[0]:<12} {row[1][:18]:<20} {str(row[2]):<12} {row[3][:8]:<10} {row[4]:<6} {row[5]:<6} {row[6]:<6} {row[7]:<6}")

def check_div_coverage():
    """检查分红数据的覆盖情况"""
    print("\n" + "="*80)
    print("分红数据覆盖分析")
    print("="*80)

    with engine.connect() as conn:
        # 分析分红记录的时间分布
        result = conn.execute(text("""
            SELECT DATE_TRUNC('year', ann_date) as year, COUNT(*) as count
            FROM fund_div
            GROUP BY year
            ORDER BY year DESC
        """))
        
        print("分红记录年度分布:")
        for row in result:
            print(f"  {row[0].year}: {row[1]:,} 条")

        # 检查分红记录数较少的基金
        result = conn.execute(text("""
            SELECT f.ts_code, f.name, f.fund_type,
                   (SELECT COUNT(*) FROM fund_nav n WHERE n.ts_code = f.ts_code) as nav_count,
                   (SELECT COUNT(*) FROM fund_div d WHERE d.ts_code = f.ts_code) as div_count
            FROM fund_basic f
            WHERE f.status = 'L'
              AND EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = f.ts_code)
            ORDER BY div_count ASC, nav_count DESC
            LIMIT 50
        """))
        
        print("\n分红记录较少但净值记录较多的基金:")
        print(f"{'代码':<12} {'名称':<20} {'类型':<10} {'净值数':<8} {'分红数'}")
        print("-"*60)
        for row in result[:30]:
            print(f"{row[0]:<12} {row[1][:18]:<20} {row[2][:8]:<10} {row[3]:<8} {row[4]}")

if __name__ == "__main__":
    check_all_fund_data()
    check_div_coverage()
