from sqlalchemy import Column, String, Date, Float, Numeric, Text, Index, ForeignKey, Integer
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.dialects.postgresql import VARCHAR, DATE, FLOAT, JSONB, INTEGER

Base = declarative_base()

class FundBasic(Base):
    __tablename__ = 'fund_basic'

    ts_code = Column(VARCHAR(15), primary_key=True, comment='基金代码')
    name = Column(VARCHAR(100), comment='简称')
    management = Column(VARCHAR(100), comment='管理人')
    custodian = Column(VARCHAR(100), comment='托管人')
    fund_type = Column(VARCHAR(50), comment='投资类型(如混合型)')
    type_ = Column('type', VARCHAR(50), comment='运作方式(如契约型开放式)')
    invest_type = Column(VARCHAR(50), comment='投资风格(如被动指数型)')
    market = Column(VARCHAR(10), comment='E场内 O场外')
    found_date = Column(DATE, comment='成立日期')
    due_date = Column(DATE, comment='到期日期')
    list_date = Column(DATE, comment='上市时间')
    issue_date = Column(DATE, comment='发行日期')
    delist_date = Column(DATE, comment='退市日期')
    status = Column(VARCHAR(10), comment='存续状态')
    benchmark = Column(Text, comment='业绩比较基准')
    m_fee = Column(FLOAT, comment='管理费')
    c_fee = Column(FLOAT, comment='托管费')
    min_amount = Column(FLOAT, comment='最低申购份额')
    issue_amount = Column(FLOAT, comment='发行份额(亿份)')
    duration_year = Column(FLOAT, comment='存续期限(年)')
    p_value = Column(FLOAT, comment='面值')
    exp_return = Column(FLOAT, comment='预期收益率')
    trustee = Column(VARCHAR(100), comment='受托人')
    purc_startdate = Column(DATE, comment='申购起始日')
    redm_startdate = Column(DATE, comment='赎回起始日')
    extra_info = Column(JSONB, comment='扩展信息/自定义标签(JSON格式)')

    # ORM relationships
    navs = relationship("FundNav", back_populates="basic_info")
    portfolios = relationship("FundPortfolio", back_populates="basic_info")
    managers = relationship("FundManager", back_populates="basic_info")
    dividends = relationship("FundDiv", back_populates="basic_info")
    factors = relationship("FundFactor", back_populates="basic_info")
    returns = relationship("FundReturn", back_populates="basic_info")
    shares = relationship("FundShare", back_populates="basic_info")
    holders = relationship("FundHolder", back_populates="basic_info")

class FundNav(Base):
    __tablename__ = 'fund_nav'

    ts_code = Column(VARCHAR(15), ForeignKey('fund_basic.ts_code'), primary_key=True)
    nav_date = Column(DATE, primary_key=True)
    ann_date = Column(DATE, comment='公告日期')
    unit_nav = Column(FLOAT, comment='单位净值')
    accum_nav = Column(FLOAT, comment='累计净值')
    accum_div = Column(FLOAT, comment='累计分红')
    adj_nav = Column(FLOAT, comment='复权净值')
    net_asset = Column(FLOAT, comment='资产净值(元/万元)')
    total_netasset = Column(FLOAT, comment='份额规模(份/万份)')
    update_flag = Column(VARCHAR(10), comment='更新标志')

    __table_args__ = (Index('ix_fund_nav_date', 'nav_date'),)
    basic_info = relationship("FundBasic", back_populates="navs")

class FundPortfolio(Base):
    __tablename__ = 'fund_portfolio'

    ts_code = Column(VARCHAR(15), ForeignKey('fund_basic.ts_code'), primary_key=True)
    end_date = Column(DATE, primary_key=True)
    symbol = Column(VARCHAR(20), primary_key=True)
    name = Column(VARCHAR(50), comment='股票名称')
    ann_date = Column(DATE, comment='公告日期')
    mkv = Column(FLOAT, comment='持有股票市值')
    amount = Column(FLOAT, comment='持有数量(股/张)')
    stk_mkv_ratio = Column(FLOAT, comment='占股票市值比')
    stk_float_ratio = Column(FLOAT, comment='占流通股本比例')

    __table_args__ = (Index('ix_fund_port_end_date', 'end_date'),)
    basic_info = relationship("FundBasic", back_populates="portfolios")

class FundManager(Base):
    __tablename__ = 'fund_manager'

    ts_code = Column(VARCHAR(15), ForeignKey('fund_basic.ts_code'), primary_key=True)
    name = Column(VARCHAR(100), primary_key=True)
    begin_date = Column(DATE, primary_key=True)
    ann_date = Column(DATE, comment='公告日期')
    gender = Column(VARCHAR(10))
    birth_year = Column(VARCHAR(20))
    edu = Column(VARCHAR(50))
    nationality = Column(VARCHAR(50))
    end_date = Column(DATE, comment='结束管理日期')
    resume = Column(Text, comment='个人简介')

    basic_info = relationship("FundBasic", back_populates="managers")

class FundDiv(Base):
    __tablename__ = 'fund_div'

    ts_code = Column(VARCHAR(15), ForeignKey('fund_basic.ts_code'), primary_key=True)
    ann_date = Column(DATE, primary_key=True)
    ex_date = Column(DATE, primary_key=True)
    base_date = Column(DATE, nullable=True, comment='收益分配基准日')
    record_date = Column(DATE, nullable=True, comment='权益登记日')
    pay_date = Column(DATE, nullable=True, comment='派息日')
    base_unit = Column(FLOAT, comment='分红基准份额')
    div_cash = Column(FLOAT, comment='分红金额')

    basic_info = relationship("FundBasic", back_populates="dividends")

