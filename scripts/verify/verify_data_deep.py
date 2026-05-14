#!/usr/bin/env python3
"""
基金量化数据库深度质量检测脚本
在 verify_data_comprehensive.py 基础上增加：
- 净值异常跳变检测
- 时间序列断裂分析
- 重复记录扫描
- 按类型/管理公司的覆盖度均衡性
- 净值逻辑一致性
"""
import warnings
warnings.filterwarnings('ignore', message="Pandas requires version.*")

from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os
from datetime import datetime, timedelta

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

SEPARATOR = "\n" + "=" * 60 + "\n"


def _exec_scalar(query, params=None):
    with engine.connect() as conn:
        result = conn.execute(text(query), params or {})
        return result.scalar()


def _exec_all(query, params=None):
    with engine.connect() as conn:
        result = conn.execute(text(query), params or {})
        return result.fetchall()


def flag(ok: bool, warn: bool = False) -> str:
    if ok:
        return "[OK]"
    if warn:
        return "[WARN]"
    return "[FAIL]"


# ======================================================================
# 深度检查 1: 重复记录检测
# ======================================================================
def check_duplicates():
    print(SEPARATOR + "【深度检查 1】重复记录扫描")

    dup_nav = _exec_scalar("""
        SELECT COUNT(*) FROM (
            SELECT ts_code, nav_date, COUNT(*) as cnt
            FROM fund_nav GROUP BY ts_code, nav_date HAVING COUNT(*) > 1
        ) t
    """)
    print(f"  fund_nav 重复 (ts_code, nav_date): {dup_nav} {flag(dup_nav == 0)}")

    dup_idx = _exec_scalar("""
        SELECT COUNT(*) FROM (
            SELECT ts_code, trade_date, COUNT(*) as cnt
            FROM index_daily GROUP BY ts_code, trade_date HAVING COUNT(*) > 1
        ) t
    """)
    print(f"  index_daily 重复 (ts_code, trade_date): {dup_idx} {flag(dup_idx == 0)}")

    dup_basic = _exec_scalar("""
        SELECT COUNT(*) FROM (
            SELECT ts_code, COUNT(*) as cnt FROM fund_basic GROUP BY ts_code HAVING COUNT(*) > 1
        ) t
    """)
    print(f"  fund_basic 重复 ts_code: {dup_basic} {flag(dup_basic == 0)}")


# ======================================================================
# 深度检查 2: 净值异常跳变
# ======================================================================
def check_nav_jumps():
    print(SEPARATOR + "【深度检查 2】净值异常跳变检测")

    # 使用 LAG 计算每只基金的单日涨跌幅
    extreme_jumps = _exec_all("""
        SELECT ts_code, nav_date, unit_nav, prev_nav,
               ROUND((((unit_nav - prev_nav) / NULLIF(prev_nav, 0)) * 100)::numeric, 2) as pct_change
        FROM (
            SELECT ts_code, nav_date, unit_nav,
                   LAG(unit_nav) OVER (PARTITION BY ts_code ORDER BY nav_date) as prev_nav
            FROM fund_nav
            WHERE unit_nav IS NOT NULL
        ) t
        WHERE prev_nav IS NOT NULL
          AND ABS((unit_nav - prev_nav) / NULLIF(prev_nav, 0)) > 0.15
        ORDER BY ABS((unit_nav - prev_nav) / NULLIF(prev_nav, 0)) DESC
        LIMIT 10
    """)
    count = _exec_scalar("""
        SELECT COUNT(*) FROM (
            SELECT ts_code FROM (
                SELECT ts_code, nav_date, unit_nav,
                       LAG(unit_nav) OVER (PARTITION BY ts_code ORDER BY nav_date) as prev_nav
                FROM fund_nav WHERE unit_nav IS NOT NULL
            ) t
            WHERE prev_nav IS NOT NULL
              AND ABS((unit_nav - prev_nav) / NULLIF(prev_nav, 0)) > 0.15
        ) t2
    """)
    print(f"  单日涨跌幅绝对值 >15% 的记录: {count:,} {flag(count < 100, count < 1000)}")
    if extreme_jumps:
        print("  跳变最大的前10条:")
        for row in extreme_jumps:
            print(f"    {row[0]} {row[1]}: {row[2]} (前日{row[3]}, 变动{row[4]}%)")

    # 零值检查
    zero_nav = _exec_scalar("SELECT COUNT(*) FROM fund_nav WHERE unit_nav = 0")
    print(f"  unit_nav = 0 的记录: {zero_nav:,} {flag(zero_nav == 0)}")


