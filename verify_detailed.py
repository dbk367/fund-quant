#!/usr/bin/env python
# -*- coding: utf-8 -*-

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from sqlalchemy import create_engine, text
from database.database import DATABASE_URL

engine = create_engine(DATABASE_URL)

def verify_fund_basic(conn):
    """验证 fund_basic 表"""
    print("\n" + "=" * 70)
    print("【1】fund_basic（基金基础信息表）")
    print("=" * 70)
    
    total = conn.execute(text("SELECT COUNT(*) FROM fund_basic")).scalar()
    print(f"记录总数: {total:,}")
    
    active = conn.execute(text("SELECT COUNT(*) FROM fund_basic WHERE status = 'L'")).scalar()
    inactive = conn.execute(text("SELECT COUNT(*) FROM fund_basic WHERE status = 'I'")).scalar()
    delisted = conn.execute(text("SELECT COUNT(*) FROM fund_basic WHERE status = 'D'")).scalar()
    print(f"状态分布: 活跃 {active:,} | 暂停 {inactive:,} | 退市 {delisted:,}")
    
    # 检查必填字段缺失
    missing = conn.execute(text("SELECT COUNT(*) FROM fund_basic WHERE ts_code IS NULL OR name IS NULL")).scalar()
    print(f"必填字段缺失: {missing:,}")
    
    # 检查重复记录
    dup = conn.execute(text("SELECT COUNT(*) FROM (SELECT ts_code, COUNT(*) FROM fund_basic GROUP BY ts_code HAVING COUNT(*) > 1) t")).scalar()
    print(f"重复记录: {dup:,}")
    
    # 日期范围
    dates = conn.execute(text("SELECT MIN(list_date), MAX(list_date) FROM fund_basic")).fetchone()
    print(f"上市日期范围: {dates[0]} ~ {dates[1]}")

def verify_fund_nav(conn):
    """验证 fund_nav 表"""
    print("\n" + "=" * 70)
    print("【2】fund_nav（基金净值表）")
    print("=" * 70)
    
    total = conn.execute(text("SELECT COUNT(*) FROM fund_nav")).scalar()
    print(f"记录总数: {total:,}")
    
    funds = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_nav")).scalar()
    print(f"覆盖基金数: {funds:,}")
    
    # 日期范围
    dates = conn.execute(text("SELECT MIN(nav_date), MAX(nav_date) FROM fund_nav")).fetchone()
    print(f"净值日期范围: {dates[0]} ~ {dates[1]}")
    
    # 检查异常数据
    abnormal_nav = conn.execute(text("SELECT COUNT(*) FROM fund_nav WHERE unit_nav <= 0")).scalar()
    abnormal_adj = conn.execute(text("SELECT COUNT(*) FROM fund_nav WHERE adj_nav <= 0")).scalar()
    print(f"异常数据: 净值<=0: {abnormal_nav:,} | 复权净值<=0: {abnormal_adj:,}")
    
    # 检查缺失字段
    missing = conn.execute(text("SELECT COUNT(*) FROM fund_nav WHERE ts_code IS NULL OR nav_date IS NULL OR unit_nav IS NULL")).scalar()
    print(f"必填字段缺失: {missing:,}")
    
    # 检查重复主键
    dup = conn.execute(text("SELECT COUNT(*) FROM (SELECT ts_code, nav_date, COUNT(*) FROM fund_nav GROUP BY ts_code, nav_date HAVING COUNT(*) > 1) t")).scalar()
    print(f"重复主键(ts_code+nav_date): {dup:,}")

def verify_fund_portfolio(conn):
    """验证 fund_portfolio 表"""
    print("\n" + "=" * 70)
    print("【3】fund_portfolio（基金持仓表）")
    print("=" * 70)
    
    total = conn.execute(text("SELECT COUNT(*) FROM fund_portfolio")).scalar()
    print(f"记录总数: {total:,}")
    
    funds = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_portfolio")).scalar()
    print(f"覆盖基金数: {funds:,}")
    
    stocks = conn.execute(text("SELECT COUNT(DISTINCT symbol) FROM fund_portfolio")).scalar()
    print(f"持仓股票种类: {stocks:,}")
    
    # 日期范围
    dates = conn.execute(text("SELECT MIN(ann_date), MAX(ann_date) FROM fund_portfolio")).fetchone()
    print(f"公告日期范围: {dates[0]} ~ {dates[1]}")
    
    # 检查异常数据
    abnormal_ratio = conn.execute(text("SELECT COUNT(*) FROM fund_portfolio WHERE stk_mkv_ratio > 100 OR stk_mkv_ratio < 0")).scalar()
    print(f"异常持仓占比(>100%或<0): {abnormal_ratio:,}")
    
    # 检查缺失字段
    missing = conn.execute(text("SELECT COUNT(*) FROM fund_portfolio WHERE ts_code IS NULL OR ann_date IS NULL OR symbol IS NULL")).scalar()
    print(f"必填字段缺失: {missing:,}")

