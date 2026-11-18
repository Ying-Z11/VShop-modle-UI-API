#!/usr/bin/env python
"""
VShop-AutoTest 一键执行入口
mock启动
python -m uvicorn mock_server.app:app --host 127.0.0.1 --port 8000
用法:
    python run.py                  # 默认：全量接口 + Web 测试
    python run.py --level smoke    # 仅冒烟测试（提测必跑）
    python run.py --level p0       # P0 核心功能
    python run.py --level all      # 全量测试
    python run.py --api            # 仅接口测试
    python run.py --api --html     # 仅接口测试+生成报告
    python run.py --web            # 仅 Web 测试
    python run.py --html           # 生成 Allure HTML 报告
    直接命令生成
    allure generate ./reports/allure -o./reports/html --clean
    python run.py --clean          # 清理历史报告后执行

环境变量:
    TEST_ENV=dev     # 开发环境（默认）
    TEST_ENV=test    # 测试环境
    TEST_ENV=prod    # 生产环境
"""

import sys
import os
import argparse
import subprocess
from pathlib import Path

# 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parent
os.chdir(PROJECT_ROOT)

# 确保可导入
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def parse_args():
    parser = argparse.ArgumentParser(
        description="VShop-AutoTest 自动化测试执行器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--level",
        choices=["smoke", "p0", "p1", "p2", "all"],
        default="all",
        help="测试级别 (default: all)",
    )
    parser.add_argument("--api", action="store_true", help="仅接口测试")
    parser.add_argument("--web", action="store_true", help="仅 Web 测试")
    parser.add_argument("--html", action="store_true", help="执行后生成 Allure HTML 报告")
    parser.add_argument("--clean", action="store_true", help="清理历史报告后执行")
    parser.add_argument("--headless", action="store_true", default=True, help="无头模式（默认）")
    return parser.parse_args()


def clean_reports():
    """清理历史测试报告"""
    import shutil
    for d in ["reports/allure", "reports/screenshots", "logs"]:
        path = PROJECT_ROOT / d
        if path.exists():
            for item in path.iterdir():
                if item.name == ".gitkeep":
                    continue
                if item.is_file():
                    item.unlink()
                elif item.is_dir():
                    shutil.rmtree(item)
    print("[clean] 历史报告已清理")


def build_pytest_args(args) -> list:
    """构建 pytest 命令行参数"""
    pytest_args = [
        "-v",
        "--tb=short",
        f"--alluredir=reports/allure",
    ]

    # 测试路径
    if args.api:
        pytest_args.append("testcases/api/")
    elif args.web:
        pytest_args.append("testcases/web/")
    else:
        pytest_args.extend(["testcases/api/", "testcases/web/"])

    # 测试级别
    if args.level != "all":
        pytest_args.extend(["-m", args.level])

    return pytest_args


def generate_allure_report():
    """生成 Allure HTML 报告"""
    allure_result = PROJECT_ROOT / "reports/allure"
    allure_report = PROJECT_ROOT / "reports/html"

    # 检查是否有测试结果
    json_files = list(allure_result.glob("*-result.json"))
    if not json_files:
        print("[allure] 无测试结果，跳过报告生成")
        return

    allure_report.mkdir(parents=True, exist_ok=True)

    # 尝试使用 allure 命令行生成报告
    cmd = f"allure generate {allure_result} -o {allure_report} --clean"

    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)

    if result.returncode == 0:
        print(f"[allure] 报告已生成: {allure_report}/index.html")
        print(f"[allure] 打开报告: allure open {allure_report}")
    else:
        print(f"[allure] 报告生成失败。请确认已安装 Allure CLI。")
        print(f"         安装方法: scoop install allure  或  brew install allure")


def print_summary(exit_code: int, args):
    """打印执行摘要"""
    print()
    print("=" * 60)
    if exit_code == 0:
        print("  ✅ 全部测试通过")
    else:
        print(f"  ❌ 存在失败用例 (exit code: {exit_code})")

    env = os.environ.get("TEST_ENV", "dev")
    print(f"  环境: {env}  |  级别: {args.level}")
    print(f"  Allure 数据: reports/allure/")
    print(f"  截图目录:    reports/screenshots/")
    print(f"  日志文件:    logs/test_run.log")
    print("=" * 60)


def main():
    args = parse_args()

    # 清理
    if args.clean:
        clean_reports()

    # 构建参数
    pytest_args = build_pytest_args(args)

    print(f"[run] pytest {' '.join(pytest_args)}")
    print(f"[run] 环境: {os.environ.get('TEST_ENV', 'dev')}")
    print()

    # 执行 pytest
    result = subprocess.run(
        [sys.executable, "-m", "pytest"] + pytest_args,
        cwd=PROJECT_ROOT,
    )

    # 生成报告    #  --html存在时 时 生成测试报告
    if args.html:
        generate_allure_report()

    # 摘要
    print_summary(result.returncode, args)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
