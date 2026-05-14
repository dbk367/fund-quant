import sys
import os

# 将项目根目录添加到Python的模块搜索路径中
# 这样做可以确保无论从哪里运行脚本，都能正确找到模块
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, project_root)

from src.database.database import engine
from src.database.models import Base

def init_db(drop_existing=False):
    """
    初始化数据库，根据models.py中的定义创建所有表。
    
    Args:
        drop_existing: 是否先删除已存在的表
    """
    print("正在初始化数据库，创建表格...")
    try:
        if drop_existing:
            print("删除已存在的表...")
            Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        print("数据库表格创建成功！")
    except Exception as e:
        print(f"数据库初始化失败: {e}")

if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='初始化数据库表结构')
    parser.add_argument(
        '--drop',
        action='store_true',
        help='是否先删除已存在的表（危险操作！）'
    )
    args = parser.parse_args()

    drop_existing = False
    if args.drop:
        confirm = input("⚠️  警告：即将删除所有现有表并重建，现有数据将全部丢失！\n"
                        "   请输入 'yes' 确认继续: ")
        if confirm.strip().lower() == 'yes':
            drop_existing = True
        else:
            print("已取消操作")
            exit(0)

    init_db(drop_existing=drop_existing)
