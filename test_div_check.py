#!/usr/bin/env python
# -*- coding: utf-8 -*-

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from sqlalchemy import create_engine, text
from database.database import DATABASE_URL

print("Connecting to database...")
engine = create_engine(DATABASE_URL)

try:
    with engine.connect() as conn:
        print("Connected successfully!")
        
        # 测试查询
        result = conn.execute(text("SELECT COUNT(*) FROM fund_basic"))
        count = result.scalar()
        print(f"fund_basic 表记录数: {count}")
        
        result = conn.execute(text("SELECT COUNT(*) FROM fund_div"))
        count = result.scalar()
        print(f"fund_div 表记录数: {count}")
        
        result = conn.execute(text("SELECT COUNT(DISTINCT ts_code) FROM fund_div"))
        count = result.scalar()
        print(f"有分红数据的基金数: {count}")
        
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
