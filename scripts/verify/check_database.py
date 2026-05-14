#!/usr/bin/env python3
"""检查数据库状态"""

from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os

def check_database():
    load_dotenv()
    db_url = os.getenv('DATABASE_URL')
    
    print(f"连接到数据库: {db_url}")
    
    try:
        engine = create_engine(db_url)
        
        with engine.connect() as conn:
            # 检查所有表
            result = conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"))
            tables = [row[0] for row in result]
            print(f"\n数据库中的表: {tables}")
            
            # 检查各表记录数
            print("\n各表记录数:")
            for table in tables:
                count = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
                print(f"  {table}: {count:,}")
                
        print("\n✅ 数据库连接正常")
        return True
        
    except Exception as e:
        print(f"\n❌ 数据库连接失败: {e}")
        return False

if __name__ == '__main__':
    check_database()