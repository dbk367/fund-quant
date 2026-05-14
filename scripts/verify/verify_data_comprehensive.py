#!/usr/bin/env python3
"""
基金量化数据库全面验证脚本
验证维度：记录数、空值率、日期范围、数据一致性、异常值、最新覆盖度
"""
import warnings
warnings.filterwarnings('ignore', message="Pandas requires version.*")

from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os
from datetime import datetime

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

SEPARATOR = "\n" + "=" * 60 + "\n"


def _exec_scalar(query, params=None):
    """执行查询并返回标量值（安全地在连接上下文中完成）"""
    with engine.connect() as conn:
        result = conn.execute(text(query), params or {})
        return result.scalar()


def _exec_one(query, params=None):
    """执行查询并返回单行（安全地在连接上下文中完成）"""
    with engine.connect() as conn:
        result = conn.execute(text(query), params or {})
        return result.fetchone()


def _exec_all(query, params=None):
    """执行查询并返回所有行（安全地在连接上下文中完成）"""
    with engine.connect() as conn:
        result = conn.execute(text(query), params or {})
        return result.fetchall()


def safe_pct(numerator, denominator):
    """安全计算百分比，避免 ZeroDivisionError"""
    if not denominator:
        return 0.0
    return numerator / denominator * 100


def flag(ok: bool, warn: bool = False) -> str:
    """返回状态标记，兼容无 Unicode 支持的环境"""
    if ok:
        return "[OK]"
    if warn:
        return "[WARN]"
    return "[FAIL]"


def check_fund_basic():
    """验证基金基础信息表"""
    print(SEPARATOR + "【fund_basic】基金基础信息验证")

    # 1. 记录数
    count = _exec_scalar("SELECT COUNT(*) FROM fund_basic")
    print(f"1. 记录总数: {count:,}")

    # 2. 主键唯一性
    dup = _exec_scalar("SELECT COUNT(*) FROM (SELECT ts_code, COUNT(*) as cnt FROM fund_basic GROUP BY ts_code HAVING COUNT(*) > 1) t")
    print(f"2. 重复ts_code数: {dup} {flag(dup == 0)}")

    # 3. 关键字段空值率
    nulls = _exec_one("""
        SELECT 
            COUNT(*) FILTER (WHERE name IS NULL) as name_null,
            COUNT(*) FILTER (WHERE management IS NULL) as mgmt_null,
            COUNT(*) FILTER (WHERE fund_type IS NULL) as type_null,
            COUNT(*) FILTER (WHERE found_date IS NULL) as fd_null,
            COUNT(*) FILTER (WHERE benchmark IS NULL) as bench_null,
            COUNT(*) FILTER (WHERE status IS NULL) as status_null
        FROM fund_basic
    """)
    total = count
    print(f"3. 关键字段空值率:")
    labels = ['name', 'management', 'fund_type', 'found_date', 'benchmark', 'status']
    for label, val in zip(labels, nulls):
        pct = safe_pct(val, total)
        status = flag(pct < 1, pct < 10)
        print(f"   - {label}: {val:,} ({pct:.2f}%) {status}")

    # 4. 状态分布
    print(f"4. 存续状态分布:")
    statuses = _exec_all("SELECT status, COUNT(*) FROM fund_basic GROUP BY status ORDER BY COUNT(*) DESC")
    for s, c in statuses:
        print(f"   - {s}: {c:,}")

    # 5. 基金类型分布（前10）
    print(f"5. 基金类型TOP10:")
    types = _exec_all("SELECT fund_type, COUNT(*) FROM fund_basic WHERE fund_type IS NOT NULL GROUP BY fund_type ORDER BY COUNT(*) DESC LIMIT 10")
    for t, c in types:
        print(f"   - {t}: {c:,}")

    # 6. 成立日期范围
    dr = _exec_one("SELECT MIN(found_date), MAX(found_date) FROM fund_basic WHERE found_date IS NOT NULL")
    print(f"6. 成立日期范围: {dr[0] or 'N/A'} ~ {dr[1] or 'N/A'}")

    # 7. 场内/场外分布
    markets = _exec_all("SELECT market, COUNT(*) FROM fund_basic GROUP BY market")
    print(f"7. 市场分布:")
    for m, c in markets:
        print(f"   - {m}: {c:,}")