class FundFactor(Base):
    """量化衍生因子表 — 短/中/长期风险收益指标"""
    __tablename__ = 'fund_factor'

    ts_code = Column(VARCHAR(15), ForeignKey('fund_basic.ts_code'), primary_key=True)
    calc_date = Column(DATE, primary_key=True, comment='计算日期')

    # 短期（1M / 3M / 6M / 90D）
    momentum_20d = Column(FLOAT, comment='近20日动量(=ret_1m)')
    volatility_90d = Column(FLOAT, comment='近90日年化波动率')
    max_drawdown_1y = Column(FLOAT, comment='近1年最大回撤')
    sharpe_ratio = Column(FLOAT, comment='90D夏普比率(momentum_20d年化/volatility_90d)')
    ret_1m = Column(FLOAT, comment='近1月收益率(20交易日)')
    ret_3m = Column(FLOAT, comment='近3月收益率(60交易日)')
    ret_6m = Column(FLOAT, comment='近6月收益率(125交易日)')

    # 中期（1Y）
    ret_1y = Column(FLOAT, comment='近1年收益率(252交易日)')
    volatility_1y = Column(FLOAT, comment='近1年年化波动率')
    sharpe_1y = Column(FLOAT, comment='1Y夏普比率(含无风险利率)')
    calmar_1y = Column(FLOAT, comment='1Y Calmar比率(ret_1y/max_drawdown_1y)')

    # 长期（3Y）
    ret_3y = Column(FLOAT, comment='近3年年化收益率(CAGR,756交易日)')
    volatility_3y = Column(FLOAT, comment='近3年年化波动率')
    max_drawdown_3y = Column(FLOAT, comment='近3年最大回撤')
    sharpe_3y = Column(FLOAT, comment='3Y夏普比率(含无风险利率)')
    calmar_3y = Column(FLOAT, comment='3Y Calmar比率(ret_3y/max_drawdown_3y)')
    trading_days_3y = Column(INTEGER, comment='近3年有效交易日数')

    __table_args__ = (Index('ix_fund_factor_date', 'calc_date'),)
    basic_info = relationship("FundBasic", back_populates="factors")

class FundReturn(Base):
    """复权净值与日收益率表"""
    __tablename__ = 'fund_return'

    ts_code = Column(VARCHAR(15), ForeignKey('fund_basic.ts_code'), primary_key=True)
    nav_date = Column(DATE, primary_key=True, comment='净值日期')
    unit_nav = Column(Numeric(12, 6), comment='单位净值')
    accum_nav = Column(Numeric(12, 6), comment='累计净值')
    adj_factor = Column(Numeric(24, 12), default=1.0, comment='复权因子')
    adj_nav_calc = Column(Numeric(16, 8), comment='计算复权净值')
    daily_return = Column(Numeric(12, 8), comment='日收益率')

    basic_info = relationship("FundBasic", back_populates="returns")

class IndexDaily(Base):
    """宽基指数/行业指数日线行情表"""
    __tablename__ = 'index_daily'

    ts_code = Column(VARCHAR(15), primary_key=True, comment='指数代码(如000300.SH)')
    trade_date = Column(DATE, primary_key=True, comment='交易日期')
    open_ = Column('open', FLOAT, comment='开盘点位')
    high_ = Column('high', FLOAT, comment='最高点位')
    low_ = Column('low', FLOAT, comment='最低点位')
    close_ = Column('close', FLOAT, comment='收盘点位')
    pre_close = Column(FLOAT, comment='昨日收盘点位')
    change = Column(FLOAT, comment='涨跌额')
    pct_chg = Column(FLOAT, comment='涨跌幅')
    vol = Column(FLOAT, comment='成交量')
    amount = Column(FLOAT, comment='成交额')

    __table_args__ = (Index('ix_index_daily_date', 'trade_date'),)


class FundShare(Base):
    """基金份额/规模表（Tushare fund_share 接口）"""
    __tablename__ = 'fund_share'

    ts_code = Column(VARCHAR(15), ForeignKey('fund_basic.ts_code'), primary_key=True)
    trade_date = Column(DATE, primary_key=True, comment='交易日期')
    fund_type = Column(VARCHAR(50), comment='基金类型')
    market = Column(VARCHAR(10), comment='市场(E场内/O场外)')
    fd_share = Column(FLOAT, comment='总份额(万份)')

    __table_args__ = (Index('ix_fund_share_date', 'trade_date'),)
    basic_info = relationship("FundBasic", back_populates="shares")


class FundHolder(Base):
    """基金持有人结构表（Tushare fund_holder 接口，需高积分权限）"""
    __tablename__ = 'fund_holder'

    ts_code = Column(VARCHAR(15), ForeignKey('fund_basic.ts_code'), primary_key=True)
    ann_date = Column(DATE, primary_key=True, comment='公告日期')
    end_date = Column(DATE, comment='报告期截止日期')
    holder_nums = Column(INTEGER, comment='持有人户数')
    hold_avg_vol = Column(FLOAT, comment='户均持有份额(万份)')
    hold_amount = Column(FLOAT, comment='机构持有份额(万份)')
    hold_ratio = Column(FLOAT, comment='机构持有占总份额比例(%)')
    ind_hold_amount = Column(FLOAT, comment='个人持有份额(万份)')
    ind_hold_ratio = Column(FLOAT, comment='个人持有占总份额比例(%)')
    ins_hold_amount = Column(FLOAT, comment='内部持有人持有份额(万份)')
    ins_hold_ratio = Column(FLOAT, comment='内部持有人占总份额比例(%)')

    __table_args__ = (Index('ix_fund_holder_date', 'ann_date'),)
    basic_info = relationship("FundBasic", back_populates="holders")
