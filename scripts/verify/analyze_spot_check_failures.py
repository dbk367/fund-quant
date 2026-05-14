from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os
import pandas as pd

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

with engine.connect() as conn:
    # 1. unit_nav 异常的1条记录
    print('=== 1. unit_nav 异常的记录 ===')
    result = conn.execute(text('''
        SELECT ts_code, nav_date, unit_nav, accum_nav, adj_nav
        FROM fund_nav WHERE unit_nav <= 0 OR unit_nav > 1000
        LIMIT 5
    '''))
    for row in result:
        print(f'  {row[0]} {row[1]}: unit_nav={row[2]}, accum={row[3]}, adj={row[4]}')

    # 2. 分红金额异常的记录
    print()
    print('=== 2. 分红金额异常的记录样本 ===')
    result = conn.execute(text('''
        SELECT ts_code, ann_date, ex_date, div_cash
        FROM fund_div WHERE div_cash <= 0 OR div_cash > 5
        ORDER BY div_cash DESC
        LIMIT 10
    '''))
    for row in result:
        print(f'  {row[0]} ann={row[1]} ex={row[2]}: div_cash={row[3]}')

    result = conn.execute(text('''
        SELECT COUNT(*) FROM fund_div WHERE div_cash <= 0
    ''')).scalar()
    print(f'  div_cash <= 0 的数量: {result}')

    result = conn.execute(text('''
        SELECT COUNT(*) FROM fund_div WHERE div_cash > 5
    ''')).scalar()
    print(f'  div_cash > 5 的数量: {result}')

    # 3. 成立日期与最早净值日期异常的样本
    print()
    print('=== 3. 成立日期 vs 最早净值日期异常样本 ===')
    result = conn.execute(text('''
        SELECT b.ts_code, b.name, b.found_date, MIN(n.nav_date) as earliest_nav
        FROM fund_basic b
        JOIN fund_nav n ON b.ts_code = n.ts_code
        WHERE b.found_date IS NOT NULL AND b.found_date > n.nav_date
        GROUP BY b.ts_code, b.name, b.found_date
        ORDER BY MIN(n.nav_date) ASC
        LIMIT 10
    '''))
    for row in result:
        print(f'  {row[0]} {row[1]}: found={row[2]}, earliest_nav={row[3]}')

    # 有多少条是因为 found_date 和 nav_date 只差几天？
    result = conn.execute(text('''
        SELECT COUNT(*) FROM (
            SELECT b.ts_code, b.found_date, MIN(n.nav_date) as earliest_nav
            FROM fund_basic b JOIN fund_nav n ON b.ts_code = n.ts_code
            WHERE b.found_date IS NOT NULL AND b.found_date > n.nav_date
            GROUP BY b.ts_code, b.found_date
            HAVING b.found_date - MIN(n.nav_date) > 30
        ) t
    ''')).scalar()
    print(f'  成立日期比最早净值晚超过30天的基金数量: {result}')

    # 4. 沪深300 长间隔详情
    print()
    print('=== 4. 沪深300 超过7天的间隔详情 ===')
    df = pd.read_sql(text('''
        SELECT trade_date FROM index_daily WHERE ts_code = '000300.SH' ORDER BY trade_date
    '''), conn)
    df['trade_date'] = pd.to_datetime(df['trade_date'])
    df['diff'] = df['trade_date'].diff().dt.days
    long = df[df['diff'] > 7][['trade_date', 'diff']].copy()
    for _, row in long.iterrows():
        print(f'  {row["trade_date"].strftime("%Y-%m-%d")}: 距上个交易日 {int(row["diff"])} 天')
