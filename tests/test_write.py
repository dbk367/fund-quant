#!/usr/bin/env python3
"""测试数据写入"""

import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

# 清空测试数据
with engine.connect() as conn:
    conn.execute(text('DELETE FROM fund_basic WHERE ts_code = \'test_fund.OF\''))
    conn.commit()
print('已清空测试数据')

# 创建测试数据
data = {
    'ts_code': ['test_fund.OF'],
    'name': ['测试基金'],
    'fund_type': ['混合型'],
    'found_date': ['2020-01-01']
}
df = pd.DataFrame(data)

print('\n方法1: 直接使用 to_sql')
try:
    df.to_sql('fund_basic', engine, if_exists='append', index=False)
    print('写入成功')
    with engine.connect() as conn:
        count = conn.execute(text('SELECT COUNT(*) FROM fund_basic')).scalar()
        print(f'记录数: {count}')
except Exception as e:
    print(f'失败: {e}')

# 清空测试数据
with engine.connect() as conn:
    conn.execute(text('DELETE FROM fund_basic WHERE ts_code = \'test_fund.OF\''))
    conn.commit()
print('\n已清空测试数据')

print('\n方法2: 使用自定义 insert_on_conflict_update')
from src.database.utils import insert_on_conflict_update
try:
    df.to_sql('fund_basic', engine, if_exists='append', index=False, method=insert_on_conflict_update)
    print('写入成功')
    with engine.connect() as conn:
        count = conn.execute(text('SELECT COUNT(*) FROM fund_basic')).scalar()
        print(f'记录数: {count}')
except Exception as e:
    print(f'失败: {e}')