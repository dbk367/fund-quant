"""清理 003879.OF 异常记录并从 Tushare 补充正确数据"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from src.data_ingestion.tushare_api import fund_nav as api_fund_nav
from src.database.utils import insert_on_conflict_update

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

# 1. 删除异常记录
print("=== Step 1: 删除异常记录 ===")
with engine.begin() as conn:
    result = conn.execute(text("""
        DELETE FROM fund_nav WHERE ts_code = '003879.OF' AND nav_date = '2022-12-31'
    """))
    print(f"  删除 {result.rowcount} 条记录")

# 2. 从 Tushare 重新拉取该时间段数据
print("\n=== Step 2: 从 Tushare 重新拉取数据 ===")
raw = api_fund_nav(
    ts_code='003879.OF',
    start_date='20221220',
    end_date='20230110',
    fields='ts_code,nav_date,unit_nav,accum_nav,adj_nav'
)
print(f"  API 返回 {len(raw)} 条记录")
if raw is not None and not raw.empty:
    raw = raw.sort_values('nav_date')
    for _, row in raw.iterrows():
        print(f"  {row['nav_date']} unit={row['unit_nav']} accum={row['accum_nav']} adj={row['adj_nav']}")

# 3. 去重并清理，然后写入数据库
print("\n=== Step 3: 去重并写入数据库 ===")
if raw is not None and not raw.empty:
    import pandas as pd
    raw['nav_date'] = pd.to_datetime(raw['nav_date'], errors='coerce').dt.date
    raw.dropna(subset=['nav_date'], inplace=True)
    # 按 ts_code + nav_date 去重：unit_nav 为 0 的视为脏数据，保留非0的；都非0则保留最后一条
    raw.sort_values('unit_nav', ascending=False, inplace=True)
    raw.drop_duplicates(subset=['ts_code', 'nav_date'], keep='first', inplace=True)
    print(f"  去重后剩余 {len(raw)} 条记录")
    raw.to_sql('fund_nav', engine, if_exists='append', index=False,
               chunksize=1000, method=insert_on_conflict_update)
    print(f"  成功写入 {len(raw)} 条记录")

# 4. 验证
print("\n=== Step 4: 验证 ===")
with engine.connect() as conn:
    result = conn.execute(text("""
        SELECT nav_date, unit_nav, accum_nav, adj_nav
        FROM fund_nav
        WHERE ts_code = '003879.OF'
          AND nav_date BETWEEN '2022-12-20' AND '2023-01-10'
        ORDER BY nav_date
    """))
    for row in result:
        print(f"  {row[0]} unit={row[1]} accum={row[2]} adj={row[3]}")

    result = conn.execute(text("""
        SELECT COUNT(*) FROM fund_nav
        WHERE ts_code = '003879.OF' AND nav_date = '2022-12-31'
    """)).scalar()
    print(f"\n  2022-12-31 记录数: {result}")
