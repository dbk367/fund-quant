#!/usr/bin/env python3
"""抽查知名基金的分红情况"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.database.database import engine
from src.data_ingestion.tushare_api import get_pro_api
from sqlalchemy import text
import pandas as pd

def spot_check_fund_div():
    print("=== 抽查知名基金分红情况 ===")
    
    well_known_funds = [
        ('110005.OF', '易方达积极成长混合'),
        ('110022.OF', '易方达消费行业股票'),
        ('110003.OF', '易方达上证50指数A'),
        ('000001.OF', '华夏成长混合'),
        ('000021.OF', '华夏优势增长混合'),
        ('202005.OF', '南方成份精选混合A'),
        ('202017.OF', '南方中证500ETF联接A'),
        ('070002.OF', '嘉实增长混合'),
        ('070006.OF', '嘉实服务增值行业混合'),
        ('050001.OF', '博时价值增长混合'),
        ('050004.OF', '博时精选混合'),
    ]
    
    with engine.connect() as conn:
        pro = get_pro_api()
        
        for ts_code, name in well_known_funds:
            print(f"\n{'='*60}")
            print(f"基金: {name} ({ts_code})")
            print(f"{'='*60}")
            
            db_result = conn.execute(text(f"SELECT * FROM fund_div WHERE ts_code = '{ts_code}' ORDER BY ann_date DESC"))
            db_divs = pd.DataFrame(db_result.fetchall(), columns=db_result.keys())
            
            if not db_divs.empty:
                print(f"DB: {len(db_divs)} 条分红记录")
                for _, row in db_divs.head(3).iterrows():
                    print(f"  {row['ann_date']} | {row['ex_date']} | {row['div_cash']:.4f}")
            else:
                print(f"DB: 无分红记录")
                
            print("\nAPI:")
            try:
                api_divs = pro.fund_div(ts_code=ts_code)
                if api_divs is not None and not api_divs.empty:
                    print(f"API: {len(api_divs)} 条分红记录")
                    for _, row in api_divs.head(3).iterrows():
                        print(f"  {row['ann_date']} | {row['ex_date']} | {row.get('div_cash', 'N/A')}")
                else:
                    print(f"API: 无分红记录")
            except Exception as e:
                print(f"API: 调用失败 - {e}")
    
    print(f"\n{'='*60}")
    print("=== 抽查完成 ===")

if __name__ == '__main__':
    spot_check_fund_div()