def check_fund_nav():
    """验证基金净值表 — 重点表"""
    print(SEPARATOR + "【fund_nav】基金净值验证")

    count = _exec_scalar("SELECT COUNT(*) FROM fund_nav")
    print(f"1. 记录总数: {count:,}")

    # 2. 覆盖基金数
    covered = _exec_scalar("SELECT COUNT(DISTINCT ts_code) FROM fund_nav")
    total_funds = _exec_scalar("SELECT COUNT(*) FROM fund_basic")
    print(f"2. 覆盖基金数: {covered:,} / {total_funds:,} ({safe_pct(covered, total_funds):.1f}%)")

    # 3. 日期范围
    dr = _exec_one("SELECT MIN(nav_date), MAX(nav_date) FROM fund_nav")
    print(f"3. 净值日期范围: {dr[0] or 'N/A'} ~ {dr[1] or 'N/A'}")

    # 4. 每只基金平均记录数
    avg_rec = _exec_scalar("SELECT AVG(cnt) FROM (SELECT ts_code, COUNT(*) as cnt FROM fund_nav GROUP BY ts_code) t")
    print(f"4. 每只基金平均净值记录数: {avg_rec:.1f}")

    # 5. 最新日期覆盖度（最近10个交易日有多少基金有数据）
    print(f"5. 最近净值覆盖度:")
    recent_dates = _exec_all("""
        SELECT nav_date, COUNT(DISTINCT ts_code) as fund_count
        FROM fund_nav
        GROUP BY nav_date
        ORDER BY nav_date DESC
        LIMIT 10
    """)
    for dt, cnt in recent_dates:
        pct = safe_pct(cnt, total_funds)
        status = flag(pct > 80, pct > 50)
        print(f"   - {dt}: {cnt:,}只基金 ({pct:.1f}%) {status}")

    # 6. 净值异常值检查
    neg = _exec_scalar("SELECT COUNT(*) FROM fund_nav WHERE unit_nav < 0 OR accum_nav < 0")
    zero_nav = _exec_scalar("SELECT COUNT(*) FROM fund_nav WHERE unit_nav = 0 OR accum_nav = 0")
    print(f"6. 异常净值: 负数{neg}条, 零值{zero_nav}条 {flag(neg == 0)}")

    # 7. 关键字段空值率
    nulls = _exec_one("""
        SELECT 
            COUNT(*) FILTER (WHERE unit_nav IS NULL) as un_null,
            COUNT(*) FILTER (WHERE accum_nav IS NULL) as an_null,
            COUNT(*) FILTER (WHERE adj_nav IS NULL) as adj_null
        FROM fund_nav
    """)
    print(f"7. 关键字段空值:")
    print(f"   - unit_nav: {nulls[0]:,} ({safe_pct(nulls[0], count):.2f}%)")
    print(f"   - accum_nav: {nulls[1]:,} ({safe_pct(nulls[1], count):.2f}%)")
    print(f"   - adj_nav: {nulls[2]:,} ({safe_pct(nulls[2], count):.2f}%) [WARN] 场外基金可能无复权净值")

    # 8. 数据稀疏基金（记录数极少的基金）
    sparse = _exec_scalar("""
        SELECT COUNT(*) FROM (
            SELECT ts_code, COUNT(*) as cnt FROM fund_nav GROUP BY ts_code HAVING COUNT(*) < 50
        ) t
    """)
    print(f"8. 净值记录<50条的基金数: {sparse:,} [WARN] 可能存在数据缺失")

    # 9. 时间序列断裂检查：找出最后更新日期早于7天前的基金比例
    latest_per_fund = _exec_all("""
        SELECT MAX(nav_date) as last_date FROM fund_nav GROUP BY ts_code
    """)
    today = datetime.now().date()
    stale = sum(1 for row in latest_per_fund if row[0] and (today - row[0]).days > 7)
    print(f"9. 最后更新>7天前的基金: {stale:,} / {covered:,} ({safe_pct(stale, covered):.1f}%)")


def check_fund_portfolio():
    """验证基金持仓表"""
    print(SEPARATOR + "【fund_portfolio】基金持仓验证")

    count = _exec_scalar("SELECT COUNT(*) FROM fund_portfolio")
    print(f"1. 记录总数: {count:,}")

    # 2. 覆盖基金数
    covered = _exec_scalar("SELECT COUNT(DISTINCT ts_code) FROM fund_portfolio")
    total = _exec_scalar("SELECT COUNT(*) FROM fund_basic")
    print(f"2. 覆盖基金数: {covered:,} / {total:,} ({safe_pct(covered, total):.1f}%)")

    # 3. 报告期分布
    print(f"3. 最近10个报告期覆盖基金数:")
    periods = _exec_all("""
        SELECT end_date, COUNT(DISTINCT ts_code) as fund_count
        FROM fund_portfolio
        GROUP BY end_date
        ORDER BY end_date DESC
        LIMIT 10
    """)
    for dt, cnt in periods:
        print(f"   - {dt}: {cnt:,}")

    # 4. 每只基金每期平均持仓股票数
    avg_hold = _exec_scalar("""
        SELECT AVG(cnt) FROM (
            SELECT ts_code, end_date, COUNT(*) as cnt 
            FROM fund_portfolio 
            GROUP BY ts_code, end_date
        ) t
    """)
    print(f"4. 每只基金每期平均持仓数: {avg_hold:.1f}")

    # 5. 持仓占比异常值
    high_ratio = _exec_scalar("SELECT COUNT(*) FROM fund_portfolio WHERE stk_mkv_ratio > 100 OR stk_float_ratio > 100")
    print(f"5. 占比>100%的异常记录: {high_ratio:,} {flag(high_ratio == 0)}")