def verify_fund_manager(conn):
    """验证 fund_manager 表"""
    print("\n" + "=" * 70)
    print("【4】fund_manager（基金经理表）")
    print("=" * 70)
    
    total = conn.execute(text("SELECT COUNT(*) FROM fund_manager")).scalar()
    print(f"记录总数: {total:,}")
    
    funds = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_manager")).scalar()
    print(f"覆盖基金数: {funds:,}")
    
    managers = conn.execute(text("SELECT COUNT(DISTINCT name) FROM fund_manager")).scalar()
    print(f"基金经理人数: {managers:,}")
    
    # 日期范围
    dates = conn.execute(text("SELECT MIN(ann_date), MAX(ann_date) FROM fund_manager")).fetchone()
    print(f"公告日期范围: {dates[0]} ~ {dates[1]}")
    
    # 检查缺失字段
    missing = conn.execute(text("SELECT COUNT(*) FROM fund_manager WHERE ts_code IS NULL OR name IS NULL")).scalar()
    print(f"必填字段缺失: {missing:,}")

def verify_fund_div(conn):
    """验证 fund_div 表"""
    print("\n" + "=" * 70)
    print("【5】fund_div（基金分红表）")
    print("=" * 70)
    
    total = conn.execute(text("SELECT COUNT(*) FROM fund_div")).scalar()
    print(f"记录总数: {total:,}")
    
    funds = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_div")).scalar()
    print(f"覆盖基金数: {funds:,}")
    
    # 日期范围
    dates = conn.execute(text("SELECT MIN(ann_date), MAX(ann_date) FROM fund_div")).fetchone()
    print(f"公告日期范围: {dates[0]} ~ {dates[1]}")
    
    # 检查缺失字段
    missing = conn.execute(text("SELECT COUNT(*) FROM fund_div WHERE ts_code IS NULL OR ann_date IS NULL")).scalar()
    print(f"必填字段缺失: {missing:,}")
    
    # 检查重复主键
    dup = conn.execute(text("SELECT COUNT(*) FROM (SELECT ts_code, ann_date, ex_date, COUNT(*) FROM fund_div GROUP BY ts_code, ann_date, ex_date HAVING COUNT(*) > 1) t")).scalar()
    print(f"重复主键(ts_code+ann_date+ex_date): {dup:,}")
    
    # 分红统计
    total_div = conn.execute(text("SELECT SUM(div_cash) FROM fund_div")).scalar()
    print(f"总分红金额: {total_div:,.2f} 元")

def verify_index_daily(conn):
    """验证 index_daily 表"""
    print("\n" + "=" * 70)
    print("【6】index_daily（指数行情表）")
    print("=" * 70)
    
    total = conn.execute(text("SELECT COUNT(*) FROM index_daily")).scalar()
    print(f"记录总数: {total:,}")
    
    indexes = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM index_daily")).scalar()
    print(f"覆盖指数数: {indexes:,}")
    
    # 指数明细
    result = conn.execute(text("SELECT ts_code, COUNT(*) FROM index_daily GROUP BY ts_code"))
    print("指数明细:")
    for row in result:
        print(f"  - {row[0]}: {row[1]:,} 条")
    
    # 日期范围
    dates = conn.execute(text("SELECT MIN(trade_date), MAX(trade_date) FROM index_daily")).fetchone()
    print(f"交易日期范围: {dates[0]} ~ {dates[1]}")
    
    # 检查异常数据
    abnormal = conn.execute(text("SELECT COUNT(*) FROM index_daily WHERE close <= 0")).scalar()
    print(f"异常收盘价(<=0): {abnormal:,}")
    
    # 检查缺失字段
    missing = conn.execute(text("SELECT COUNT(*) FROM index_daily WHERE ts_code IS NULL OR trade_date IS NULL OR close IS NULL")).scalar()
    print(f"必填字段缺失: {missing:,}")

def main():
    print("=" * 70)
    print("综合数据验证报告")
    print("=" * 70)
    
    with engine.connect() as conn:
        verify_fund_basic(conn)
        verify_fund_nav(conn)
        verify_fund_portfolio(conn)
        verify_fund_manager(conn)
        verify_fund_div(conn)
        verify_index_daily(conn)
    
    print("\n" + "=" * 70)
    print("验证完成!")
    print("=" * 70)

if __name__ == "__main__":
    main()
