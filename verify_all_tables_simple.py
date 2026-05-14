#!/usr/bin/env python
# -*- coding: utf-8 -*-

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from sqlalchemy import create_engine, text
from database.database import DATABASE_URL

engine = create_engine(DATABASE_URL)

def main():
    with engine.connect() as conn:
        # 验证 fund_basic
        total = conn.execute(text("SELECT COUNT(*) FROM fund_basic")).scalar()
        print("fund_basic 记录数:", total)
        
        # 验证 fund_nav
        total = conn.execute(text("SELECT COUNT(*) FROM fund_nav")).scalar()
        print("fund_nav 记录数:", total)
        
        # 验证 fund_portfolio
        total = conn.execute(text("SELECT COUNT(*) FROM fund_portfolio")).scalar()
        print("fund_portfolio 记录数:", total)
        
        # 验证 fund_manager
        total = conn.execute(text("SELECT COUNT(*) FROM fund_manager")).scalar()
        print("fund_manager 记录数:", total)
        
        # 验证 fund_div
        total = conn.execute(text("SELECT COUNT(*) FROM fund_div")).scalar()
        print("fund_div 记录数:", total)
        
        # 验证 index_daily
        total = conn.execute(text("SELECT COUNT(*) FROM index_daily")).scalar()
        print("index_daily 记录数:", total)

if __name__ == "__main__":
    main()
