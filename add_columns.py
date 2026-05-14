#!/usr/bin/env python3
"""添加缺失的列到 index_daily 表"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.database.database import engine
from sqlalchemy import text

def main():
    with engine.connect() as conn:
        # 添加缺失的列
        conn.execute(text('ALTER TABLE index_daily ADD COLUMN IF NOT EXISTS pre_close FLOAT'))
        conn.execute(text('ALTER TABLE index_daily ADD COLUMN IF NOT EXISTS change FLOAT'))
        conn.commit()
        print('Columns added successfully!')

if __name__ == '__main__':
    main()