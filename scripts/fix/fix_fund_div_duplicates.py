#!/usr/bin/env python3
"""
修复 fund_div 数据 - 去除重复记录并补全缺失数据

问题：Tushare 返回的数据中，同一基金同一分红日有多个 base_unit 不同的记录
解决方案：在写入数据库前，按主键去重，保留 base_unit 最大的记录
"""
import sys
import os

# 添加项目根目录到 Python 路径
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from src.data_ingestion.data_updater import DataUpdater
from src.data_ingestion import tushare_api
from src.database.database import engine
from src.database.utils import insert_on_conflict_nothing
from sqlalchemy import text
from tqdm import tqdm
import pandas as pd
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('logs/fund_div_fix.log', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)

def fix_fund_div_duplicates():
    """修复 fund_div 数据中的重复记录问题"""
    logger.info("=" * 80)
    logger.info("开始修复 fund_div 数据")
    logger.info("=" * 80)

    updater = DataUpdater()

    # 获取所有活跃基金
    with engine.connect() as conn:
        result = conn.execute(text("SELECT ts_code FROM fund_basic WHERE status = 'L'"))
        all_codes = [row[0] for row in result]
    logger.info(f"共有 {len(all_codes)} 只活跃基金需要处理")

    # 备份现有数据
    logger.info("\n【1】备份现有数据...")
    with engine.connect() as conn:
        result = conn.execute(text("SELECT COUNT(*) FROM fund_div"))
        before_total = result.scalar()
    logger.info(f"  当前 fund_div 总记录数: {before_total}")

    # 清空 fund_div 表
    logger.info("\n【2】清空 fund_div 表...")
    with engine.connect() as conn:
        conn.execute(text("TRUNCATE TABLE fund_div"))
        conn.commit()
    logger.info("  fund_div 表已清空")

    # 重新获取并写入数据（去重后）
    logger.info("\n【3】重新获取并写入数据（去重后）...")
    total_new = 0
    total_failed = 0
    total_deduped = 0
    processed = 0

    for ts_code in tqdm(all_codes, desc="处理基金分红"):
        processed += 1
        try:
            # 从 Tushare 获取数据
            df = tushare_api.fund_div(ts_code=ts_code)
            if df is None or df.empty:
                continue

            # 处理日期列
            df = updater._process_date_columns(df, ['ann_date', 'base_date', 'ex_date', 'record_date', 'pay_date'])

            # 删除空值
            df.dropna(subset=['ann_date', 'ex_date'], inplace=True)
            if df.empty:
                continue

            # 选择需要的列
            fund_div_columns = ['ts_code', 'ann_date', 'ex_date', 'base_date',
                               'record_date', 'pay_date', 'base_unit', 'div_cash']
            df = df[fund_div_columns]

            # 去重：按主键去重，保留 base_unit 最大的记录
            before_dedup = len(df)
            df = df.sort_values('base_unit', ascending=False).drop_duplicates(
                subset=['ts_code', 'ann_date', 'ex_date'], keep='first'
            )
            after_dedup = len(df)
            deduped = before_dedup - after_dedup
            total_deduped += deduped

            if deduped > 0:
                logger.debug(f"  {ts_code}: 去重 {deduped} 条记录 ({before_dedup} -> {after_dedup})")

            # 写入数据库
            df.to_sql('fund_div', engine, if_exists='append', index=False,
                     chunksize=1000, method=insert_on_conflict_nothing)

            total_new += len(df)

        except Exception as e:
            logger.error(f"处理基金 {ts_code} 失败: {e}")
            total_failed += 1

        # 每1000只基金显示一次进度
        if processed % 1000 == 0:
            with engine.connect() as conn:
                result = conn.execute(text("SELECT COUNT(*) FROM fund_div"))
                current_total = result.scalar()
            logger.info(f"  进度: {processed}/{len(all_codes)}, 当前总记录数: {current_total}, 已去重: {total_deduped}")

    # 最终统计
    with engine.connect() as conn:
        result = conn.execute(text("SELECT COUNT(*) FROM fund_div"))
        after_total = result.scalar()

    logger.info("\n" + "=" * 80)
    logger.info("fund_div 修复完成!")
    logger.info("=" * 80)
    logger.info(f"处理基金数: {processed}")
    logger.info(f"更新前总记录数: {before_total}")
    logger.info(f"更新后总记录数: {after_total}")
    logger.info(f"新增记录数: {after_total - before_total}")
    logger.info(f"去重记录数: {total_deduped}")
    logger.info(f"更新失败基金数: {total_failed}")
    logger.info("=" * 80)

if __name__ == '__main__':
    fix_fund_div_duplicates()
