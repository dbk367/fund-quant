"""
数据库连接管理模块

负责从环境变量读取 PostgreSQL 连接配置，创建全局 ``SQLAlchemy Engine``
和 ``SessionLocal`` 工厂，供整个项目复用。

环境依赖:
    需在项目根目录的 ``.env`` 文件中配置 ``DATABASE_URL``，格式示例::

        DATABASE_URL=postgresql://user:password@localhost:5432/fund_quant

使用方式:
    直接导入全局引擎（推荐用于一次性查询或批量操作）::

        from src.database.database import engine
        with engine.connect() as conn:
            result = conn.execute(text("SELECT * FROM fund_basic LIMIT 5"))

    或使用会话工厂（推荐用于 ORM 操作或需要事务控制的场景）::

        from src.database.database import SessionLocal
        session = SessionLocal()
        try:
            ...
            session.commit()
        finally:
            session.close()
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("没有在.env文件中找到DATABASE_URL，请检查.env文件")

# 全局数据库引擎（echo=False 关闭 SQL 语句打印，避免日志冗余）
engine = create_engine(DATABASE_URL, echo=False)

# 会话工厂：autocommit=False 要求显式调用 session.commit()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """
    生成器形式的会话依赖函数，适用于 FastAPI 等框架的依赖注入。

    用法示例::

        def some_service(db=Depends(get_db)):
            return db.query(...).all()

    Yields:
        sqlalchemy.orm.Session: 已绑定的数据库会话对象。
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
