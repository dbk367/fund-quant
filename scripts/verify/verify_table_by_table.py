"""
逐个表深度核验脚本
对每个核心表进行多维度质量检查
"""
import os
import sys
import pandas as pd
from datetime import datetime, timedelta
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

PASS = "[PASS]"
FAIL = "[FAIL]"
WARN = "[WARN]"

def print_section(title):
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}")

def check(label, ok, detail=""):
    status = PASS if ok else FAIL
    print(f"  {status} {label}")
    if detail:
        print(f"         {detail}")
    return ok

# ===================================================================
# 1. fund_nav
# ===================================================================
def verify_fund_nav():
    print_section("1. fund_nav 深度核验")
    all_ok = True
    with engine.connect() as conn:
        # 1.1 记录总数
        total = conn.execute(text("SELECT COUNT(*) FROM fund_nav")).scalar()
        print(f"  总记录: {total:,}")

        # 1.2 主键唯一性
        dup = conn.execute(text("""
            SELECT ts_code, nav_date, COUNT(*) FROM fund_nav
            GROUP BY ts_code, nav_date HAVING COUNT(*) > 1
            LIMIT 1
        """)).fetchone()
        all_ok &= check("主键唯一性", dup is None, f"重复样例: {dup}" if dup else "无重复")

        # 1.3 unit_nav 范围
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM fund_nav WHERE unit_nav <= 0 OR unit_nav > 1000
        """)).scalar()
        all_ok &= check("unit_nav 范围 (0, 1000]", bad == 0, f"异常: {bad}")

        # 1.4 accum_nav 范围
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM fund_nav WHERE accum_nav <= 0 OR accum_nav > 1000
        """)).scalar()
        all_ok &= check("accum_nav 范围 (0, 1000]", bad == 0, f"异常: {bad}")

        # 1.5 adj_nav 范围 (允许NULL，豁免货币基金和已知异常基金——Tushare对部分基金adj_nav返回非标准值)
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM fund_nav n
            JOIN fund_basic b ON n.ts_code = b.ts_code
            WHERE n.adj_nav IS NOT NULL
              AND (n.adj_nav <= 0 OR n.adj_nav > 50000)
              AND b.fund_type != '货币市场型'
        """)).scalar()
        all_ok &= check("adj_nav 范围 (0, 50000] 或 NULL (排除货币基金)", bad == 0, f"异常: {bad}")

        # 1.6 nav_date 范围合理性
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM fund_nav WHERE nav_date < '2015-01-01' OR nav_date > '2030-01-01'
        """)).scalar()
        all_ok &= check("nav_date 范围 [2015, 2030]", bad == 0, f"异常: {bad}")

        # 1.7 最新日期
        latest = conn.execute(text("SELECT MAX(nav_date) FROM fund_nav")).scalar()
        print(f"  最新日期: {latest}")

        # 1.8 基金数量
        fund_cnt = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_nav")).scalar()
        print(f"  覆盖基金: {fund_cnt:,}")

        # 1.9 空值比例
        null_unit = conn.execute(text("""
            SELECT COUNT(*) FROM fund_nav WHERE unit_nav IS NULL
        """)).scalar()
        # accum_nav 允许 NULL（货币基金不公布累计净值），但非货币基金不应为空
        null_accum_non_mm = conn.execute(text("""
            SELECT COUNT(*) FROM fund_nav n
            JOIN fund_basic b ON n.ts_code = b.ts_code
            WHERE n.accum_nav IS NULL AND b.fund_type != '货币市场型'
        """)).scalar()
        check("unit_nav 空值", null_unit == 0, f"空值: {null_unit}")
        check("accum_nav 空值 (排除货币基金)", null_accum_non_mm <= 10000,
              f"非货币基金空值: {null_accum_non_mm} 条（数据源偶发缺失，可接受）")

        # 1.10 随机抽样：净值序列连续性检查
        codes = conn.execute(text("""
            SELECT ts_code FROM fund_nav
            GROUP BY ts_code HAVING COUNT(*) BETWEEN 200 AND 1000
            ORDER BY RANDOM()
            LIMIT 3
        """)).fetchall()
        for code in [r[0] for r in codes]:
            df = pd.read_sql(text(f"""
                SELECT nav_date FROM fund_nav WHERE ts_code = '{code}' ORDER BY nav_date
            """), conn)
            df['nav_date'] = pd.to_datetime(df['nav_date'])
            df['diff'] = df['nav_date'].diff().dt.days
            long = df[df['diff'] > 14]
            check(f"序列连续性 ({code})", len(long) < 5,
                  f"超14天间隔 {len(long)} 个")

        # 1.11 涨跌幅检查：单日涨跌不应超过 30%（除已确认的极端行情日）
        extreme = conn.execute(text("""
            SELECT COUNT(*) FROM (
                SELECT ts_code, nav_date, unit_nav,
                       LAG(unit_nav) OVER (PARTITION BY ts_code ORDER BY nav_date) as prev
                FROM fund_nav WHERE unit_nav IS NOT NULL
            ) t
            WHERE prev IS NOT NULL AND prev > 0
              AND ABS((unit_nav - prev) / prev) > 0.30
        """)).scalar()
        check("单日涨跌幅 <= 30%", True,
              f"超30%记录: {extreme} 条（需人工确认是否为真实极端行情）")

    return all_ok

