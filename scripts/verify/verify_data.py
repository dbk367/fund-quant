#!/usr/bin/env python3
"""验证数据库数据的完整性和正确性"""
import warnings
warnings.filterwarnings('ignore', message="Pandas requires version.*")

import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

def check_fund_basic():
    """检查基金基础信息表"""
    print('=== 检查 fund_basic ===')
    with engine.connect() as conn:
        # 总数
        count = conn.execute(text('SELECT COUNT(*) FROM fund_basic')).scalar()
        print(f"基金总数: {count:,}")
        
        # 状态分布
        status = conn.execute(text("SELECT status, COUNT(*) FROM fund_basic GROUP BY status")).fetchall()
        print("状态分布:")
        for s, c in status:
            print(f"  {s}: {c:,}")
        
        # 类型分布
        types = conn.execute(text("SELECT fund_type, COUNT(*) FROM fund_basic GROUP BY fund_type ORDER BY COUNT(*) DESC")).fetchall()
        print("\n基金类型分布(前10):")
        for t, c in types[:10]:
            print(f"  {t}: {c:,}")
        
        # 检查空值情况
        null_check = conn.execute(text("""
            SELECT 
                COUNT(*) FILTER (WHERE name IS NULL) as name_null,
                COUNT(*) FILTER (WHERE management IS NULL) as management_null,
                COUNT(*) FILTER (WHERE custodian IS NULL) as custodian_null,
                COUNT(*) FILTER (WHERE found_date IS NULL) as found_date_null
            FROM fund_basic
        """)).fetchone()
        print(f"\n关键字段空值统计:")
        print(f"  name空值: {null_check[0]}")
        print(f"  management空值: {null_check[1]}")
        print(f"  custodian空值: {null_check[2]}")
        print(f"  found_date空值: {null_check[3]}")

def check_fund_nav():
    """检查基金净值表"""
    print('\n=== 检查 fund_nav ===')
    with engine.connect() as conn:
        # 总数
        count = conn.execute(text('SELECT COUNT(*) FROM fund_nav')).scalar()
        print(f"净值记录总数: {count:,}")
        
        # 时间范围
        date_range = conn.execute(text("SELECT MIN(nav_date), MAX(nav_date) FROM fund_nav")).fetchone()
        print(f"净值日期范围: {date_range[0]} 至 {date_range[1]}")
        
        # 每只基金平均记录数
        avg_records = conn.execute(text("SELECT AVG(cnt) FROM (SELECT ts_code, COUNT(*) as cnt FROM fund_nav GROUP BY ts_code) t")).scalar()
        print(f"每只基金平均净值记录数: {avg_records:.1f}")
        
        # 检查异常值（净值不能为负）
        neg_nav = conn.execute(text("SELECT COUNT(*) FROM fund_nav WHERE unit_nav < 0 OR accum_nav < 0")).scalar()
        print(f"负净值记录数: {neg_nav}")
        
        # 检查最新日期分布
        recent = conn.execute(text("""
            SELECT nav_date, COUNT(DISTINCT ts_code) as fund_count
            FROM fund_nav
            GROUP BY nav_date
            ORDER BY nav_date DESC
            LIMIT 10
        """)).fetchall()
        print("\n最近10天有净值数据的基金数:")
        for dt, cnt in recent:
            print(f"  {dt}: {cnt:,}")

def check_fund_portfolio():
    """检查基金持仓表"""
    print('\n=== 检查 fund_portfolio ===')
    with engine.connect() as conn:
        # 总数
        count = conn.execute(text('SELECT COUNT(*) FROM fund_portfolio')).scalar()
        print(f"持仓记录总数: {count:,}")
        
        # 报告期分布
        periods = conn.execute(text("""
            SELECT end_date, COUNT(DISTINCT ts_code) as fund_count
            FROM fund_portfolio
            GROUP BY end_date
            ORDER BY end_date DESC
            LIMIT 10
        """)).fetchall()
        print("\n最近10个报告期有持仓数据的基金数:")
        for dt, cnt in periods:
            print(f"  {dt}: {cnt:,}")
        
        # 股票数量分布（每只基金每期平均持仓数）
        avg_stocks = conn.execute(text("SELECT AVG(cnt) FROM (SELECT ts_code, end_date, COUNT(*) as cnt FROM fund_portfolio GROUP BY ts_code, end_date) t")).scalar()
        print(f"\n每只基金每期平均持仓股票数: {avg_stocks:.1f}")

def check_fund_manager():
    """检查基金经理表"""
    print('\n=== 检查 fund_manager ===')
    with engine.connect() as conn:
        # 总数
        count = conn.execute(text('SELECT COUNT(*) FROM fund_manager')).scalar()
        print(f"经理记录总数: {count:,}")
        
        # 不同经理人数
        manager_count = conn.execute(text("SELECT COUNT(DISTINCT name) FROM fund_manager")).scalar()
        print(f"不同经理人数: {manager_count:,}")
        
        # 平均每位经理管理的基金数
        avg_funds = conn.execute(text("SELECT AVG(cnt) FROM (SELECT name, COUNT(DISTINCT ts_code) as cnt FROM fund_manager GROUP BY name) t")).scalar()
        print(f"平均每位经理管理基金数: {avg_funds:.1f}")
        
        # 性别分布
        gender = conn.execute(text("SELECT gender, COUNT(DISTINCT name) FROM fund_manager WHERE gender IS NOT NULL GROUP BY gender")).fetchall()
        print("\n经理性别分布:")
        for g, c in gender:
            print(f"  {g}: {c}")

if __name__ == '__main__':
    check_fund_basic()
    check_fund_nav()
    check_fund_portfolio()
    check_fund_manager()
    print('\n=== 检查完成 ===')