# ======================================================================
# 深度检查 3: 时间序列断裂分析
# ======================================================================
def check_time_series_gaps():
    print(SEPARATOR + "【深度检查 3】时间序列断裂分析")

    today = datetime.now().date()
    # 找出最后更新日期距离今天超过30天的基金（排除已清盘的）
    stale_funds = _exec_all(f"""
        SELECT b.ts_code, b.name, b.status, b.fund_type, MAX(n.nav_date) as last_date
        FROM fund_basic b
        JOIN fund_nav n ON b.ts_code = n.ts_code
        WHERE b.status IN ('L', 'I')
        GROUP BY b.ts_code, b.name, b.status, b.fund_type
        HAVING MAX(n.nav_date) < '{today - timedelta(days=30)}'
        ORDER BY MAX(n.nav_date) DESC
        LIMIT 15
    """)
    stale_count = _exec_scalar(f"""
        SELECT COUNT(*) FROM (
            SELECT b.ts_code
            FROM fund_basic b
            JOIN fund_nav n ON b.ts_code = n.ts_code
            WHERE b.status IN ('L', 'I')
            GROUP BY b.ts_code
            HAVING MAX(n.nav_date) < '{today - timedelta(days=30)}'
        ) t
    """)
    covered_active = _exec_scalar("""
        SELECT COUNT(DISTINCT b.ts_code)
        FROM fund_basic b
        JOIN fund_nav n ON b.ts_code = n.ts_code
        WHERE b.status IN ('L', 'I')
    """)
    print(f"  正常存续但超过30天未更新的基金: {stale_count:,} / {covered_active:,} ({stale_count/covered_active*100:.1f}%) {flag(stale_count < covered_active*0.05, stale_count < covered_active*0.10)}")
    if stale_funds:
        print("  最近更新日期最旧的前15只:")
        for row in stale_funds:
            gap = (today - row[4]).days
            print(f"    {row[0]} {row[1]} [{row[2]}/{row[3]}] 最后更新: {row[4]} (距今{gap}天)")

    # 数据稀疏基金（<50条记录）的详细分析
    sparse_detail = _exec_all("""
        SELECT b.status, b.fund_type, COUNT(*) as cnt
        FROM (
            SELECT ts_code, COUNT(*) as recs FROM fund_nav GROUP BY ts_code HAVING COUNT(*) < 50
        ) t
        JOIN fund_basic b ON t.ts_code = b.ts_code
        GROUP BY b.status, b.fund_type
        ORDER BY cnt DESC
        LIMIT 10
    """)
    print(f"  净值记录<50条的基金状态/类型分布 (TOP10):")
    for row in sparse_detail:
        print(f"    status={row[0]}, type={row[1]}: {row[2]}只")


# ======================================================================
# 深度检查 4: 按类型和管理公司的覆盖度均衡性
# ======================================================================
def check_coverage_balance():
    print(SEPARATOR + "【深度检查 4】覆盖度均衡性分析")

    by_type = _exec_all("""
        SELECT b.fund_type,
               COUNT(DISTINCT b.ts_code) as total,
               COUNT(DISTINCT n.ts_code) as with_nav
        FROM fund_basic b
        LEFT JOIN fund_nav n ON b.ts_code = n.ts_code
        WHERE b.fund_type IS NOT NULL
        GROUP BY b.fund_type
        ORDER BY total DESC
    """)
    print(f"  按基金类型覆盖度:")
    for t, total, with_nav in by_type:
        pct = with_nav / total * 100 if total else 0
        status = flag(pct > 90, pct > 70)
        print(f"    {t}: {with_nav:,}/{total:,} ({pct:.1f}%) {status}")

    by_mgmt = _exec_all("""
        SELECT b.management,
               COUNT(DISTINCT b.ts_code) as total,
               COUNT(DISTINCT n.ts_code) as with_nav
        FROM fund_basic b
        LEFT JOIN fund_nav n ON b.ts_code = n.ts_code
        WHERE b.management IS NOT NULL
        GROUP BY b.management
        ORDER BY total DESC
        LIMIT 15
    """)
    print(f"  按管理公司覆盖度 (TOP15):")
    for m, total, with_nav in by_mgmt:
        pct = with_nav / total * 100 if total else 0
        status = flag(pct > 90, pct > 70)
        print(f"    {m}: {with_nav:,}/{total:,} ({pct:.1f}%) {status}")


