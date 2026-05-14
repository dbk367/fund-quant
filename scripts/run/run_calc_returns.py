"""
全量计算基金复权净值和日收益率，结果写入 fund_return 表。

用法:
    python scripts/run/run_calc_returns.py

可选参数（通过修改代码中的 BATCH_SIZE 和 FUND_TYPE_FILTER 调整）:
    BATCH_SIZE: 每批处理的基金数量，默认 500
    FUND_TYPE_FILTER: 指定基金类型过滤，如 '混合型'，None 表示全部非货币基金
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import logging
from src.analytics.adjustment import calc_adjusted_returns

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

if __name__ == '__main__':
    # 默认处理全部非货币基金（排除货币市场型，因其 adj_nav 数据来源不标准）
    # 如需处理特定类型，可传入 fund_type_filter='混合型'
    calc_adjusted_returns(batch_size=500, fund_type_filter=None)