def check_fund_manager():
    """验证基金经理表"""
    print(SEPARATOR + "【fund_manager】基金经理验证")

    count = _exec_scalar("SELECT COUNT(*) FROM fund_manager")
    print(f"1. 记录总数: {count:,}")

    # 2. 不同经理人数
    mgr_count = _exec_scalar("SELECT COUNT(DISTINCT name) FROM fund_manager")
    print(f"2. 不同经理人数: {mgr_count:,}")

    # 3. 平均每人管理基金数
    avg_funds = _exec_scalar("""
        SELECT AVG(cnt) FROM (
            SELECT name, COUNT(DISTINCT ts_code) as cnt FROM fund_manager GROUP BY name
        ) t
    """)
    print(f"3. 平均每人管理基金数: {avg_funds:.1f}")

    # 4. 现任/离任统计
    current = _exec_scalar("SELECT COUNT(*) FROM fund_manager WHERE end_date IS NULL")
    past = _exec_scalar("SELECT COUNT(*) FROM fund_manager WHERE end_date IS NOT NULL")
    print(f"4. 任职状态: 现任{current:,}, 已离任{past:,}")

    # 5. 学历分布
    print(f"5. 学历分布:")
    edu = _exec_all("SELECT edu, COUNT(DISTINCT name) FROM fund_manager WHERE edu IS NOT NULL GROUP BY edu")
    for e, c in edu:
        print(f"   - {e}: {c}")


def check_index_daily():
    """验证指数行情表"""
    print(SEPARATOR + "【index_daily】指数行情验证")

    count = _exec_scalar("SELECT COUNT(*) FROM index_daily")
    print(f"1. 记录总数: {count:,}")

    # 2. 各指数记录数
    print(f"2. 各指数记录数:")
    idx_counts = _exec_all("SELECT ts_code, COUNT(*), MIN(trade_date), MAX(trade_date) FROM index_daily GROUP BY ts_code")
    for code, cnt, mind, maxd in idx_counts:
        print(f"   - {code}: {cnt:,}条 ({mind} ~ {maxd})")

    # 3. 异常值检查
    neg = _exec_scalar("SELECT COUNT(*) FROM index_daily WHERE close < 0 OR open < 0")
    print(f"3. 负价格异常: {neg}条 {flag(neg == 0)}")

    # 4. 涨跌幅一致性
    inconsistent = _exec_scalar("""
        SELECT COUNT(*) FROM index_daily 
        WHERE pct_chg IS NOT NULL AND close IS NOT NULL AND pre_close IS NOT NULL
        AND ABS(pct_chg - ((close - pre_close) / NULLIF(pre_close, 0) * 100)) > 1
    """)
    print(f"4. 涨跌幅与收盘价不一致: {inconsistent}条 {flag(inconsistent == 0)}")


def check_cross_table_consistency():
    """跨表一致性检查 — 使用 NOT EXISTS 替代 NOT IN 避免 NULL 陷阱"""
    print(SEPARATOR + "【跨表一致性检查】")

    # 1. fund_nav中有但fund_basic中没有的基金
    orphan_nav = _exec_scalar("""
        SELECT COUNT(DISTINCT n.ts_code) FROM fund_nav n
        WHERE NOT EXISTS (SELECT 1 FROM fund_basic b WHERE b.ts_code = n.ts_code)
    """)
    print(f"1. fund_nav中有但fund_basic中无的基金: {orphan_nav} {flag(orphan_nav == 0)}")

    # 2. fund_portfolio中有但fund_basic中没有的基金
    orphan_port = _exec_scalar("""
        SELECT COUNT(DISTINCT p.ts_code) FROM fund_portfolio p
        WHERE NOT EXISTS (SELECT 1 FROM fund_basic b WHERE b.ts_code = p.ts_code)
    """)
    print(f"2. fund_portfolio中有但fund_basic中无的基金: {orphan_port} {flag(orphan_port == 0)}")

    # 3. fund_manager中有但fund_basic中没有的基金
    orphan_mgr = _exec_scalar("""
        SELECT COUNT(DISTINCT m.ts_code) FROM fund_manager m
        WHERE NOT EXISTS (SELECT 1 FROM fund_basic b WHERE b.ts_code = m.ts_code)
    """)
    print(f"3. fund_manager中有但fund_basic中无的基金: {orphan_mgr} {flag(orphan_mgr == 0)}")

    # 4. fund_basic中有但fund_nav中无的基金（可能为新发基金或数据缺失）
    no_nav = _exec_scalar("""
        SELECT COUNT(*) FROM fund_basic b
        WHERE NOT EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = b.ts_code)
    """)
    total = _exec_scalar("SELECT COUNT(*) FROM fund_basic")
    print(f"4. fund_basic中有但fund_nav中无的基金: {no_nav:,} / {total:,} ({safe_pct(no_nav, total):.1f}%)")
    if no_nav > 0:
        print(f"   [WARN] 这可能包含大量已清盘或2020年后新发行但数据未覆盖的基金，建议进一步排查")


def main():
    print("=" * 60)
    print("基金量化数据库全面验证报告")
    print(f"执行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    check_fund_basic()
    check_fund_nav()
    check_fund_portfolio()
    check_fund_manager()
    check_index_daily()
    check_cross_table_consistency()

    print(SEPARATOR + "验证完成！")


if __name__ == '__main__':
    main()
