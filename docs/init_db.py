"""数据库初始化脚本

从 config.py 读取连接信息，执行 init_sql.sql 创建数据库和表结构。
用法：python docs/init_db.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from config import DB_CONFIG


def main():
    try:
        import pymysql
    except ImportError:
        print("错误: pymysql 未安装，请先执行 pip install -r requirements.txt")
        sys.exit(1)

    sql_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'init_sql.sql')
    with open(sql_path, 'r', encoding='utf-8') as f:
        sql_content = f.read()

    # 连接时不指定 database，因为脚本内包含 CREATE DATABASE
    conn = pymysql.connect(
        host=DB_CONFIG['host'],
        port=DB_CONFIG['port'],
        user=DB_CONFIG['user'],
        password=DB_CONFIG['password'],
        charset=DB_CONFIG['charset'],
    )

    try:
        cursor = conn.cursor()
        for stmt in sql_content.split(';'):
            stmt = stmt.strip()
            if stmt:
                cursor.execute(stmt)
        conn.commit()
        print(f"数据库初始化完成: {DB_CONFIG['database']}")
    finally:
        conn.close()


if __name__ == '__main__':
    main()
