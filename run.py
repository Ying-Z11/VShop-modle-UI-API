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
    python run.py --notify         # 运行后发送通知
    python run.py --notify-only    # 不执行用例，仅按现有 Allure 结果发送通知（CI 失败通知用）
    python run.py --notify --report-url https://xxx   # 通知里带上 Allure HTML 地址
    python run.py --api --html --notify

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
from common.logger import log
import time
from notifications.notifier_factory import NotifierFactory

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
    #新增通知功能
    parser.add_argument("--notify", action="store_true", help="测试后发送通知")
    parser.add_argument(
        "--notify-only",
        action="store_true",
        help="不执行用例，仅按现有 Allure 结果发送通知（CI 里失败后单独发通知用）",
    )
    parser.add_argument(
        "--report-url",
        default=os.getenv("ALLURE_REPORT_URL", ""),
        help="Allure HTML 报告地址（CI 传 GitHub Pages 地址；也可用环境变量 ALLURE_REPORT_URL）",
    )
    #环境选择
    parser.add_argument("--env", default="dev", choices=["dev", "test", "prod"], help="测试环境")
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


def generate_allure_report() -> bool:
    """生成 Allure HTML 报告，返回是否生成成功"""
    allure_result = PROJECT_ROOT / "reports/allure"
    allure_report = PROJECT_ROOT / "reports/html"

    # 检查是否有测试结果
    json_files = list(allure_result.glob("*-result.json"))
    if not json_files:
        print("[allure] 无测试结果，跳过报告生成")
        return False

    allure_report.mkdir(parents=True, exist_ok=True)

    # 尝试使用 allure 命令行生成报告
    cmd = f"allure generate {allure_result} -o {allure_report} --clean"

    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)

    if result.returncode == 0:
        print(f"[allure] 报告已生成: {allure_report}/index.html")
        print(f"[allure] 打开报告: allure open {allure_report}")
        return True
    else:
        print(f"[allure] 报告生成失败。请确认已安装 Allure CLI。")
        print(f"         安装方法: scoop install allure  或  brew install allure")
        return False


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

#------------------通知-------------------
def collect_allure_stats(results_dir: Path, duration: float, env: str) -> dict:
    """从 Allure 结果目录统计用例数，要求 total 与 pytest 收集数一致。

    两个坑必须处理，否则统计会虚高：

    1. 只认 *-result.json。
       目录里同时有 *-container.json（fixture 的 before/after 容器），
       它的内容是 {uuid, befores, afters, start, stop}，根本没 status 字段。
       原来 glob("*.json") 把它也算成一条用例，于是 160 = 58 result + 102 container。

    2. 按 historyId 去重。
       pytest.ini 开了 --reruns 2，失败的用例会重跑，Allure 每次尝试都写一份
       *-result.json（失败重试 3 次 → 3 个文件）。实测一次 56 条用例的运行
       产出 58 个 result（1 条用例失败重试 3 次），不去重就会多算。
       去重键不能用 fullName：参数化用例的 fullName 相同，靠
       case_param() 写入 allure.dynamic.parameter("case_title", ...) 才能区分，
       反映到结果里就是 historyId 唯一。
    """
    import json

    stats = {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "errors": 0, "duration": duration, "env": env}
    if not results_dir.exists():
        return stats

    # historyId -> 该用例的结果；同一用例多次重试时保留 stop 最大（最后一次）的那份
    latest = {}
    for f in results_dir.glob("*-result.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue      # 写了一半/损坏的文件跳过，不影响整体统计
        key = data.get("historyId") or data.get("fullName") or f.stem
        prev = latest.get(key)
        if prev is None or data.get("stop", 0) >= prev.get("stop", 0):
            latest[key] = data

    for data in latest.values():
        stats["total"] += 1
        status = data.get("status", "")
        if status == "passed":
            stats["passed"] += 1
        elif status == "failed":
            stats["failed"] += 1
        elif status == "broken":
            stats["errors"] += 1
        else:
            # skipped / unknown 都归入跳过：Allure 里 unknown 表示状态未上报，
            # 归到 skipped 才能保证 passed+failed+skipped+errors == total
            stats["skipped"] += 1
    return stats


def send_notification(env: str, duration: float, report_url: str = ""):
    """发送测试结果通知。

    report_url: Allure HTML 报告地址，会一并写进钉钉/飞书消息。
    """
    log.info("开始发送测试通知...")

    results_dir = PROJECT_ROOT / "reports" / "allure"
    stats = collect_allure_stats(results_dir, duration, env)

    # 报告地址优先级：显式传入（CI 的 Pages 地址）> 本地已生成的 HTML 文件
    # CI 里若没拿到 Pages 地址，本地的 file:// 链接对其他人没意义，直接不带
    if not report_url and os.environ.get("GITHUB_ACTIONS") != "true":
        html_index = PROJECT_ROOT / "reports" / "html" / "index.html"
        if html_index.exists():
            report_url = html_index.as_uri()
    stats["report_url"] = report_url

    sent = NotifierFactory.notify_all(stats)
    if sent:
        log.info(f"通知已发送: {', '.join(sent)}")
    else:
        log.info("无通知渠道可用（未配置 Webhook 或通知未启用）")

def main():
    args = parse_args()

    # 只发通知：不跑用例，直接按现有 Allure 结果发送（CI 失败后单独调用）
    if args.notify_only:
        send_notification(args.env, 0.0, args.report_url)
        return

    # 清理
    if args.clean:
        clean_reports()

    # 构建参数
    pytest_args = build_pytest_args(args)

    print(f"[run] pytest {' '.join(pytest_args)}")
    print(f"[run] 环境: {os.environ.get('TEST_ENV', 'dev')}")
    print()
    start_time = time.time()
    # 执行 pytest
    result = subprocess.run(
        [sys.executable, "-m", "pytest"] + pytest_args,
        cwd=PROJECT_ROOT,
    )
    duration = time.time() - start_time
    # 生成报告    #  --html存在时 时 生成测试报告
    if args.html:
        generate_allure_report()
    if args.notify:
        send_notification(args.env, duration, args.report_url)
    # 摘要

    print_summary(result.returncode, args)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
