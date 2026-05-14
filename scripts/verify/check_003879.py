"""验证 003879.OF 2022-12-31 unit_nav=0 是数据源问题还是入库问题"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from src.data_ingestion.tushare_api import fund_nav as api_fund_nav

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

# 1. 从数据库读取 003879.OF 2022-12 附近的数据
print('=== 数据库记录 ===')
with engine.connect() as conn:
    result = conn.execute(text("""
        SELECT nav_date, unit_nav, accum_nav, adj_nav
        FROM fund_nav
        WHERE ts_code = '003879.OF'
          AND nav_date BETWEEN '2022-12-20' AND '2023-01-10'
        ORDER BY nav_date
    """))
    db_rows = []
    for row in result:
        print(f'  {row[0]} unit={row[1]} accum={row[2]} adj={row[3]}')
        db_rows.append(row)

# 2. 从 Tushare API 重新拉取同一时间段
print()
print('=== Tushare API 原始数据 ===')
try:
    raw = api_fund_nav(
        ts_code='003879.OF',
        start_date='20221201',
        end_date='20230110',
        fields='ts_code,nav_date,unit_nav,accum_nav,adj_nav'
    )
    if raw is not None and not raw.empty:
        raw = raw.sort_values('nav_date')
        for _, row in raw.iterrows():
            print(f"  {row['nav_date']} unit={row['unit_nav']} accum={row['accum_nav']} adj={row['adj_nav']}")
    else:
        print('  Tushare 返回空')
except Exception as e:
    print(f'  API 异常: {e}')

# 3. 对比结论
print()
print('=== 结论 ===')
if raw is not None and not raw.empty:
    raw_1231 = raw[raw['nav_date'] == '20221231']
    if not raw_1231.empty:
        api_val = float(raw_1231.iloc[0]['unit_nav'])
        db_val = [r[1] for r in db_rows if str(r[0]) == '2022-12-31']
        db_val = float(db_val[0]) if db_val else None
        if api_val == 0.0 and db_val == 0.0:
            print('Tushare 原始数据 unit_nav=0.0，入库一致。')
            print('说明：这是数据源本身的问题（Tushare 对这只基金该日数据缺失/标注为0），非入库错误。')
        elif api_val != 0.0 and db_val == 0.0:
            print('Tushare 原始数据非0，但数据库为0。')
            print('说明：这是入库错误！')
        elif api_val == 0.0 and db_val != 0.0:
            print('Tushare 原始数据为0，但数据库非0。')
            print('说明：入库时可能已做过修正。')
        else:
            print(f'API={api_val}, DB={db_val}，两者一致且非0，无需处理。')
    else:
        print('Tushare 未返回 2022-12-31 的记录。')
else:
    print('无法从 Tushare 获取对比数据。')
