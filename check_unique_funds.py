#!/usr/bin/env python3
"""统计去除份额类型后的实际基金数量"""
import os
os.environ['PYTHONPATH'] = 'd:\\CODE\\Fund\\fund-quant'

from src.database.database import engine
from sqlalchemy import text
import pandas as pd

def check_unique_funds():
    print("=== 去除份额类型后的实际基金数量统计 ===\n")
    
    with engine.connect() as conn:
        # 获取所有基金代码和名称
        result = conn.execute(text("SELECT ts_code, name FROM fund_basic"))
        funds = pd.DataFrame(result.fetchall(), columns=['ts_code', 'name'])
        
        # 分析基金代码规律
        # 通常基金代码格式为：6位数字.OF
        # 最后1-2位数字通常表示份额类型（A类、C类等）
        def get_base_code(ts_code):
            """提取基础基金代码（去除份额类型标识）"""
            code = ts_code[:6]  # 提取6位数字代码
            # 常见的份额类型编码规律：
            # 末尾为 1、01 通常是 A 类
            # 末尾为 2、02 通常是 C 类  
            # 末尾为 3、03 通常是 B 类
            # 末尾为 9、09 通常是 E 类（场内）
            if len(code) == 6:
                # 检查最后一位是否是份额类型标识
                if code[-1] in ['1', '2', '3', '9']:
                    return code[:5]  # 去掉最后一位
                # 检查最后两位是否是份额类型标识
                elif code[-2:] in ['01', '02', '03', '09', '51', '52', '53']:
                    return code[:4]  # 去掉最后两位
            return code
        
        funds['base_code'] = funds['ts_code'].apply(get_base_code)
        
        # 统计
        total_funds = len(funds)
        unique_funds = funds['base_code'].nunique()
        
        print(f"原始基金数量（含份额类型）: {total_funds:,} 只")
        print(f"实际基金数量（去除份额类型）: {unique_funds:,} 只")
        print(f"份额类型平均数量: {total_funds / unique_funds:.2f} 种/基金")
        
        # 统计各份额类型分布
        print("\n份额类型分布（基于基金名称后缀）:")
        def get_share_class(name):
            """从基金名称提取份额类型"""
            name = str(name)
            if 'A' in name and 'C' not in name:
                return 'A类'
            elif 'C' in name:
                return 'C类'
            elif 'B' in name and 'A' not in name and 'C' not in name:
                return 'B类'
            elif 'E' in name:
                return 'E类'
            else:
                return '其他'
        
        funds['share_class'] = funds['name'].apply(get_share_class)
        share_class_counts = funds['share_class'].value_counts()
        for cls, count in share_class_counts.items():
            percentage = count / total_funds * 100
            print(f"   {cls}: {count:,} 只 ({percentage:.2f}%)")
        
        # 统计有多个份额类型的基金
        multi_class = funds.groupby('base_code')['share_class'].nunique()
        funds_with_multi_class = (multi_class > 1).sum()
        print(f"\n有多个份额类型的基金: {funds_with_multi_class:,} 只")
        print(f"只有单一份额类型的基金: {unique_funds - funds_with_multi_class:,} 只")

    print("\n=== 统计完成 ===")

if __name__ == '__main__':
    check_unique_funds()