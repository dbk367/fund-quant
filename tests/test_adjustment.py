"""
复权净值算法验证脚本

选取几只典型基金验证 _calc_adjusted_for_single 的正确性：
1. 高分红基金（如 000001.OF 华夏成长）
2. 无分红基金
3. 货币基金（特殊处理）
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

from src.analytics.adjustment import _calc_adjusted_for_single

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))


def test_fund(ts_code: str, name: str = ""):
    print(f"\n{'='*60}")
    print(f"测试基金: {ts_code} {name}")
    print('='*60)

    with engine.connect() as conn:
        nav = pd.read_sql(
            text("SELECT ts_code, nav_date, unit_nav, accum_nav FROM fund_nav WHERE ts_code = :c ORDER BY nav_date"),
            conn, params={'c': ts_code}
        )
        div = pd.read_sql(
            text("SELECT ts_code, ex_date, div_cash FROM fund_div WHERE ts_code = :c AND div_cash > 0 ORDER BY ex_date"),
            conn, params={'c': ts_code}
        )

    print(f"  净值记录: {len(nav)} 条")
    print(f"  分红记录: {len(div)} 条")

    if div.empty:
        print("  → 无分红，adj_factor 应恒为 1.0")

    result = _calc_adjusted_for_single(nav, div)

    # 打印分红日前后关键数据
    if not div.empty:
        print("\n  分红日前后复权净值对比:")
        for _, d in div.iterrows():
            ex = str(d['ex_date'])
            nearby = result[(result['nav_date'] >= ex) & (result['nav_date'] <= ex)].copy()
            if nearby.empty:
                # 找最近几天
                nearby = result.iloc[max(0, result['nav_date'].searchsorted(ex)-2):result['nav_date'].searchsorted(ex)+2]
            for _, r in nearby.iterrows():
                marker = " <-- 除息日" if str(r['nav_date']) == ex else ""
                print(f"    {r['nav_date']} unit={r['unit_nav']:.4f} factor={r['adj_factor']:.6f} "
                      f"adj={r['adj_nav_calc']:.4f} ret={r['daily_return']:.4%}{marker}")

    # 验证复权净值连续性：分红日 adj_nav_calc 不应出现向下跳空
    if not div.empty:
        print("\n  连续性验证:")
        for _, d in div.iterrows():
            ex = pd.Timestamp(d['ex_date'])
            prev_rows = result[result['nav_date'] < ex]
            if prev_rows.empty:
                continue
            prev_adj = prev_rows['adj_nav_calc'].iloc[-1]

            ex_rows = result[result['nav_date'] == ex]
            if ex_rows.empty:
                continue
            ex_adj = ex_rows['adj_nav_calc'].iloc[0]

            gap = abs(ex_adj - prev_adj) / prev_adj if prev_adj != 0 else 0
            status = "PASS" if gap < 0.001 else "FAIL"
            ex_str = d['ex_date'].date() if hasattr(d['ex_date'], 'date') else d['ex_date']
            print(f"    除息日 {ex_str}: 前日复权={prev_adj:.4f}, 当日复权={ex_adj:.4f}, "
                  f"跳变={gap:.4%} [{status}]")

    # 打印最新几条记录
    print("\n  最近 5 条记录:")
    print(result[['nav_date', 'unit_nav', 'adj_factor', 'adj_nav_calc', 'daily_return']].tail().to_string(index=False))

    return result


if __name__ == '__main__':
    # 1. 高分红基金
    test_fund('000001.OF', '华夏成长混合')

    # 2. 无分红基金（找一只确认无分红的）
    with engine.connect() as conn:
        no_div = pd.read_sql(text("""
            SELECT b.ts_code, b.name
            FROM fund_basic b
            WHERE NOT EXISTS (SELECT 1 FROM fund_div d WHERE d.ts_code = b.ts_code)
              AND EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = b.ts_code)
            LIMIT 1
        """), conn)
    if not no_div.empty:
        test_fund(no_div.iloc[0]['ts_code'], no_div.iloc[0]['name'] + " (无分红)")

    # 3. 货币基金
    with engine.connect() as conn:
        mm = pd.read_sql(text("""
            SELECT ts_code, name FROM fund_basic
            WHERE fund_type = '货币市场型'
              AND EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = fund_basic.ts_code)
            LIMIT 1
        """), conn)
    if not mm.empty:
        test_fund(mm.iloc[0]['ts_code'], mm.iloc[0]['name'] + " (货币基金)")

    print("\n=== 验证完成 ===")
