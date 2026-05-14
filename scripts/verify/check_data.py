#!/usr/bin/env python3
"""检查数据库数据"""
import warnings
warnings.filterwarnings('ignore', message="Pandas requires version.*")

from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

tables = ['fund_basic', 'fund_nav', 'fund_portfolio', 'fund_manager', 'fund_div', 'fund_factor', 'index_daily']

print('各表记录数:')
with engine.connect() as conn:
    for table in tables:
        count = conn.execute(text(f'SELECT COUNT(*) FROM {table}')).scalar()
        print(f'  {table}: {count}')