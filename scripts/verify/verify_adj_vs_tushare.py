"""
验证自行计算的复权净值与 Tushare 原始 adj_nav 的一致性。

原理：后复权净值只定义到比例常数，即 adj_nav_calc / adj_nav 应为常数（跨日期不变）。
如果比例常数稳定（标准差极小），说明计算正确。
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

from src.analytics.adjustment import _calc_adjusted_for_single

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))


def verify(ts_code: str, name: str = ""):
    print(f"\n{'='*60}")
    print(f"验证基金: {ts_code} {name}")
    print('='*60)

    with engine.connect() as conn:
        nav = pd.read_sql(
            text("SELECT ts_code, nav_date, unit_nav, accum_nav, adj_nav FROM fund_nav WHERE ts_code = :c ORDER BY nav_date"),
            conn, params={'c': ts_code}
        )
        div = pd.read_sql(
            text("SELECT ts_code, ex_date, div_cash FROM fund_div WHERE ts_code = :c AND div_cash > 0 ORDER BY ex_date"),
            conn, params={'c': ts_code}
        )

    calc = _calc_adjusted_for_single(nav[['ts_code', 'nav_date', 'unit_nav', 'accum_nav']], div)
    calc['nav_date'] = pd.to_datetime(calc['nav_date'])

    nav['nav_date'] = pd.to_datetime(nav['nav_date'])
    merged = calc.merge(nav[['nav_date', 'adj_nav']], on='nav_date', how='left')

    # 只保留两边都非空的数据
    valid = merged.dropna(subset=['adj_nav_calc', 'adj_nav'])
    if valid.empty:
        print("  无有效 adj_nav 对比数据（货币基金常见）")
        return

    # 计算比例 = adj_nav_calc / adj_nav
    valid['ratio'] = valid['adj_nav_calc'] / valid['adj_nav']

    print(f"  有效对比样本: {len(valid)} 条")
    print(f"  比例均值: {valid['ratio'].mean():.6f}")
    print(f"  比例标准差: {valid['ratio'].std():.8f}")
    print(f"  比例最小值: {valid['ratio'].min():.6f}")
    print(f"  比例最大值: {valid['ratio'].max():.6f}")

    # 标准差 < 0.0001（万分之一）视为完全一致
    if valid['ratio'].std() < 0.0001:
        print("  [PASS] 与 Tushare adj_nav 高度一致")
    else:
        print("  [WARN] 与 Tushare adj_nav 存在偏差，检查分红或数据异常")
        # 打印偏差最大的几条
        valid['ratio_diff'] = (valid['ratio'] - valid['ratio'].mean()).abs()
        worst = valid.nlargest(5, 'ratio_diff')[['nav_date', 'unit_nav', 'adj_nav_calc', 'adj_nav', 'ratio']]
        print("  偏差最大的记录:")
        print(worst.to_string(index=False))

    # 对比日收益率
    valid['ret_tushare'] = valid['adj_nav'].pct_change()
    valid['ret_diff'] = (valid['daily_return'] - valid['ret_tushare']).abs()
    max_diff = valid['ret_diff'].max()
    print(f"  日收益率最大偏差: {max_diff:.6f}")
    if max_diff < 0.0001:
        print("  [PASS] 日收益率一致")
    else:
        print("  [WARN] 日收益率存在偏差")
        worst_ret = valid.nlargest(3, 'ret_diff')[['nav_date', 'daily_return', 'ret_tushare', 'ret_diff']]
        print(worst_ret.to_string(index=False))


if __name__ == '__main__':
    # 1. 高分红基金
    verify('000001.OF', '华夏成长混合')

    # 2. 再选一只分红多的
    with engine.connect() as conn:
        codes = pd.read_sql(text("""
            SELECT d.ts_code, b.name, COUNT(*) as cnt
            FROM fund_div d
            JOIN fund_basic b ON d.ts_code = b.ts_code
            WHERE d.div_cash > 0
            GROUP BY d.ts_code, b.name
            HAVING COUNT(*) >= 5
            ORDER BY COUNT(*) DESC
            LIMIT 3
        """), conn)
    for _, row in codes.iterrows():
        verify(row['ts_code'], row['name'])

    print("\n=== 验证完成 ===")
