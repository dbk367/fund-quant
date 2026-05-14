#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
综合数据验证脚本 - 逐个检查表的数据完整性和正确性
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from sqlalchemy import create_engine, text
from database.database import DATABASE_URL
import pandas as pd
from datetime import datetime

engine = create_engine(DATABASE_URL)

def verify_fund_basic():
    """验证 fund_basic 表"""
    print("\n" + "=" * 80)
    print("【1】验证 fund_basic（基金基础信息表）")
    print("=" * 80)
    
    with engine.connect() as conn:
        # 记录总数
        result = conn.execute(text("SELECT COUNT(*) FROM fund_basic"))
        total = result.scalar()
        print(f"\n[INFO] 记录总数: {total}")
        
        # 活跃/非活跃基金数
        result = conn.execute(text("SELECT status, COUNT(*) FROM fund_basic GROUP BY status"))
        for row in result:
            print(f"   - {row[0]}: {row[1]} 只")
        
        # 基金类型分布
        result = conn.execute(text("SELECT fund_type, COUNT(*) FROM fund_basic GROUP BY fund_type ORDER BY count DESC"))
        print(f"\n[INFO] 基金类型分布（Top 10）:")
        for i, row in enumerate(result):
            if i >= 10:
                break
            print(f"   - {row[0]}: {row[1]} 只")
        
        # 检查缺失字段
        result = conn.execute(text("SELECT COUNT(*) FROM fund_basic WHERE ts_code IS NULL OR name IS NULL"))
        missing_required = result.scalar()
        print(f"\n[WARN] 必填字段缺失: {missing_required} 条")
        
        # 日期范围
        result = conn.execute(text("SELECT MIN(list_date), MAX(list_date) FROM fund_basic"))
        dates = result.fetchone()
        print(f"\n[INFO] 上市日期范围: {dates[0]} ~ {dates[1]}")
        
        # 检查退市基金
        result = conn.execute(text("SELECT COUNT(*) FROM fund_basic WHERE delist_date IS NOT NULL"))
        delisted = result.scalar()
        print(f"   已退市基金: {delisted} 只")

def verify_fund_nav():
    """验证 fund_nav 表"""
    print("\n" + "=" * 80)
    print("【2】验证 fund_nav（基金净值表）")
    print("=" * 80)
    
    with engine.connect() as conn:
        # 记录总数
        result = conn.execute(text("SELECT COUNT(*) FROM fund_nav"))
        total = result.scalar()
        print(f"\n[INFO] 记录总数: {total}")
        
        # 覆盖基金数
        result = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_nav"))
        fund_count = result.scalar()
        print(f"[INFO] 覆盖基金数: {fund_count} 只")
        
        # 日期范围
        result = conn.execute(text("SELECT MIN(nav_date), MAX(nav_date) FROM fund_nav"))
        dates = result.fetchone()
        print(f"\n[INFO] 净值日期范围: {dates[0]} ~ {dates[1]}")
        
        # 检查缺失字段
        result = conn.execute(text("SELECT COUNT(*) FROM fund_nav WHERE ts_code IS NULL OR nav_date IS NULL OR nav IS NULL"))
        missing_required = result.scalar()
        print(f"\n[WARN] 必填字段缺失: {missing_required} 条")
        
        # 检查异常净值
        result = conn.execute(text("SELECT COUNT(*) FROM fund_nav WHERE nav <= 0"))
        abnormal_nav = result.scalar()
        print(f"   异常净值(<=0): {abnormal_nav} 条")
        
        # 检查复权净值
        result = conn.execute(text("SELECT COUNT(*) FROM fund_nav WHERE adj_nav <= 0"))
        abnormal_adj = result.scalar()
        print(f"   异常复权净值(<=0): {abnormal_adj} 条")
        
        # 抽查某只基金的净值数量
        result = conn.execute(text("SELECT ts_code, COUNT(*) as nav_count FROM fund_nav GROUP BY ts_code ORDER BY nav_count DESC LIMIT 5"))
        print(f"\n[TOP] 净值记录最多的基金（Top 5）:")
        for row in result:
            print(f"   - {row[0]}: {row[1]} 条")

def verify_fund_portfolio():
    """验证 fund_portfolio 表"""
    print("\n" + "=" * 80)
    print("【3】验证 fund_portfolio（基金持仓表）")
    print("=" * 80)
    
    with engine.connect() as conn:
        # 记录总数
        result = conn.execute(text("SELECT COUNT(*) FROM fund_portfolio"))
        total = result.scalar()
        print(f"\n[INFO] 记录总数: {total}")
        
        # 覆盖基金数
        result = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_portfolio"))
        fund_count = result.scalar()
        print(f"[INFO] 覆盖基金数: {fund_count} 只")
        
        # 日期范围
        result = conn.execute(text("SELECT MIN(ann_date), MAX(ann_date) FROM fund_portfolio"))
        dates = result.fetchone()
        print(f"\n[INFO] 公告日期范围: {dates[0]} ~ {dates[1]}")
        
        # 检查缺失字段
        result = conn.execute(text("SELECT COUNT(*) FROM fund_portfolio WHERE ts_code IS NULL OR ann_date IS NULL OR symbol IS NULL"))
        missing_required = result.scalar()
        print(f"\n[WARN] 必填字段缺失: {missing_required} 条")
        
        # 检查持仓占比
        result = conn.execute(text("SELECT COUNT(*) FROM fund_portfolio WHERE weight > 100 OR weight < 0"))
        abnormal_weight = result.scalar()
        print(f"   异常持仓占比: {abnormal_weight} 条")
        
        # 股票数量统计
        result = conn.execute(text("SELECT COUNT(DISTINCT symbol) FROM fund_portfolio"))
        stock_count = result.scalar()
        print(f"\n[INFO] 持仓股票种类: {stock_count} 只")

