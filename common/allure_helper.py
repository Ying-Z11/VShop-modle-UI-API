"""
Allure 报告辅助工具

提供:
    - 步骤装饰器
    - 数据驱动用例标题
    - 失败快照（API 场景下保存响应快照）
    - 环境信息写入
"""

import os
import json
from pathlib import Path
import allure
from allure import attachment_type

from config.settings import settings
from common.logger import log


def step(title: str):
    """Allure 步骤装饰器。

    用法:
        @step("登录获取 Token")
        def do_login(): ...
    """
    return allure.step(title)


def case_param(case: dict):
    """把数据驱动用例的标题写成 Allure 参数。

    背景：Allure 判定"是不是同一条用例"靠 historyId = md5(fullName + 参数值)。
    同一个测试函数的所有数据行 fullName 完全相同，只有参数值不同才能区分。
    而 allure.dynamic.title() 只改显示标题、ids= 只改 pytest 用例 ID，
    两者都不参与 historyId。

    若某次运行没有记录到 pytest 的 callspec 参数，historyId 会退化成
    md5(fullName)，同一函数的 N 条数据行就全被当成"重试"合并成 1 条
    （表现为 55 个用例的报告只显示 35 条）。显式写入本参数后，
    每条数据行都有唯一的 historyId，报告里就不会再被误合并。
    """
    allure.dynamic.parameter("case_title", case.get("title", ""))


def attach_json(data: dict, name: str = "JSON Data"):
    """将 JSON 数据附加到 Allure 报告。"""
    allure.attach(
        json.dumps(data, ensure_ascii=False, indent=2),
        name=name,
        attachment_type=attachment_type.JSON,
    )


def attach_text(text: str, name: str = "Text"):
    """将文本附加到 Allure 报告。"""
    allure.attach(text, name=name, attachment_type=attachment_type.TEXT)


def save_failure_snapshot(response, test_name: str = "unknown"):
    """API 失败时保存响应快照（代替 UI 截图）。

    Args:
        response: ResponseWrapper 对象
        test_name: 测试用例名称
    """
    snapshot = (
        f"=== 失败快照 ===\n"
        f"Test: {test_name}\n"
        f"Status Code: {response.status_code}\n"
        f"Message: {response.message}\n"
        f"Body: {response.raw_text[:3000]}\n"
    )
    allure.attach(snapshot, name=f"失败快照 - {test_name}", attachment_type=attachment_type.TEXT)
    log.error(snapshot)

#-------------已经在conftest中配置过------
def write_environment_info():
    """写入 Allure 环境信息文件。"""
    results_dir = Path(settings.get("report.allure_results_dir", "reports/allure"))
    results_dir.mkdir(parents=True, exist_ok=True)

    env_info = {
        "环境": settings.env,
        "Base URL": settings.api.base_url,
        "超时(秒)": str(settings.api.timeout),
        "重试次数": str(settings.retry.max_attempts),
        "框架": "VShop API Autotest 1.0.0",
        "Python": os.popen("python --version 2>nul").read().strip(),
    }

    env_file = results_dir / "environment.properties"
    with open(env_file, "w", encoding="utf-8") as f:
        for k, v in env_info.items():
            f.write(f"{k}={v}\n")

    # 写入 categories (失败分类)
    categories = [
        {"name": "断言失败", "matchedStatuses": ["failed"], "flaky": False},
        {"name": "已知问题", "matchedStatuses": ["broken"], "flaky": True},
        {"name": "基础设施错误", "matchedStatuses": ["broken"], "flaky": False},
    ]
    cat_file = results_dir / "categories.json"
    with open(cat_file, "w", encoding="utf-8") as f:
        json.dump(categories, f, ensure_ascii=False, indent=2)

    log.info(f"Allure 环境信息已写入: {env_file}")


