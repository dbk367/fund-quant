from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

with engine.connect() as conn:
    # 1. adj_nav 异常的 1,213,175 条到底是什么情况？
    print('=== 1. adj_nav 异常根因分析 ===')
    result = conn.execute(text("""
        SELECT
            CASE WHEN adj_nav IS NULL THEN 'NULL'
                 WHEN adj_nav <= 0 THEN '<=0'
                 WHEN adj_nav > 1000 THEN '>1000'
            END as bucket,
            COUNT(*) as cnt
        FROM fund_nav
        WHERE adj_nav IS NULL OR adj_nav <= 0 OR adj_nav > 1000
        GROUP BY 1
    """))
    for row in result:
        print(f'  {row[0]}: {row[1]:,}')

    # adj_nav NULL 但 unit_nav 有值的基金类型分布
    print()
    print('  adj_nav=NULL 但 unit_nav 有值的基金类型分布:')
    result = conn.execute(text("""
        SELECT b.fund_type, COUNT(*) as cnt
        FROM fund_nav n
        JOIN fund_basic b ON n.ts_code = b.ts_code
        WHERE n.adj_nav IS NULL AND n.unit_nav IS NOT NULL
        GROUP BY b.fund_type
        ORDER BY cnt DESC
        LIMIT 10
    """))
    for row in result:
        print(f'    {row[0]}: {row[1]:,}')

    # 2. accum_nav 空值的基金类型分布
    print()
    print('=== 2. accum_nav 空值根因分析 ===')
    result = conn.execute(text("""
        SELECT
            CASE WHEN accum_nav IS NULL THEN 'NULL'
                 WHEN accum_nav <= 0 THEN '<=0'
                 WHEN accum_nav > 1000 THEN '>1000'
            END as bucket,
            COUNT(*) as cnt
        FROM fund_nav
        WHERE accum_nav IS NULL OR accum_nav <= 0 OR accum_nav > 1000
        GROUP BY 1
    """))
    for row in result:
        print(f'  {row[0]}: {row[1]:,}')

    print()
    print('  accum_nav=NULL 的基金类型分布:')
    result = conn.execute(text("""
        SELECT b.fund_type, COUNT(*) as cnt
        FROM fund_nav n
        JOIN fund_basic b ON n.ts_code = b.ts_code
        WHERE n.accum_nav IS NULL
        GROUP BY b.fund_type
        ORDER BY cnt DESC
        LIMIT 10
    """))
    for row in result:
        print(f'    {row[0]}: {row[1]:,}')

    # 3. fund_div ex_date < ann_date 的详情
    print()
    print('=== 3. fund_div ex_date < ann_date 详情 ===')
    result = conn.execute(text("""
        SELECT ts_code, ann_date, ex_date, div_cash
        FROM fund_div
        WHERE ex_date < ann_date
        ORDER BY ann_date
    """))
    for row in result:
        print(f'  {row[0]} ann={row[1]} ex={row[2]} div={row[3]}')

    # 4. 验证 adj_nav NULL 的基金是否是某些特定类型（如货币基金）
    print()
    print('=== 4. 抽样: adj_nav 为 NULL 的基金详情 ===')
    result = conn.execute(text("""
        SELECT DISTINCT n.ts_code, b.name, b.fund_type
        FROM fund_nav n
        JOIN fund_basic b ON n.ts_code = b.ts_code
        WHERE n.adj_nav IS NULL
        LIMIT 10
    """))
    for row in result:
        print(f'  {row[0]} {row[1]} [{row[2]}]')
