from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

with engine.connect() as conn:
    print('=== 003816.OF 分红前后净值 ===')
    result = conn.execute(text("""
        SELECT nav_date, unit_nav, accum_nav, adj_nav
        FROM fund_nav
        WHERE ts_code = '003816.OF'
          AND nav_date BETWEEN '2017-12-20' AND '2018-01-05'
        ORDER BY nav_date
    """))
    for row in result:
        print(f'  {row[0]} unit={row[1]} accum={row[2]} adj={row[3]}')

    # 同时确认 000089.OF 的最早净值日期
    print()
    print('=== 000089.OF 最早净值 ===')
    result = conn.execute(text("""
        SELECT nav_date, unit_nav FROM fund_nav
        WHERE ts_code = '000089.OF'
        ORDER BY nav_date ASC
        LIMIT 5
    """))
    for row in result:
        print(f'  {row[0]} unit={row[1]}')