def verify_fund_manager():
    """验证 fund_manager 表"""
    print("\n" + "=" * 80)
    print("【4】验证 fund_manager（基金经理表）")
    print("=" * 80)
    
    with engine.connect() as conn:
        # 记录总数
        result = conn.execute(text("SELECT COUNT(*) FROM fund_manager"))
        total = result.scalar()
        print(f"\n[INFO] 记录总数: {total}")
        
        # 覆盖基金数
        result = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_manager"))
        fund_count = result.scalar()
        print(f"[INFO] 覆盖基金数: {fund_count} 只")
        
        # 基金经理人数
        result = conn.execute(text("SELECT COUNT(DISTINCT name) FROM fund_manager"))
        manager_count = result.scalar()
        print(f"[INFO] 基金经理人数: {manager_count} 人")
        
        # 日期范围
        result = conn.execute(text("SELECT MIN(ann_date), MAX(ann_date) FROM fund_manager"))
        dates = result.fetchone()
        print(f"\n[INFO] 公告日期范围: {dates[0]} ~ {dates[1]}")
        
        # 检查缺失字段
        result = conn.execute(text("SELECT COUNT(*) FROM fund_manager WHERE ts_code IS NULL OR name IS NULL OR begin_date IS NULL"))
        missing_required = result.scalar()
        print(f"\n[WARN] 必填字段缺失: {missing_required} 条")

def verify_fund_div():
    """验证 fund_div 表"""
    print("\n" + "=" * 80)
    print("【5】验证 fund_div（基金分红表）")
    print("=" * 80)
    
    with engine.connect() as conn:
        # 记录总数
        result = conn.execute(text("SELECT COUNT(*) FROM fund_div"))
        total = result.scalar()
        print(f"\n[INFO] 记录总数: {total}")
        
        # 覆盖基金数
        result = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_div"))
        fund_count = result.scalar()
        print(f"[INFO] 覆盖基金数: {fund_count} 只")
        
        # 日期范围
        result = conn.execute(text("SELECT MIN(ann_date), MAX(ann_date) FROM fund_div"))
        dates = result.fetchone()
        print(f"\n[INFO] 公告日期范围: {dates[0]} ~ {dates[1]}")
        
        # 检查缺失字段
        result = conn.execute(text("SELECT COUNT(*) FROM fund_div WHERE ts_code IS NULL OR ann_date IS NULL"))
        missing_required = result.scalar()
        print(f"\n[WARN] 必填字段缺失: {missing_required} 条")
        
        # 分红金额统计
        result = conn.execute(text("SELECT SUM(div_cash) FROM fund_div"))
        total_div = result.scalar()
        print(f"\n[INFO] 总分红金额: {total_div:,.2f} 元")
        
        # 分红次数最多的基金
        result = conn.execute(text("SELECT ts_code, COUNT(*) as div_count FROM fund_div GROUP BY ts_code ORDER BY div_count DESC LIMIT 5"))
        print(f"\n[TOP] 分红次数最多的基金（Top 5）:")
        for row in result:
            print(f"   - {row[0]}: {row[1]} 次")

def verify_index_daily():
    """验证 index_daily 表"""
    print("\n" + "=" * 80)
    print("【6】验证 index_daily（指数行情表）")
    print("=" * 80)
    
    with engine.connect() as conn:
        # 记录总数
        result = conn.execute(text("SELECT COUNT(*) FROM index_daily"))
        total = result.scalar()
        print(f"\n[INFO] 记录总数: {total}")
        
        # 覆盖指数数
        result = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM index_daily"))
        index_count = result.scalar()
        print(f"[INFO] 覆盖指数数: {index_count} 只")
        
        # 指数列表
        result = conn.execute(text("SELECT ts_code, COUNT(*) as count FROM index_daily GROUP BY ts_code"))
        print(f"\n[INFO] 指数明细:")
        for row in result:
            print(f"   - {row[0]}: {row[1]} 条")
        
        # 日期范围
        result = conn.execute(text("SELECT MIN(trade_date), MAX(trade_date) FROM index_daily"))
        dates = result.fetchone()
        print(f"\n[INFO] 交易日期范围: {dates[0]} ~ {dates[1]}")
        
        # 检查缺失字段
        result = conn.execute(text("SELECT COUNT(*) FROM index_daily WHERE ts_code IS NULL OR trade_date IS NULL OR close IS NULL"))
        missing_required = result.scalar()
        print(f"\n[WARN] 必填字段缺失: {missing_required} 条")
        
        # 检查异常价格
        result = conn.execute(text("SELECT COUNT(*) FROM index_daily WHERE close <= 0"))
        abnormal_price = result.scalar()
        print(f"   异常收盘价(<=0): {abnormal_price} 条")

def main():
    """主函数"""
    print("=" * 80)
    print("综合数据验证报告")
    print("=" * 80)
    print(f"验证时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # 验证各个表
    verify_fund_basic()
    verify_fund_nav()
    verify_fund_portfolio()
    verify_fund_manager()
    verify_fund_div()
    verify_index_daily()
    
    print("\n" + "=" * 80)
    print("验证完成!")
    print("=" * 80)

if __name__ == "__main__":
    main()