# ======================================================================
# 深度检查 5: 净值逻辑一致性
# ======================================================================
def check_nav_logic():
    print(SEPARATOR + "【深度检查 5】净值逻辑一致性")

    # 检查 accum_nav < unit_nav 的情况（理论上累计净值应 >= 单位净值）
    accum_lt_unit = _exec_scalar("""
        SELECT COUNT(*) FROM fund_nav
        WHERE accum_nav IS NOT NULL AND unit_nav IS NOT NULL AND accum_nav < unit_nav
    """)
    total_with_both = _exec_scalar("""
        SELECT COUNT(*) FROM fund_nav
        WHERE accum_nav IS NOT NULL AND unit_nav IS NOT NULL
    """)
    print(f"  accum_nav < unit_nav: {accum_lt_unit:,} / {total_with_both:,} {flag(accum_lt_unit == 0, accum_lt_unit < total_with_both*0.01)}")

    # 检查 adj_nav 和 unit_nav 的偏离度（复权净值理论上应 >= 单位净值）
    adj_lt_unit = _exec_scalar("""
        SELECT COUNT(*) FROM fund_nav
        WHERE adj_nav IS NOT NULL AND unit_nav IS NOT NULL AND adj_nav < unit_nav * 0.5
    """)
    print(f"  adj_nav < unit_nav*0.5 (异常低): {adj_lt_unit:,} {flag(adj_lt_unit == 0, adj_lt_unit < 100)}")

    # 检查单位净值为0或负数
    bad_unit = _exec_scalar("SELECT COUNT(*) FROM fund_nav WHERE unit_nav <= 0 OR unit_nav > 1000")
    print(f"  unit_nav <=0 或 >1000: {bad_unit:,} {flag(bad_unit == 0, bad_unit < 100)}")


# ======================================================================
# 深度检查 6: 最新数据新鲜度分布
# ======================================================================
def check_freshness_distribution():
    print(SEPARATOR + "【深度检查 6】数据新鲜度分布")

    today = datetime.now().date()
    dist = _exec_all(f"""
        SELECT
            CASE
                WHEN last_date >= '{today - timedelta(days=1)}' THEN '1天内'
                WHEN last_date >= '{today - timedelta(days=3)}' THEN '2-3天'
                WHEN last_date >= '{today - timedelta(days=7)}' THEN '4-7天'
                WHEN last_date >= '{today - timedelta(days=30)}' THEN '8-30天'
                ELSE '超过30天'
            END as bucket,
            COUNT(*) as cnt
        FROM (
            SELECT ts_code, MAX(nav_date) as last_date
            FROM fund_nav
            GROUP BY ts_code
        ) t
        GROUP BY 1
        ORDER BY MIN(last_date) DESC
    """)
    total = _exec_scalar("SELECT COUNT(DISTINCT ts_code) FROM fund_nav")
    print(f"  净值最后更新日期分布 (共{total:,}只有净值):")
    for bucket, cnt in dist:
        pct = cnt / total * 100 if total else 0
        print(f"    {bucket}: {cnt:,} ({pct:.1f}%)")


# ======================================================================
# 主函数
# ======================================================================
def main():
    print("=" * 60)
    print("基金量化数据库 深度质量检测报告")
    print(f"执行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    check_duplicates()
    check_nav_jumps()
    check_time_series_gaps()
    check_coverage_balance()
    check_nav_logic()
    check_freshness_distribution()

    print(SEPARATOR + "深度检测完成！")


if __name__ == '__main__':
    main()
