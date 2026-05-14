from pydantic import BaseModel, Field
from datetime import date
from typing import Optional

class FundBasicSchema(BaseModel):
    ts_code: str = Field(max_length=15)
    name: Optional[str] = Field(None, max_length=100)
    management: Optional[str] = Field(None, max_length=100)
    custodian: Optional[str] = Field(None, max_length=100)
    fund_type: Optional[str] = Field(None, max_length=50)
    type_: Optional[str] = Field(None, alias='type', max_length=50)
    invest_type: Optional[str] = Field(None, max_length=50)
    market: Optional[str] = Field(None, max_length=10)
    found_date: Optional[date] = None
    due_date: Optional[date] = None
    list_date: Optional[date] = None
    issue_date: Optional[date] = None
    delist_date: Optional[date] = None
    status: Optional[str] = Field(None, max_length=10)
    benchmark: Optional[str] = None
    m_fee: Optional[float] = None
    c_fee: Optional[float] = None
    min_amount: Optional[float] = None
    issue_amount: Optional[float] = None
    duration_year: Optional[float] = None
    p_value: Optional[float] = None
    exp_return: Optional[float] = None
    trustee: Optional[str] = Field(None, max_length=100)
    purc_startdate: Optional[date] = None
    redm_startdate: Optional[date] = None

    class Config:
        orm_mode = True
        anystr_strip_whitespace = True