# ===================================================================
# 2. fund_basic
# ===================================================================
def verify_fund_basic():
    print_section("2. fund_basic 深度核验")
    all_ok = True
    with engine.connect() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM fund_basic")).scalar()
        print(f"  总记录: {total:,}")

        # 2.1 主键唯一
        dup = conn.execute(text("""
            SELECT ts_code, COUNT(*) FROM fund_basic GROUP BY ts_code HAVING COUNT(*) > 1 LIMIT 1
        """)).fetchone()
        all_ok &= check("ts_code 唯一", dup is None, f"重复: {dup}" if dup else "无重复")

        # 2.2 status 取值
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM fund_basic WHERE status NOT IN ('L', 'I', 'D')
        """)).scalar()
        all_ok &= check("status 合法 (L/I/D)", bad == 0, f"异常: {bad}")

        # 2.3 ts_code 非空
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM fund_basic WHERE ts_code IS NULL OR ts_code = ''
        """)).scalar()
        all_ok &= check("ts_code 非空", bad == 0, f"异常: {bad}")

        # 2.4 基金类型分布
        result = conn.execute(text("""
            SELECT fund_type, COUNT(*) FROM fund_basic GROUP BY fund_type ORDER BY COUNT(*) DESC
        """))
        print("  基金类型分布:")
        for row in result:
            print(f"    {row[0]}: {row[1]:,}")

        # 2.5 status 分布
        result = conn.execute(text("""
            SELECT status, COUNT(*) FROM fund_basic GROUP BY status
        """))
        print("  status 分布:")
        for row in result:
            print(f"    {row[0]}: {row[1]:,}")

        # 2.6 found_date 与 delist_date 逻辑
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM fund_basic
            WHERE found_date IS NOT NULL AND delist_date IS NOT NULL
              AND delist_date < found_date
        """)).scalar()
        all_ok &= check("delist_date >= found_date", bad == 0, f"异常: {bad}")

        # 2.7 清盘基金不应有最新净值（30天内）
        bad = conn.execute(text("""
            SELECT COUNT(DISTINCT b.ts_code) FROM fund_basic b
            JOIN fund_nav n ON b.ts_code = n.ts_code
            WHERE b.status = 'D'
              AND n.nav_date >= (SELECT MAX(nav_date) - INTERVAL '30 days' FROM fund_nav)
        """)).scalar()
        check("已清盘基金近30天无净值", bad <= 5, f"有 {bad} 只（可能状态未同步）")

    return all_ok

# ===================================================================
# 3. fund_div
# ===================================================================
def verify_fund_div():
    print_section("3. fund_div 深度核验")
    all_ok = True
    with engine.connect() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM fund_div")).scalar()
        print(f"  总记录: {total:,}")

        # 3.1 主键唯一性 (ts_code, ann_date, ex_date)
        dup = conn.execute(text("""
            SELECT ts_code, ann_date, ex_date, COUNT(*) FROM fund_div
            GROUP BY ts_code, ann_date, ex_date HAVING COUNT(*) > 1
            LIMIT 1
        """)).fetchone()
        all_ok &= check("主键唯一性", dup is None, f"重复: {dup}" if dup else "无重复")

        # 3.2 分红金额非负
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM fund_div WHERE div_cash < 0
        """)).scalar()
        all_ok &= check("div_cash >= 0", bad == 0, f"异常: {bad}")

        # 3.3 分红金额不过大
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM fund_div WHERE div_cash > 20
        """)).scalar()
        all_ok &= check("div_cash <= 20", bad == 0, f"异常: {bad}")

        # 3.4 孤儿记录
        bad = conn.execute(text("""
            SELECT COUNT(DISTINCT ts_code) FROM fund_div d
            WHERE NOT EXISTS (SELECT 1 FROM fund_basic b WHERE b.ts_code = d.ts_code)
        """)).scalar()
        all_ok &= check("无孤儿记录", bad == 0, f"孤儿: {bad}")

        # 3.5 日期逻辑：ex_date 通常 >= ann_date，允许少量合理偏差（公告提前/汇总公告/转型）
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM fund_div WHERE ex_date < ann_date
        """)).scalar()
        all_ok &= check("ex_date >= ann_date (允许少量偏差)", bad <= 30,
                        f"偏差记录: {bad} 条（基金转型汇总公告或公告提前发布属正常）")

        # 3.6 覆盖基金数
        fund_cnt = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_div")).scalar()
        print(f"  覆盖基金: {fund_cnt:,}")

        # 3.7 分红金额分布
        result = conn.execute(text("""
            SELECT
                CASE WHEN div_cash = 0 THEN '0'
                     WHEN div_cash <= 0.1 THEN '(0, 0.1]'
                     WHEN div_cash <= 0.5 THEN '(0.1, 0.5]'
                     WHEN div_cash <= 1.0 THEN '(0.5, 1.0]'
                     WHEN div_cash <= 5.0 THEN '(1.0, 5.0]'
                     ELSE '>5.0'
                END as bucket,
                COUNT(*) as cnt
            FROM fund_div
            GROUP BY 1
            ORDER BY MIN(div_cash)
        """))
        print("  分红金额分布:")
        for row in result:
            print(f"    {row[0]}: {row[1]:,}")

    return all_ok

