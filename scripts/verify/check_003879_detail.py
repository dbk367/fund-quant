"""详细分析 003879.OF 2022-12-31 的重复记录问题"""
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

with engine.connect() as conn:
    # 查数据库里同一天有几条记录
    print('=== 数据库中 003879.OF 2022-12-31 的记录数 ===')
    result = conn.execute(text("""
        SELECT nav_date, unit_nav, accum_nav, adj_nav
        FROM fund_nav
        WHERE ts_code = '003879.OF' AND nav_date = '2022-12-31'
    """))
    rows = list(result)
    print(f'  记录数: {len(rows)}')
    for row in rows:
        print(f'  {row[0]} unit={row[1]} accum={row[2]} adj={row[3]}')

    # 查 003879.OF 是什么基金
    print()
    print('=== 基金基本信息 ===')
    result = conn.execute(text("""
        SELECT ts_code, name, fund_type, status, found_date
        FROM fund_basic WHERE ts_code = '003879.OF'
    """))
    for row in result:
        print(f'  {row[0]} {row[1]} [{row[2]}] status={row[3]} found={row[4]}')

    # 查 003879.OF 的历史净值数量
    print()
    print('=== 003879.OF 净值历史统计 ===')
    result = conn.execute(text("""
        SELECT COUNT(*) as cnt, MIN(nav_date) as mind, MAX(nav_date) as maxd
        FROM fund_nav WHERE ts_code = '003879.OF'
    """)).fetchone()
    print(f'  总记录: {result[0]}, 最早: {result[1]}, 最新: {result[2]}')
