#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
验证 fund_div 数据完整性 - 检查近百只热门基金的分红数据
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from sqlalchemy import create_engine, text
from database.database import DATABASE_URL
from data_ingestion import tushare_api as ts_api
import pandas as pd
from datetime import datetime

engine = create_engine(DATABASE_URL)

# 近百只热门基金列表（包含各类知名基金）
POPULAR_FUNDS = [
    # 货币基金
    '000198.OF',  # 天弘余额宝货币
    '000700.OF',  # 平安大华日增利货币
    '003474.OF',  # 南方天天利货币A
    '004193.OF',  # 易方达龙宝货币A
    
    # 债券基金
    '110007.OF',  # 易方达稳健收益债券A
    '110017.OF',  # 易方达增强回报债券A
    '110027.OF',  # 易方达安心回报债券A
    '000045.OF',  # 工银产业债债券A
    '000186.OF',  # 华泰柏瑞季季红债券
    '001021.OF',  # 华夏亚债中国指数
    
    # 沪深300指数基金
    '110020.OF',  # 易方达沪深300ETF联接A
    '160706.OF',  # 嘉实沪深300ETF联接A
    '000051.OF',  # 华夏沪深300ETF联接A
    '100038.OF',  # 富国沪深300指数增强A
    '000613.OF',  # 国寿安保沪深300指数
    
    # 中证500指数基金
    '160119.OF',  # 南方中证500ETF联接A
    '000478.OF',  # 建信中证500指数增强A
    '162711.OF',  # 广发中证500ETF联接A
    '002906.OF',  # 南方中证500ETF联接C
    
    # 创业板指数基金
    '110026.OF',  # 易方达创业板ETF联接A
    '160223.OF',  # 国泰创业板指数(LOF)A
    '001592.OF',  # 天弘创业板ETF联接A
    
    # 上证50指数基金
    '001549.OF',  # 天弘上证50指数A
    '110003.OF',  # 易方达上证50指数A
    '530001.OF',  # 建信上证50ETF联接A
    
    # 主动权益基金 - 明星基金经理
    '163406.OF',  # 兴全合润混合(谢治宇)
    '163402.OF',  # 兴全趋势投资混合(董承非)
    '340006.OF',  # 兴全全球视野股票
    '166002.OF',  # 中欧新蓝筹混合A(周蔚文)
    '166006.OF',  # 中欧行业成长混合(LOF)A
    '002621.OF',  # 中欧消费主题股票A
    '110022.OF',  # 易方达消费行业股票(萧楠)
    '110011.OF',  # 易方达中小盘混合(张坤)
    '005827.OF',  # 易方达蓝筹精选混合(张坤)
    '001216.OF',  # 易方达新收益混合A
    '000083.OF',  # 汇添富消费行业混合(胡昕炜)
    '519068.OF',  # 汇添富成长焦点混合
    '260108.OF',  # 景顺长城新兴成长混合(刘彦春)
    '162605.OF',  # 景顺长城鼎益混合(LOF)(刘彦春)
    '260101.OF',  # 景顺长城优选混合
    '000772.OF',  # 景顺长城沪深300指数增强
    '180012.OF',  # 银华富裕主题混合(焦巍)
    '519732.OF',  # 交银施罗德双息平衡混合
    '519697.OF',  # 交银施罗德优势行业灵活配置混合
    '519702.OF',  # 交银施罗德趋势优先混合
    '519736.OF',  # 交银施罗德新成长混合
    '000751.OF',  # 嘉实新兴产业股票
    '070002.OF',  # 嘉实增长混合
    '070010.OF',  # 嘉实主题精选混合
    '000961.OF',  # 天弘中证银行指数A
    '420001.OF',  # 天弘精选混合
    '001630.OF',  # 天弘中证计算机指数A
    '001595.OF',  # 天弘中证银行指数C
    '000854.OF',  # 鹏华医药科技股票
    '160632.OF',  # 鹏华酒指数分级
    '160630.OF',  # 鹏华国防指数分级
    '160637.OF',  # 鹏华房地产分级
    '003834.OF',  # 华夏能源革新股票A
    '000021.OF',  # 华夏优势增长混合
    '002001.OF',  # 华夏回报混合A
    '000031.OF',  # 华夏复兴混合
    '002980.OF',  # 华夏创新前沿股票
    '001071.OF',  # 华安媒体互联网混合A
    '040008.OF',  # 华安策略优选混合A
    '040015.OF',  # 华安动态灵活配置混合A
    '040020.OF',  # 华安升级主题混合
    '001714.OF',  # 工银文体产业股票A(袁芳)
    '001718.OF',  # 工银物流产业股票A
    '000251.OF',  # 工银金融地产混合A
    '000263.OF',  # 工银信息产业混合A
    '001938.OF',  # 中欧时代先锋股票A(周应波)
    '001810.OF',  # 中欧潜力价值灵活配置混合
    '004070.OF',  # 南方天天利货币B
    '202003.OF',  # 南方绩优成长混合A
    '202011.OF',  # 南方优选价值混合A
    '202015.OF',  # 南方开元沪深300ETF联接A
    '000742.OF',  # 国泰新经济灵活配置混合
    '000363.OF',  # 国泰聚信价值优势灵活配置混合A
    '020026.OF',  # 国泰成长优选混合
    '001838.OF',  # 国投瑞银国家安全混合
    '121003.OF',  # 国投瑞银核心企业混合
    '161005.OF',  # 富国天惠成长混合(LOF)A(朱少醒)
    '100022.OF',  # 富国天瑞强势混合
    '100029.OF',  # 富国天成红利混合
    '519674.OF',  # 银河创新成长混合A
    '150005.OF',  # 银河银富货币A
    '519069.OF',  # 汇添富价值精选混合A
    '519180.OF',  # 万家上证180指数
    '519198.OF',  # 万家颐和灵活配置混合
    '001208.OF',  # 诺安低碳经济股票A
    '320007.OF',  # 诺安成长混合(蔡嵩松)
    '001528.OF',  # 诺安先进制造股票
    '001875.OF',  # 前海开源沪港深优势精选混合A(曲扬)
    '002079.OF',  # 前海开源中国稀缺资产混合A
    '001679.OF',  # 前海开源中国成长混合
    '001163.OF',  # 银华中小盘混合
    '000727.OF',  # 融通健康产业灵活配置混合A
    '161606.OF',  # 融通行业景气混合A
    '000828.OF',  # 泰达宏利转型机遇股票A
    '162201.OF',  # 泰达宏利成长混合
    '000628.OF',  # 国投瑞银新兴产业混合(LOF)
    '000471.OF',  # 富国城镇发展股票
    '000083.OF',  # 汇添富消费行业混合
]