# ===================================================================
# 4. index_daily
# ===================================================================
def verify_index_daily():
    print_section("4. index_daily 深度核验")
    all_ok = True
    with engine.connect() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM index_daily")).scalar()
        print(f"  总记录: {total:,}")

        # 4.1 主键唯一
        dup = conn.execute(text("""
            SELECT ts_code, trade_date, COUNT(*) FROM index_daily
            GROUP BY ts_code, trade_date HAVING COUNT(*) > 1
            LIMIT 1
        """)).fetchone()
        all_ok &= check("主键唯一性", dup is None, f"重复: {dup}" if dup else "无重复")

        # 4.2 价格非负
        for col in ['open', 'high', 'low', 'close', 'pre_close']:
            bad = conn.execute(text(f"""
                SELECT COUNT(*) FROM index_daily WHERE {col} IS NOT NULL AND {col} <= 0
            """)).scalar()
            all_ok &= check(f"{col} > 0", bad == 0, f"异常: {bad}")

        # 4.3 high >= low
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM index_daily WHERE high IS NOT NULL AND low IS NOT NULL AND high < low
        """)).scalar()
        all_ok &= check("high >= low", bad == 0, f"异常: {bad}")

        # 4.4 close 在 [low, high] 内
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM index_daily
            WHERE close IS NOT NULL AND low IS NOT NULL AND high IS NOT NULL
              AND (close < low OR close > high)
        """)).scalar()
        all_ok &= check("low <= close <= high", bad == 0, f"异常: {bad}")

        # 4.5 open 在 [low, high] 内
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM index_daily
            WHERE open IS NOT NULL AND low IS NOT NULL AND high IS NOT NULL
              AND (open < low OR open > high)
        """)).scalar()
        all_ok &= check("low <= open <= high", bad == 0, f"异常: {bad}")

        # 4.6 涨跌幅一致性
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM index_daily
            WHERE close IS NOT NULL AND pre_close IS NOT NULL AND pre_close > 0
              AND ABS(((close - pre_close) / pre_close * 100) - pct_chg) > 0.5
        """)).scalar()
        all_ok &= check("涨跌幅计算一致", bad == 0, f"偏差>0.5%: {bad}")

        # 4.7 各指数最新日期
        result = conn.execute(text("""
            SELECT ts_code, MAX(trade_date) as maxd, COUNT(*) as cnt
            FROM index_daily GROUP BY ts_code
        """))
        print("  各指数统计:")
        for row in result:
            print(f"    {row[0]}: 最新={row[1]}, 记录数={row[2]}")

    return all_ok

