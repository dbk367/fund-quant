#!/usr/bin/env python3
"""查看日志文件"""
import sys

def view_log(lines=50):
    with open('logs/data_updater.log', 'r', encoding='utf-8') as f:
        content = f.readlines()
    
    print(f"日志文件共 {len(content)} 行")
    print(f"显示最后 {lines} 行:\n")
    
    for line in content[-lines:]:
        print(line, end='')

if __name__ == '__main__':
    lines = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    view_log(lines)