def verify_fund_div_completeness():
    """验证 fund_div 数据完整性"""
    print("=" * 80)
    print("验证 fund_div 数据完整性 - 热门基金分红数据检查")
    print("=" * 80)
    print(f"验证时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"验证基金数量: {len(POPULAR_FUNDS)} 只")
    print("-" * 80)
    
    # 获取数据库中这些基金的分红记录
    with engine.connect() as conn:
        placeholders = ','.join([f"'{code}'" for code in POPULAR_FUNDS])
        query = text(f"""
            SELECT ts_code, COUNT(*) as div_count, 
                   MIN(ann_date) as first_div, 
                   MAX(ann_date) as last_div
            FROM fund_div 
            WHERE ts_code IN ({placeholders})
            GROUP BY ts_code
            ORDER BY div_count DESC
        """)
        result = conn.execute(query)
        db_records = {row[0]: {
            'count': row[1],
            'first': row[2],
            'last': row[3]
        } for row in result}
    
    # 从Tushare获取这些基金的分红数据作为对比
    print("\n【1】正在从Tushare获取分红数据作为对比基准...")
    tushare_records = {}
    missing_in_db = []
    
    for i, ts_code in enumerate(POPULAR_FUNDS, 1):
        try:
            df = ts_api.fund_div(ts_code=ts_code)
            if df is not None and not df.empty:
                # 删除空值
                df = df.dropna(subset=['ann_date', 'ex_date'])
                tushare_records[ts_code] = len(df)
            else:
                tushare_records[ts_code] = 0
                
            if i % 20 == 0:
                print(f"  已检查 {i}/{len(POPULAR_FUNDS)} 只基金...")
        except Exception as e:
            print(f"  获取 {ts_code} 失败: {e}")
            tushare_records[ts_code] = -1
    
    print(f"  完成！已从Tushare获取 {len(tushare_records)} 只基金数据")
    
    # 对比分析
    print("\n" + "=" * 80)
    print("【2】数据对比分析")
    print("=" * 80)
    
    complete_funds = []
    partial_funds = []
    missing_funds = []
    error_funds = []
    
    for ts_code in POPULAR_FUNDS:
        db_count = db_records.get(ts_code, {}).get('count', 0)
        ts_count = tushare_records.get(ts_code, -1)
        
        if ts_count == -1:
            error_funds.append(ts_code)
        elif ts_count == 0:
            if db_count == 0:
                complete_funds.append((ts_code, 0, 0))  # 无分红数据，一致
            else:
                partial_funds.append((ts_code, db_count, ts_count, "数据库有多余数据"))
        elif db_count == ts_count:
            complete_funds.append((ts_code, db_count, ts_count))
        elif db_count < ts_count:
            missing_funds.append((ts_code, db_count, ts_count, ts_count - db_count))
        else:
            partial_funds.append((ts_code, db_count, ts_count, "数据库记录多于Tushare"))
    
    # 输出结果
    print(f"\n[OK] 数据完整的基金: {len(complete_funds)} 只")
    print(f"[WARN] 数据缺失的基金: {len(missing_funds)} 只")
    print(f"[QUESTION] 数据异常的基金: {len(partial_funds)} 只")
    print(f"[ERROR] 获取失败的基金: {len(error_funds)} 只")
    
    # 详细报告
    print("\n" + "=" * 80)
    print("【3】详细验证报告")
    print("=" * 80)
    
    if missing_funds:
        print("\n[WARN] 数据缺失的基金（需要补充）:")
        print("-" * 80)
        print(f"{'基金代码':<15} {'数据库':<10} {'Tushare':<10} {'缺失':<10} {'缺失率':<10}")
        print("-" * 80)
        for ts_code, db_count, ts_count, missing in missing_funds[:20]:  # 显示前20个
            missing_pct = (missing / ts_count * 100) if ts_count > 0 else 0
            print(f"{ts_code:<15} {db_count:<10} {ts_count:<10} {missing:<10} {missing_pct:.1f}%")
        if len(missing_funds) > 20:
            print(f"... 还有 {len(missing_funds) - 20} 只基金数据缺失")
    
    if partial_funds:
        print("\n[QUESTION] 数据异常的基金:")
        print("-" * 80)
        for ts_code, db_count, ts_count, reason in partial_funds[:10]:
            print(f"  {ts_code}: 数据库={db_count}, Tushare={ts_count}, 原因: {reason}")
    
    # 数据完整性统计
    print("\n" + "=" * 80)
    print("【4】数据完整性统计")
    print("=" * 80)
    
    total_db_divs = sum([r['count'] for r in db_records.values()])
    total_ts_divs = sum([c for c in tushare_records.values() if c > 0])
    
    print(f"\n数据库中的分红记录总数: {total_db_divs}")
    print(f"Tushare中的分红记录总数: {total_ts_divs}")
    print(f"数据完整率: {(len(complete_funds) / len(POPULAR_FUNDS) * 100):.1f}%")
    
    if total_ts_divs > 0:
        coverage = (total_db_divs / total_ts_divs * 100)
        print(f"数据覆盖率: {coverage:.1f}%")
    
    # 列出分红记录最多的基金
    print("\n" + "=" * 80)
    print("【5】分红记录最多的基金（Top 20）")
    print("=" * 80)
    print(f"{'排名':<6} {'基金代码':<15} {'分红次数':<10} {'首次分红':<12} {'最近分红':<12}")
    print("-" * 80)
    
    sorted_funds = sorted(db_records.items(), key=lambda x: x[1]['count'], reverse=True)
    for i, (ts_code, info) in enumerate(sorted_funds[:20], 1):
        first = info['first'].strftime('%Y-%m-%d') if info['first'] else 'N/A'
        last = info['last'].strftime('%Y-%m-%d') if info['last'] else 'N/A'
        print(f"{i:<6} {ts_code:<15} {info['count']:<10} {first:<12} {last:<12}")
    
    # 无分红记录的基金
    no_div_funds = [code for code in POPULAR_FUNDS if code not in db_records or db_records[code]['count'] == 0]
    if no_div_funds:
        print("\n" + "=" * 80)
        print(f"【6】无分红记录的基金: {len(no_div_funds)} 只")
        print("=" * 80)
        for code in no_div_funds[:20]:
            ts_count = tushare_records.get(code, 0)
            status = "(Tushare也无数据)" if ts_count == 0 else "(Tushare有数据!)"
            print(f"  {code} {status}")
        if len(no_div_funds) > 20:
            print(f"  ... 还有 {len(no_div_funds) - 20} 只")
    
    print("\n" + "=" * 80)
    print("验证完成!")
    print("=" * 80)
    
    return {
        'complete': len(complete_funds),
        'missing': len(missing_funds),
        'partial': len(partial_funds),
        'error': len(error_funds),
        'total': len(POPULAR_FUNDS),
        'db_total_records': total_db_divs,
        'ts_total_records': total_ts_divs
    }

if __name__ == "__main__":
    result = verify_fund_div_completeness()