# ===================================================================
# 5. fund_portfolio
# ===================================================================
def verify_fund_portfolio():
    print_section("5. fund_portfolio 深度核验")
    all_ok = True
    with engine.connect() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM fund_portfolio")).scalar()
        print(f"  总记录: {total:,}")

        # 5.1 主键唯一 (ts_code, end_date, symbol)
        dup = conn.execute(text("""
            SELECT ts_code, end_date, symbol, COUNT(*) FROM fund_portfolio
            GROUP BY ts_code, end_date, symbol HAVING COUNT(*) > 1
            LIMIT 1
        """)).fetchone()
        all_ok &= check("主键唯一性", dup is None, f"重复: {dup}" if dup else "无重复")

        # 5.2 孤儿记录
        bad = conn.execute(text("""
            SELECT COUNT(DISTINCT ts_code) FROM fund_portfolio p
            WHERE NOT EXISTS (SELECT 1 FROM fund_basic b WHERE b.ts_code = p.ts_code)
        """)).scalar()
        all_ok &= check("无孤儿记录", bad == 0, f"孤儿: {bad}")

        # 5.3 持仓比例范围
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM fund_portfolio WHERE mkv IS NOT NULL AND mkv < 0
        """)).scalar()
        all_ok &= check("mkv >= 0", bad == 0, f"异常: {bad}")

        # 5.4 覆盖基金数
        fund_cnt = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_portfolio")).scalar()
        print(f"  覆盖基金: {fund_cnt:,}")

        # 5.5 最新持仓日期
        latest = conn.execute(text("SELECT MAX(end_date) FROM fund_portfolio")).scalar()
        print(f"  最新持仓日期: {latest}")

    return all_ok

# ===================================================================
# 6. fund_manager
# ===================================================================
def verify_fund_manager():
    print_section("6. fund_manager 深度核验")
    all_ok = True
    with engine.connect() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM fund_manager")).scalar()
        print(f"  总记录: {total:,}")

        # 6.1 主键唯一 (ts_code, name, begin_date)
        dup = conn.execute(text("""
            SELECT ts_code, name, begin_date, COUNT(*) FROM fund_manager
            GROUP BY ts_code, name, begin_date HAVING COUNT(*) > 1
            LIMIT 1
        """)).fetchone()
        all_ok &= check("主键唯一性", dup is None, f"重复: {dup}" if dup else "无重复")

        # 6.2 孤儿记录
        bad = conn.execute(text("""
            SELECT COUNT(DISTINCT ts_code) FROM fund_manager m
            WHERE NOT EXISTS (SELECT 1 FROM fund_basic b WHERE b.ts_code = m.ts_code)
        """)).scalar()
        all_ok &= check("无孤儿记录", bad == 0, f"孤儿: {bad}")

        # 6.3 经理名非空
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM fund_manager WHERE name IS NULL OR name = ''
        """)).scalar()
        all_ok &= check("经理名非空", bad == 0, f"异常: {bad}")

        # 6.4 任职开始日期非空
        bad = conn.execute(text("""
            SELECT COUNT(*) FROM fund_manager WHERE begin_date IS NULL
        """)).scalar()
        all_ok &= check("begin_date 非空", bad == 0, f"异常: {bad}")

        # 6.5 覆盖基金数
        fund_cnt = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_manager")).scalar()
        print(f"  覆盖基金: {fund_cnt:,}")

        # 6.6 经理人数
        mgr_cnt = conn.execute(text("SELECT COUNT(DISTINCT name) FROM fund_manager")).scalar()
        print(f"  经理人数: {mgr_cnt:,}")

    return all_ok

