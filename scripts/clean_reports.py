#!/usr/bin/env python
"""
清理历史测试报告和日志

独立维护的清理脚本（不属于 utils/），定位：日常跑测试前手动执行一次，
把上一轮的产物（Allure 报告、失败截图、日志）清掉，避免新旧结果混在一起。

用法:
    python scripts/clean_reports.py

注意事项:
- 只清空这些目录的"内容"，保留目录本身（见 clean() 中的 .gitkeep 保护），
  因为 CI 或 IDE 可能依赖目录存在；
- .pytest_cache 是目录不是文件，放FILES_TO_CLEAN统一整个删掉再由
  pytest 下次运行时自动重建。
"""

import shutil
from pathlib import Path

# __file__ 是 scripts/clean_reports.py，parent.parent 即项目根目录；
# resolve() 展开符号链接并转绝对路径，保证从任何工作目录执行都能定位正确
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 需要清空内容（但保留目录本身）的目录，路径相对项目根
DIRS_TO_CLEAN = [
    "reports/allure",      # Allure 结果/报告
    "reports/screenshots", # 用例失败截图
    "logs",                # 运行日志
]

# 需要整体删除（不保留目录）的路径
FILES_TO_CLEAN = [
    ".pytest_cache",  # pytest 缓存目录，删掉后下次运行自动重建
]


def clean():
    """执行清理：先清空 DIRS_TO_CLEAN 的内容，再整体删除 FILES_TO_CLEAN 中的路径"""
    for dir_name in DIRS_TO_CLEAN:
        path = PROJECT_ROOT / dir_name    # Path 的 / 运算符做路径拼接
        if path.exists():
            for item in path.iterdir():   # 遍历目录下每个文件/子目录
                if item.name == ".gitkeep":
                    continue              # 跳过占位文件：保留它，目录才不会在 git 中"消失"
                try:
                    if item.is_file():
                        item.unlink()          # 删除单个文件
                    elif item.is_dir():
                        shutil.rmtree(item)    # 删除整个子目录（含其中所有内容）
                except Exception as e:
                    # 单个文件删失败（如被占用）不应中断整个清理，记录后继续
                    print(f"  ⚠ 删除失败: {item} ({e})")
            print(f"  ✅ 已清理: {dir_name}")

    for dir_name in FILES_TO_CLEAN:
        path = PROJECT_ROOT / dir_name
        if path.exists():
            shutil.rmtree(path)          # 整个目录连同内容一起删除
            print(f"  ✅ 已清理: {dir_name}")

    print("\n清理完成。")


if __name__ == "__main__":
    # 直接执行本文件时清理；被 import 时不自动执行（方便其他脚本复用 clean()）
    clean()
