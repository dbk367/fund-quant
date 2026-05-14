#!/usr/bin/env python3
"""详细调试数据写入流程"""

import logging
from src.config.logging_config import setup_logging

logger = setup_logging()

import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os
import sys

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

logger.info('清空测试数据...')
with engine.connect() as conn:
    conn.execute(text('DELETE FROM fund_basic'))
    conn.commit()

# 测试获取数据
logger.info('\n测试获取 Tushare 数据...')
from src.data_ingestion import tushare_api

try:
    df = tushare_api.fund_basic(market='O', limit=10)
    logger.info(f'成功获取 {len(df)} 条数据')
    logger.debug('列名: %s', df.columns.tolist())
except Exception as e:
    logger.error('获取数据失败', exc_info=True)
    sys.exit(1)

# 测试写入
logger.info('\n测试写入数据库...')
from src.database.utils import insert_on_conflict_update

# 只保留表中有的列
columns_to_keep = [
    'ts_code', 'name', 'management', 'custodian', 'fund_type', 
    'found_date', 'due_date', 'list_date', 'issue_date', 'delist_date',
    'issue_amount', 'm_fee', 'c_fee', 'duration_year', 'p_value', 
    'min_amount', 'exp_return', 'benchmark', 'status', 'invest_type', 
    'type', 'trustee', 'purc_startdate', 'redm_startdate', 'market'
]

df = df[columns_to_keep]
logger.info(f'准备写入 {len(df)} 条数据，列数: {len(df.columns)}')

try:
    df.to_sql('fund_basic', engine, if_exists='append', index=False, 
              method=insert_on_conflict_update, chunksize=100)
    logger.info('写入成功')
    
    with engine.connect() as conn:
        count = conn.execute(text('SELECT COUNT(*) FROM fund_basic')).scalar()
        logger.info(f'fund_basic 记录数: {count}')
        
except Exception as e:
    logger.error('写入失败', exc_info=True)