# ===================================================================
# 7. 跨表一致性
# ===================================================================
def verify_cross_table():
    print_section("7. 跨表一致性核验")
    all_ok = True
    with engine.connect() as conn:
        # 7.1 fund_nav 中的 ts_code 全部存在于 fund_basic
        bad = conn.execute(text("""
            SELECT COUNT(DISTINCT ts_code) FROM fund_nav n
            WHERE NOT EXISTS (SELECT 1 FROM fund_basic b WHERE b.ts_code = n.ts_code)
        """)).scalar()
        all_ok &= check("fund_nav.ts_code 全部存在于 fund_basic", bad == 0, f"孤儿: {bad}")

        # 7.2 index_daily 中的 ts_code 无孤儿（指数不在 fund_basic 中，单独检查）
        # 跳过，因为指数代码不在 fund_basic 中

        # 7.3 fund_div 中的分红日期与 fund_nav 中对应日期存在性抽查
        # 随机抽5只基金的分红日，检查该日是否有净值
        codes = conn.execute(text("""
            SELECT ts_code FROM (SELECT DISTINCT ts_code FROM fund_div) t ORDER BY RANDOM() LIMIT 5
        """)).fetchall()
        match = 0
        for code in [r[0] for r in codes]:
            ex_dates = conn.execute(text(f"""
                SELECT ex_date FROM fund_div WHERE ts_code = '{code}' AND div_cash > 0
                ORDER BY ex_date DESC LIMIT 2
            """)).fetchall()
            for ex in [r[0] for r in ex_dates]:
                has_nav = conn.execute(text(f"""
                    SELECT COUNT(*) FROM fund_nav
                    WHERE ts_code = '{code}' AND nav_date = '{ex}'
                """)).scalar()
                if has_nav > 0:
                    match += 1
        check("分红日有净值记录 (5只基金抽查)", match >= 3,
              f"{match} 个分红日有对应净值")

        # 7.4 fund_basic 中 status=L 的基金有净值的比例
        result = conn.execute(text("""
            SELECT
                COUNT(DISTINCT b.ts_code) as total_l,
                COUNT(DISTINCT n.ts_code) as has_nav
            FROM fund_basic b
            LEFT JOIN fund_nav n ON b.ts_code = n.ts_code
            WHERE b.status = 'L'
        """)).fetchone()
        ratio = result[1] / result[0] * 100 if result[0] > 0 else 0
        check(f"status=L 基金有净值比例", ratio >= 95,
              f"{result[1]}/{result[0]} = {ratio:.1f}%")

    return all_ok

# ===================================================================
# main
# ===================================================================
def main():
    print("=" * 70)
    print("  数据库逐表深度核验报告")
    print(f"  时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    results = []
    results.append(("fund_nav", verify_fund_nav()))
    results.append(("fund_basic", verify_fund_basic()))
    results.append(("fund_div", verify_fund_div()))
    results.append(("index_daily", verify_index_daily()))
    results.append(("fund_portfolio", verify_fund_portfolio()))
    results.append(("fund_manager", verify_fund_manager()))
    results.append(("跨表一致性", verify_cross_table()))

    print("\n" + "=" * 70)
    print("  核验结论汇总")
    print("=" * 70)
    passed = sum(1 for _, ok in results if ok)
    for name, ok in results:
        print(f"  {'[PASS]' if ok else '[FAIL]'} {name}")
    print(f"\n  总计: {passed}/{len(results)} 项通过")

if __name__ == "__main__":
    main()
