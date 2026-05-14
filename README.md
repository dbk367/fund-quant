# Fund Quant — 公募基金量化研究数据平台

本项目是一个面向公募基金量化研究的**数据采集、存储与验证基础设施**，基于 **Tushare Pro** 数据源和 **PostgreSQL** 构建，覆盖国内公募基金的净值、分红、持仓、经理、基础信息以及宽基指数行情。

## 项目简介

| 特性 | 说明 |
|------|------|
| **数据源** | Tushare Pro（国内主流金融数据接口） |
| **存储** | PostgreSQL，支持 UPSERT / ON CONFLICT |
| **数据覆盖** | ~2.8 万只公募基金 + 沪深300/中证500/中证1000/国债指数 |
| **更新策略** | 增量更新，自动识别最后日期，避免全量重复拉取 |
| **数据校验** | 入库前自动校验（空值、数值范围、枚举值、去重），拦截脏数据 |
| **调度** | 支持 Windows 任务计划 / Linux cron 定时执行 |

### 数据库表结构

| 表名 | 说明 | 主键 |
|------|------|------|
| `fund_basic` | 基金基础信息（名称、类型、成立日期、管理公司等） | `ts_code` |
| `fund_nav` | 基金净值（单位净值、累计净值、复权净值） | `ts_code, nav_date` |
| `fund_div` | 基金分红（公告日、除息日、分红金额） | `ts_code, ann_date, ex_date` |
| `fund_portfolio` | 基金持仓明细（季报/年报披露的股票持仓） | `ts_code, end_date, symbol` |
| `fund_manager` | 基金经理（姓名、任职起止日期） | `ts_code, name, begin_date` |
| `index_daily` | 指数日线行情（开盘/收盘/涨跌） | `ts_code, trade_date` |

## 环境要求

