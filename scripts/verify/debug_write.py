#!/usr/bin/env python3
"""调试数据写入问题"""

import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os
import sys

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

# 测试 Tushare API
print('测试获取 Tushare 数据...')
sys.path.insert(0, 'd:/CODE/Fund/fund-quant')
from src.data_ingestion import tushare_api

try:
    df = tushare_api.fund_basic(market='O', limit=5)
    print(f'成功获取 {len(df)} 条基金数据')
    print(df[['ts_code', 'name']].head())
except Exception as e:
    print(f'获取数据失败: {e}')
    sys.exit(1)

# 测试写入
print('\n测试写入数据库...')
from src.database.utils import insert_on_conflict_update

try:
    df.to_sql('fund_basic', engine, if_exists='append', index=False, 
              method=insert_on_conflict_update, chunksize=100)
    print('写入成功')
    
    with engine.connect() as conn:
        count = conn.execute(text('SELECT COUNT(*) FROM fund_basic')).scalar()
        print(f'fund_basic 记录数: {count}')
        
except Exception as e:
    print(f'写入失败: {e}')