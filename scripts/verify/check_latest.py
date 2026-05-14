from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

with engine.connect() as conn:
    result = conn.execute(text("SELECT MAX(nav_date) FROM fund_nav"))
    latest_nav = result.scalar()
    result = conn.execute(text("SELECT MAX(trade_date) FROM index_daily"))
    latest_idx = result.scalar()
    print(f'fund_nav 最新日期: {latest_nav}')
    print(f'index_daily 最新日期: {latest_idx}')

    if latest_nav and str(latest_nav) >= '2026-05-08':
        result = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_nav WHERE nav_date = '2026-05-08'"))
        print(f'5/8 净值覆盖: {result.scalar():,} 只基金')
    if latest_idx and str(latest_idx) >= '2026-05-08':
        result = conn.execute(text("SELECT COUNT(*) FROM index_daily WHERE trade_date = '2026-05-08'"))
        print(f'5/8 指数覆盖: {result.scalar()} 条')