- Python >= 3.8
- PostgreSQL >= 12
- Tushare Pro Token（需注册 [Tushare](https://tushare.pro) 并获取积分）

## 安装步骤

### 1. 克隆仓库

```bash
git clone <your-repo-url>
cd fund-quant
```

### 2. 创建虚拟环境（推荐）

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# Linux / macOS
source venv/bin/activate
```

### 3. 安装依赖

```bash
pip install -r requirements.txt
```

依赖列表见 `requirements.txt`，主要包括：
- `tushare` — Tushare Pro SDK
- `pandas`, `numpy` — 数据处理
- `SQLAlchemy`, `psycopg2-binary` — ORM 与 PostgreSQL 驱动
- `python-dotenv` — 环境变量管理
- `TA-Lib` — 技术指标（策略层预留）
- `pytest`, `pydantic` — 测试与数据校验

### 4. 创建 PostgreSQL 数据库

```sql
CREATE DATABASE fund_quant WITH ENCODING = 'UTF8';
```

确保数据库用户具有建表和写入权限。

### 5. 配置环境变量

在项目根目录创建 `.env` 文件：

```dotenv
# Tushare Pro Token（从 https://tushare.pro/user/token 获取）
TUSHARE_TOKEN=your_tushare_token_here

# PostgreSQL 连接地址
DATABASE_URL=postgresql://username:password@localhost:5432/fund_quant
```

**注意**：`.env` 文件已加入 `.gitignore`，请勿提交到版本控制。

### 6. 初始化数据库表

运行建表脚本（首次使用必需）：

```bash
python scripts/init_database.py
```

或手动执行 `schema.sql`（如项目中有提供）。

## 运行方式

### 方式一：全量初始化（首次运行）

首次运行建议先全量拉取基金基础信息和历史净值：

```bash
python src/data_ingestion/data_updater.py
```

该脚本会依次执行：
1. `fund_basic` — 全量 UPSERT（~2.8 万只基金）
2. `fund_nav` — 增量更新所有基金净值（2020 年至今）
3. `fund_portfolio` — 增量更新持仓
4. `fund_div` — 增量更新分红
5. `fund_manager` — 增量更新基金经理
6. `index_daily` — 增量更新指数行情

### 方式二：每日增量更新（推荐）

设置定时任务在每日 **22:30** 后运行：

```bash
python scripts/run/incremental_update_nav.py
```

该脚本特性：
- 自动识别每只基金的最后更新日期，仅拉取缺失区间；
- 自动处理 **22:00 业务截止时间**（22:00 前运行则更新到昨天）；
- 采用批量查询（8 只基金/批次），降低 API 调用次数；
- 自动过滤已存在记录，日志输出**实际新增行数**。

#### Windows 定时任务（PowerShell）

```powershell
# 在 PowerShell 中执行
$action = New-ScheduledTaskAction -Execute "python" -Argument "D:\CODE\Fund\fund-quant\scripts\run\incremental_update_nav.py" -WorkingDirectory "D:\CODE\Fund\fund-quant"
$trigger = New-ScheduledTaskTrigger -Daily -At "22:30"
Register-ScheduledTask -TaskName "FundQuant_DailyUpdate" -Action $action -Trigger $trigger
```

#### Linux cron

```bash
30 22 * * * cd /path/to/fund-quant && /path/to/venv/bin/python scripts/run/incremental_update_nav.py >> logs/cron.log 2>&1
```

### 方式三：按需更新单表或部分基金

```python
from src.data_ingestion.data_updater import DataUpdater

updater = DataUpdater()

# 仅更新基金基础信息
updater.update_fund_basic()

# 仅更新指定基金的净值
updater.update_fund_nav(ts_codes=['000001.OF', '000003.OF'])

# 仅更新指数行情
updater.update_index_daily()
```

## 项目结构

```
fund-quant/
├── src/
│   ├── data_ingestion/
│   │   ├── tushare_api.py      # Tushare API 线程安全封装（限速、重试）
│   │   ├── data_updater.py     # 增量更新引擎（DataUpdater 类）
│   │   └── data_validation.py  # 入库前数据校验层
│   └── database/
│       ├── database.py         # SQLAlchemy 引擎与会话管理
│       └── utils.py            # PostgreSQL UPSERT 工具函数
├── scripts/
│   ├── run/                        # 核心执行入口
│   │   ├── incremental_update_nav.py   # 每日增量更新
│   │   ├── run_calc_returns.py         # 全量计算复权净值与收益率
│   │   └── run_calc_factors.py         # 全量计算滚动风险指标
│   ├── verify/                     # 调试、验证与数据检查脚本
│   │   ├── verify_table_by_table.py    # 逐表数据质量核验
│   │   └── ...
│   └── fix/                        # 数据修补脚本
│       └── ...
├── logs/                       # 运行日志（自动轮转，50MB×10）
├── notebooks/                  # Jupyter 研究笔记（预留）
├── .env                        # 环境变量（需手动创建，勿提交）
├── requirements.txt            # Python 依赖
├── pyproject.toml              # 项目配置
└── README.md                   # 本文件
```

## 核心模块说明

### `src/data_ingestion/tushare_api.py`

Tushare Pro API 的线程安全封装层。通过装饰器 `pro_api_method` 统一实现：
- **全局单例** API 实例（双重检查锁定）
- **自动限速**（默认 0.2~0.5 秒/次，可配置）
- **失败重试**（指数退避，默认最多 3 次重试）
- **空值保护**（`None` 结果自动转为空 `DataFrame`）

提供的接口：`fund_basic`, `fund_nav`, `fund_portfolio`, `fund_div`, `fund_manager`, `index_daily`。

### `src/data_ingestion/data_updater.py`

数据增量更新引擎。`DataUpdater` 类提供各表的增量更新方法：
- 自动处理日期格式转换（`YYYYMMDD` → `datetime.date`）
- 内置 **22:00 业务截止时间**逻辑
- 调用 `validate()` 进行入库前数据清洗
- 使用 `ON CONFLICT DO NOTHING/UPDATE` 避免重复

### `src/data_ingestion/data_validation.py`

入库前数据校验层。每张表有独立的校验规则：

| 表 | 校验内容 |
|----|---------|
| `fund_nav` | `unit_nav/accum_nav/adj_nav > 0`；按 `(ts_code, nav_date)` 去重，优先保留 `unit_nav ≠ 0` |
| `fund_div` | `div_cash ∈ [0, 20]`；关键日期非空 |
| `fund_basic` | `status ∈ {'L', 'I', 'D'}`；`ts_code` 非空 |
| `index_daily` | 价格 > 0；`pct_chg ∈ [-30%, +30%]` |
| `fund_portfolio` | 关键字段非空 |
| `fund_manager` | 姓名和任职日期非空 |

### `src/database/utils.py`

PostgreSQL UPSERT 工具函数，作为 `pandas.to_sql(..., method=...)` 的参数使用：
- `insert_on_conflict_nothing` — 冲突忽略（适用于净值、指数等 append-only 表）
- `insert_on_conflict_update` — 冲突更新（适用于 `fund_basic` 全量刷新）

## 数据质量核验

项目内置了逐表深度核验脚本：

```bash
python scripts/verify_table_by_table.py
```

核验维度包括：
- 主键唯一性
- 数值范围合理性
- 日期逻辑自洽性
- 跨表一致性（孤儿记录检测）
- 与 Tushare 原始数据抽样对比

当前数据库已通过全部核验项，数据质量达到研究级标准。

## 常见问题

### Q: Tushare 提示积分不足？
A: `fund_nav` 等接口需要一定积分（通常 120+）。请前往 [Tushare 积分页面](https://tushare.pro/user/token) 完成实名认证和任务获取积分。

### Q: 首次全量更新很慢？
A: 正常。首次需要拉取 ~2.8 万只基金 × 5 年左右的净值历史，预计耗时数小时。建议夜间执行，或使用 `scripts/run/incremental_update_nav.py` 的批量模式提高效率。

### Q: 为什么货币基金 `adj_nav` 很大或为 NULL？
A: Tushare 对货币基金的 `adj_nav` 字段返回的是**万份收益/七日年化**等非标准指标，而非复权净值。这是数据源特性，不影响 `unit_nav` 和 `accum_nav` 的使用。

### Q: 如何清理某条脏数据？
A: 直接执行 SQL DELETE，下次增量更新会自动从 Tushare 重新拉取：

```sql
DELETE FROM fund_nav WHERE ts_code = '003879.OF' AND nav_date = '2022-12-31';
```

## License

MIT
