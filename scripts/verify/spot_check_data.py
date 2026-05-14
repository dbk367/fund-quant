"""
数据库数据全面抽查验证脚本
通过随机抽样 + 与 Tushare API 原始数据对比 + 内部逻辑自洽性检查
来验证入库数据的正确性。
"""

import os
import sys
import random
import warnings
import pandas as pd
from datetime import datetime, timedelta
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

# 引入项目模块
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from src.data_ingestion.tushare_api import fund_nav as api_fund_nav
warnings.filterwarnings('ignore')
random.seed(42)

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))
TODAY = datetime(2026, 5, 8)
PASS = "[PASS]"
FAIL = "[FAIL]"
WARN = "[WARN]"

def print_section(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")

def check_result(label, ok, detail=""):
    status = PASS if ok else FAIL
    print(f"  {status} {label}")
    if detail:
        print(f"         {detail}")
    return ok

# ------------------------------------------------------------------
# 1. 随机抽样与 Tushare 原始数据对比 (fund_nav)
# ------------------------------------------------------------------
def spot_check_fund_nav():
    print_section("1. fund_nav 随机抽样 vs Tushare 原始数据")

    with engine.connect() as conn:
        # 随机抽取 10 只基金
        codes = conn.execute(text("""
            SELECT ts_code FROM fund_nav
            GROUP BY ts_code HAVING COUNT(*) >= 50
            ORDER BY RANDOM()
            LIMIT 10
        """)).fetchall()
        codes = [r[0] for r in codes]

    print(f"  抽样基金: {codes}")
    ok_count = 0

    for code in codes:
        with engine.connect() as conn:
            db_df = pd.read_sql(text(f"""
                SELECT ts_code, nav_date, unit_nav, accum_nav, adj_nav
                FROM fund_nav
                WHERE ts_code = '{code}'
                ORDER BY nav_date DESC
                LIMIT 5
            """), conn)

        # 从 Tushare 拉原始数据
        try:
            raw = api_fund_nav(ts_code=code, start_date='20260101', end_date='20260508', fields='ts_code,nav_date,unit_nav,accum_nav,adj_nav')
            if raw is None or raw.empty:
                print(f"  {WARN} {code}: Tushare 返回空（可能是最新无数据）")
                continue
            raw['nav_date'] = pd.to_datetime(raw['nav_date'])
            db_df['nav_date'] = pd.to_datetime(db_df['nav_date'])
            merged = db_df.merge(raw, on=['ts_code', 'nav_date'], suffixes=('_db', '_api'), how='inner')
            if merged.empty:
                print(f"  {WARN} {code}: 日期交集为空")
                continue

            mismatches = []
            for _, row in merged.iterrows():
                for col in ['unit_nav', 'accum_nav', 'adj_nav']:
                    db_val = row.get(f'{col}_db')
                    api_val = row.get(f'{col}_api')
                    if pd.isna(db_val) and pd.isna(api_val):
                        continue
                    if pd.isna(db_val) or pd.isna(api_val):
                        mismatches.append(f"{col} null mismatch")
                        continue
                    if abs(float(db_val) - float(api_val)) > 0.0001:
                        mismatches.append(f"{col} db={db_val} api={api_val}")

            if mismatches:
                print(f"  {FAIL} {code}: {', '.join(mismatches[:3])}")
            else:
                print(f"  {PASS} {code}: 最近 {len(merged)} 条记录与 Tushare 完全一致")
                ok_count += 1
        except Exception as e:
            print(f"  {FAIL} {code}: API 异常 {e}")

    return check_result("fund_nav API 对比", ok_count >= 7,
                        f"10只基金中 {ok_count} 只完全一致")

# ------------------------------------------------------------------
# 2. fund_nav 内部逻辑自洽性
# ------------------------------------------------------------------
def check_nav_internal_logic():
    print_section("2. fund_nav 内部逻辑自洽性检查")

    all_ok = True
    with engine.connect() as conn:
        # 2.1 unit_nav 必须 > 0（除极端情况外）
        r = conn.execute(text("""
            SELECT COUNT(*) FROM fund_nav
            WHERE unit_nav <= 0 OR unit_nav > 1000
        """)).scalar()
        all_ok &= check_result("unit_nav 范围 (0, 1000]", r == 0, f"异常记录: {r}")

        # 2.2 同一基金同一日期不得重复
        r = conn.execute(text("""
            SELECT ts_code, nav_date, COUNT(*) FROM fund_nav
            GROUP BY ts_code, nav_date HAVING COUNT(*) > 1
            LIMIT 1
        """)).fetchone()
        all_ok &= check_result("主键唯一性 (ts_code+nav_date)", r is None,
                                f"重复样例: {r}" if r else "无重复")

        # 2.3 随机抽 5 只基金，检查净值序列连续性（交易日缺失不超过5天连续）
        codes = conn.execute(text("""
            SELECT ts_code FROM fund_nav
            GROUP BY ts_code HAVING COUNT(*) BETWEEN 100 AND 500
            ORDER BY RANDOM()
            LIMIT 5
        """)).fetchall()
        codes = [r[0] for r in codes]

        gap_issues = 0
        for code in codes:
            df = pd.read_sql(text(f"""
                SELECT nav_date FROM fund_nav
                WHERE ts_code = '{code}'
                ORDER BY nav_date
            """), conn)
            df['nav_date'] = pd.to_datetime(df['nav_date'])
            df['diff'] = df['nav_date'].diff().dt.days
            # 允许>5天的间隔（长假/春节/国庆），但记录>10个连续长间隔则视为问题
            long_gaps = df[df['diff'] > 10]
            if len(long_gaps) > 10:
                gap_issues += 1
        all_ok &= check_result("净值序列长间隔检查", gap_issues == 0,
                                f"{gap_issues}/5 只基金存在异常长间隔")

        # 2.4 随机抽样：adj_nav 与 unit_nav 的同向性（同涨同跌比例）
        code = conn.execute(text("""
            SELECT ts_code FROM fund_nav
            WHERE adj_nav IS NOT NULL AND unit_nav IS NOT NULL
            GROUP BY ts_code HAVING COUNT(*) > 100
            ORDER BY RANDOM()
            LIMIT 1
        """)).scalar()

        df = pd.read_sql(text(f"""
            SELECT unit_nav, adj_nav FROM fund_nav
            WHERE ts_code = '{code}' AND adj_nav IS NOT NULL
            ORDER BY nav_date
        """), conn)
        if len(df) > 1:
            df['unit_chg'] = df['unit_nav'].diff()
            df['adj_chg'] = df['adj_nav'].diff()
            same_dir = ((df['unit_chg'] > 0) & (df['adj_chg'] > 0)) | \
                       ((df['unit_chg'] < 0) & (df['adj_chg'] < 0)) | \
                       ((df['unit_chg'] == 0) & (df['adj_chg'] == 0))
            ratio = same_dir.sum() / len(df.dropna())
            all_ok &= check_result(f"adj_nav 与 unit_nav 同向性 ({code})", ratio > 0.95,
                                    f"同向比例: {ratio:.2%}")

    return all_ok

# ------------------------------------------------------------------
# 3. fund_div 与 fund_nav 交叉验证
# ------------------------------------------------------------------
def check_div_nav_consistency():
    print_section("3. fund_div 与 fund_nav 交叉验证")

    all_ok = True
    with engine.connect() as conn:
        # 3.1 分红表的基金必须存在于 fund_basic
        r = conn.execute(text("""
            SELECT COUNT(DISTINCT ts_code) FROM fund_div d
            WHERE NOT EXISTS (SELECT 1 FROM fund_basic b WHERE b.ts_code = d.ts_code)
        """)).scalar()
        all_ok &= check_result("分红表基金均存在于 fund_basic", r == 0, f"孤儿记录: {r}")

        # 3.2 随机抽 5 只有分红记录的基金，检查分红日附近净值是否有对应跳变
        codes = conn.execute(text("""
            SELECT ts_code FROM fund_div
            GROUP BY ts_code HAVING COUNT(*) >= 3
            ORDER BY RANDOM()
            LIMIT 5
        """)).fetchall()
        codes = [r[0] for r in codes]

        div_match_ok = 0
        for code in codes:
            divs = pd.read_sql(text(f"""
                SELECT ex_date, div_cash FROM fund_div
                WHERE ts_code = '{code}' AND div_cash > 0
                ORDER BY ex_date
            """), conn)
            navs = pd.read_sql(text(f"""
                SELECT nav_date, unit_nav FROM fund_nav
                WHERE ts_code = '{code}' AND unit_nav IS NOT NULL
                ORDER BY nav_date
            """), conn)
            if divs.empty or navs.empty:
                continue
            navs['nav_date'] = pd.to_datetime(navs['nav_date'])
            divs['ex_date'] = pd.to_datetime(divs['ex_date'])

            matched = 0
            for _, div in divs.iterrows():
                ex = div['ex_date']
                # 查找除息日前后各1天的净值
                before = navs[navs['nav_date'] < ex].tail(1)
                after = navs[navs['nav_date'] >= ex].head(1)
                if before.empty or after.empty:
                    continue
                drop = float(before['unit_nav'].iloc[0]) - float(after['unit_nav'].iloc[0])
                # 允许误差：分红金额与净值下跌应该在同一数量级（不完全相等因为还有市场波动）
                if abs(drop - float(div['div_cash'])) < 0.05:
                    matched += 1
            if matched >= len(divs) * 0.5:
                div_match_ok += 1

        all_ok &= check_result("分红日净值跳变匹配", div_match_ok >= 3,
                                f"{div_match_ok}/5 只基金匹配")

        # 3.3 分红金额合理性
        r = conn.execute(text("""
            SELECT COUNT(*) FROM fund_div WHERE div_cash <= 0 OR div_cash > 5
        """)).scalar()
        all_ok &= check_result("分红金额合理性 (0, 5]", r == 0, f"异常记录: {r}")

    return all_ok

# ------------------------------------------------------------------
# 4. fund_basic 字段合理性
# ------------------------------------------------------------------
def check_fund_basic_logic():
    print_section("4. fund_basic 字段合理性检查")

    all_ok = True
    with engine.connect() as conn:
        # 4.1 成立日期不得晚于最新净值日期（对 status=L 基金）
        r = conn.execute(text("""
            SELECT COUNT(*) FROM fund_basic b
            JOIN fund_nav n ON b.ts_code = n.ts_code
            WHERE b.found_date IS NOT NULL AND b.found_date > n.nav_date
        """)).scalar()
        all_ok &= check_result("成立日期 <= 最早净值日期", r == 0, f"异常记录: {r}")

        # 4.2 清盘日期晚于成立日期
        r = conn.execute(text("""
            SELECT COUNT(*) FROM fund_basic
            WHERE found_date IS NOT NULL AND delist_date IS NOT NULL
              AND delist_date < found_date
        """)).scalar()
        all_ok &= check_result("清盘日期 >= 成立日期", r == 0, f"异常记录: {r}")

        # 4.3 status 字段合法性
        r = conn.execute(text("""
            SELECT COUNT(*) FROM fund_basic
            WHERE status NOT IN ('L', 'I', 'D')
        """)).scalar()
        all_ok &= check_result("status 取值合法 (L/I/D)", r == 0, f"异常记录: {r}")

        # 4.4 净值日期与状态一致性：status=D 的基金不应有最新净值（允许清盘前有历史）
        r = conn.execute(text("""
            SELECT COUNT(DISTINCT b.ts_code) FROM fund_basic b
            JOIN fund_nav n ON b.ts_code = n.ts_code
            WHERE b.status = 'D'
              AND n.nav_date >= (CURRENT_DATE - INTERVAL '30 days')
        """)).scalar()
        # 已清盘基金30天内还有净值=可能是数据源状态未更新，记为WARN
        check_result("已清盘基金近30天无净值", r <= 5,
                     f"有 {r} 只已清盘基金近30天仍有净值（可能状态未同步）")

    return all_ok

# ------------------------------------------------------------------
# 5. index_daily 内部验证
# ------------------------------------------------------------------
def check_index_daily():
    print_section("5. index_daily 内部验证")

    all_ok = True
    with engine.connect() as conn:
        # 5.1 涨跌幅自洽性：检查 close/pre_close 与 pct_chg
        r = conn.execute(text("""
            SELECT COUNT(*) FROM index_daily
            WHERE close IS NOT NULL AND pre_close IS NOT NULL AND pre_close > 0
              AND ABS(((close - pre_close) / pre_close * 100) - pct_chg) > 0.5
        """)).scalar()
        all_ok &= check_result("涨跌幅计算自洽", r == 0, f"偏差>0.5%的记录: {r}")

        # 5.2 指数无重复日期
        r = conn.execute(text("""
            SELECT ts_code, trade_date, COUNT(*) FROM index_daily
            GROUP BY ts_code, trade_date HAVING COUNT(*) > 1
            LIMIT 1
        """)).fetchone()
        all_ok &= check_result("指数日期唯一性", r is None,
                                f"重复样例: {r}" if r else "无重复")

        # 5.3 指数连续性检查（沪深300 000300.SH 的交易日不应有大间隔）
        df = pd.read_sql(text("""
            SELECT trade_date FROM index_daily
            WHERE ts_code = '000300.SH'
            ORDER BY trade_date
        """), conn)
        df['trade_date'] = pd.to_datetime(df['trade_date'])
        df['diff'] = df['trade_date'].diff().dt.days
        long_gaps = df[df['diff'] > 7]
        # 允许春节/国庆长假，超过10个长间隔才告警
        all_ok &= check_result("沪深300 交易日连续性", len(long_gaps) < 10,
                                f"超过7天的间隔有 {len(long_gaps)} 个")

    return all_ok

# ------------------------------------------------------------------
# 6. 跨表一致性抽查
# ------------------------------------------------------------------
def check_cross_table():
    print_section("6. 跨表一致性抽查")

    all_ok = True
    with engine.connect() as conn:
        # 6.1 fund_manager 中的 ts_code 必须存在于 fund_basic
        r = conn.execute(text("""
            SELECT COUNT(DISTINCT ts_code) FROM fund_manager m
            WHERE NOT EXISTS (SELECT 1 FROM fund_basic b WHERE b.ts_code = m.ts_code)
        """)).scalar()
        all_ok &= check_result("fund_manager.ts_code 存在于 fund_basic", r == 0, f"孤儿: {r}")

        # 6.2 fund_portfolio 中的 ts_code 必须存在于 fund_basic
        r = conn.execute(text("""
            SELECT COUNT(DISTINCT ts_code) FROM fund_portfolio p
            WHERE NOT EXISTS (SELECT 1 FROM fund_basic b WHERE b.ts_code = p.ts_code)
        """)).scalar()
        all_ok &= check_result("fund_portfolio.ts_code 存在于 fund_basic", r == 0, f"孤儿: {r}")

        # 6.3 fund_div 中的 ts_code 必须存在于 fund_basic
        r = conn.execute(text("""
            SELECT COUNT(DISTINCT ts_code) FROM fund_div d
            WHERE NOT EXISTS (SELECT 1 FROM fund_basic b WHERE b.ts_code = d.ts_code)
        """)).scalar()
        all_ok &= check_result("fund_div.ts_code 存在于 fund_basic", r == 0, f"孤儿: {r}")

        # 6.4 随机抽 10 只基金，验证各表记录数正相关（大体一致即可）
        codes = conn.execute(text("""
            SELECT ts_code FROM fund_basic
            WHERE status = 'L'
            ORDER BY RANDOM()
            LIMIT 10
        """)).fetchall()
        codes = [r[0] for r in codes]

        match_ok = 0
        for code in codes:
            nav_cnt = conn.execute(text(f"SELECT COUNT(*) FROM fund_nav WHERE ts_code = '{code}'")).scalar() or 0
            div_cnt = conn.execute(text(f"SELECT COUNT(*) FROM fund_div WHERE ts_code = '{code}'")).scalar() or 0
            mg_cnt = conn.execute(text(f"SELECT COUNT(*) FROM fund_manager WHERE ts_code = '{code}'")).scalar() or 0
            # 逻辑：有净值的基金应该有基本信息；有分红的基金应该有净值
            has_nav = nav_cnt > 0
            has_basic = conn.execute(text(f"SELECT COUNT(*) FROM fund_basic WHERE ts_code = '{code}'")).scalar() > 0
            if has_basic and (not has_nav or div_cnt <= nav_cnt):
                match_ok += 1
        all_ok &= check_result("抽样跨表记录数逻辑一致", match_ok >= 8,
                                f"{match_ok}/10 只基金逻辑一致")

    return all_ok

# ------------------------------------------------------------------
# 7. 整体统计摘要
# ------------------------------------------------------------------
def print_summary():
    print_section("7. 抽查统计摘要")
    with engine.connect() as conn:
        metrics = {
            "fund_basic 总数": conn.execute(text("SELECT COUNT(*) FROM fund_basic")).scalar(),
            "fund_nav 总数": conn.execute(text("SELECT COUNT(*) FROM fund_nav")).scalar(),
            "fund_div 总数": conn.execute(text("SELECT COUNT(*) FROM fund_div")).scalar(),
            "index_daily 总数": conn.execute(text("SELECT COUNT(*) FROM index_daily")).scalar(),
            "fund_manager 总数": conn.execute(text("SELECT COUNT(*) FROM fund_manager")).scalar(),
            "fund_portfolio 总数": conn.execute(text("SELECT COUNT(*) FROM fund_portfolio")).scalar(),
        }
        for k, v in metrics.items():
            print(f"  {k}: {v:,}")

        # 最新日期
        latest_nav = conn.execute(text("SELECT MAX(nav_date) FROM fund_nav")).scalar()
        latest_idx = conn.execute(text("SELECT MAX(trade_date) FROM index_daily")).scalar()
        latest_div = conn.execute(text("SELECT MAX(ann_date) FROM fund_div")).scalar()
        print(f"\n  fund_nav 最新日期: {latest_nav}")
        print(f"  index_daily 最新日期: {latest_idx}")
        print(f"  fund_div 最新日期: {latest_div}")

# ------------------------------------------------------------------
# main
# ------------------------------------------------------------------
def main():
    print("=" * 60)
    print("  数据库数据全面抽查验证报告")
    print(f"  时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    results = []
    results.append(("fund_nav API 对比", spot_check_fund_nav()))
    results.append(("fund_nav 内部逻辑", check_nav_internal_logic()))
    results.append(("fund_div 交叉验证", check_div_nav_consistency()))
    results.append(("fund_basic 字段逻辑", check_fund_basic_logic()))
    results.append(("index_daily 验证", check_index_daily()))
    results.append(("跨表一致性", check_cross_table()))
    print_summary()

    print("\n" + "=" * 60)
    print("  抽查结论汇总")
    print("=" * 60)
    passed = sum(1 for _, ok in results if ok)
    total = len(results)
    for name, ok in results:
        print(f"  {'[PASS]' if ok else '[FAIL]'} {name}")
    print(f"\n  总计: {passed}/{total} 项通过抽查")
    if passed == total:
        print(f"  结论: 抽查全部通过，数据正确性置信度高。")
    elif passed >= total - 1:
        print(f"  结论: 抽查基本通过，个别项目需关注（非致命问题）。")
    else:
        print(f"  结论: 抽查发现多项异常，建议排查数据管道。")

if __name__ == "__main__":
    main()
