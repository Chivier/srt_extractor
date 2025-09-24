#!/usr/bin/env python3
"""调试重复内容问题"""

from pathlib import Path

from helpers import PROJECT_ROOT

def analyze_txt_file(file_path):
    """分析TXT文件中的重复行"""
    if not os.path.exists(file_path):
        print(f"文件不存在: {file_path}")
        return

    with open(file_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    print(f"文件总行数: {len(lines)}")

    # 统计重复
    line_counts = {}
    for i, line in enumerate(lines):
        line = line.strip()
        if line:
            if line not in line_counts:
                line_counts[line] = []
            line_counts[line].append(i + 1)

    # 找出重复的行
    duplicates = {line: positions for line, positions in line_counts.items() if len(positions) > 1}

    if duplicates:
        print(f"\n发现 {len(duplicates)} 个重复的句子:")
        for i, (line, positions) in enumerate(list(duplicates.items())[:10]):  # 只显示前10个
            print(f"\n重复 {i+1}: 出现在行 {positions}")
            print(f"内容: {line}")
    else:
        print("没有发现重复的行")

    # 检查连续重复模式
    print("\n检查连续重复模式:")
    consecutive_duplicates = 0
    for i in range(1, len(lines)):
        if lines[i].strip() and lines[i] == lines[i-1]:
            consecutive_duplicates += 1

    print(f"连续重复的行数: {consecutive_duplicates}")

    # 检查奇偶行模式
    odd_even_same = 0
    for i in range(0, len(lines)-1, 2):
        if i+1 < len(lines) and lines[i].strip() and lines[i] == lines[i+1]:
            odd_even_same += 1

    print(f"奇偶行相同的对数: {odd_even_same}")

if __name__ == '__main__':
    # 分析问题文件
    default_file = PROJECT_ROOT / "srt_files" / "IP+原创，百花齐放【2023国创新番导视】.txt"

    print("=" * 50)
    print("TXT文件重复内容分析")
    print("=" * 50)

    analyze_txt_file(str(default_file))
