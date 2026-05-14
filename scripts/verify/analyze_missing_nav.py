from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os
load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

with engine.connect() as conn:
    # 1. 总体分布
    print('=== 1,664只无净值基金的总体分布 ===')
    result = conn.execute(text('''
        SELECT status, COUNT(*) as cnt
        FROM fund_basic b
        WHERE NOT EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = b.ts_code)
        GROUP BY status
        ORDER BY cnt DESC
    '''))
    for row in result:
        print(f'  status={row[0]}: {row[1]:,}只')

    total = conn.execute(text('''
        SELECT COUNT(*) FROM fund_basic b
        WHERE NOT EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = b.ts_code)
    ''')).scalar()
    print(f'  总计: {total:,}只')

    # 2. 已清盘(status=D)基金的时间分布
    print()
    print('=== status=D(已清盘) 基金的时间分布 ===')
    result = conn.execute(text('''
        SELECT 
            CASE 
                WHEN delist_date IS NULL THEN '无清盘日期'
                WHEN delist_date < '2020-01-01' THEN '2020年前清盘'
                WHEN delist_date >= '2020-01-01' THEN '2020年后清盘'
            END as bucket,
            COUNT(*) as cnt
        FROM fund_basic b
        WHERE NOT EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = b.ts_code)
          AND b.status = 'D'
        GROUP BY 1
        ORDER BY cnt DESC
    '''))
    for row in result:
        print(f'  {row[0]}: {row[1]:,}只')

    # 3. 发行中(status=I)基金
    print()
    print('=== status=I(发行中) 基金的成立日期分布 ===')
    result = conn.execute(text('''
        SELECT 
            CASE 
                WHEN found_date IS NULL THEN '无成立日期'
                WHEN found_date >= '2026-01-01' THEN '2026年成立'
                WHEN found_date >= '2025-01-01' THEN '2025年成立'
                WHEN found_date >= '2024-01-01' THEN '2024年成立'
                ELSE '2024年前成立'
            END as bucket,
            COUNT(*) as cnt
        FROM fund_basic b
        WHERE NOT EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = b.ts_code)
          AND b.status = 'I'
        GROUP BY 1
        ORDER BY cnt DESC
    '''))
    for row in result:
        print(f'  {row[0]}: {row[1]:,}只')

    # 4. 正常存续(status=L)但无净值的基金
    print()
    print('=== status=L(正常存续) 但无净值的基金详情 (TOP20) ===')
    result = conn.execute(text('''
        SELECT ts_code, name, fund_type, found_date, management
        FROM fund_basic b
        WHERE NOT EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = b.ts_code)
          AND b.status = 'L'
        ORDER BY found_date DESC NULLS LAST
        LIMIT 20
    '''))
    for row in result:
        print(f'  {row[0]} {row[1]} [{row[2]}] 成立:{row[3]} 管理:{row[4]}')

    count_l = conn.execute(text('''
        SELECT COUNT(*) FROM fund_basic b
        WHERE NOT EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = b.ts_code)
          AND b.status = 'L'
    ''')).scalar()
    print(f'  status=L无净值总计: {count_l:,}只')

    # 5. status=L 的基金按成立日期分布
    print()
    print('=== status=L 无净值基金按成立日期分布 ===')
    result = conn.execute(text('''
        SELECT 
            CASE 
                WHEN found_date IS NULL THEN '无成立日期'
                WHEN found_date >= '2026-01-01' THEN '2026年成立'
                WHEN found_date >= '2025-01-01' THEN '2025年成立'
                WHEN found_date >= '2024-01-01' THEN '2024年成立'
                WHEN found_date >= '2020-01-01' THEN '2020-2023年成立'
                ELSE '2020年前成立'
            END as bucket,
            COUNT(*) as cnt
        FROM fund_basic b
        WHERE NOT EXISTS (SELECT 1 FROM fund_nav n WHERE n.ts_code = b.ts_code)
          AND b.status = 'L'
        GROUP BY 1
        ORDER BY cnt DESC
    '''))
    for row in result:
        print(f'  {row[0]}: {row[1]:,}只')
