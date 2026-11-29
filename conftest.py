"""根级 pytest 配置：路径注入、日志初始化与测试报告 Hook

本文件是 pytest 的全局插件文件，pytest 启动时会自动加载项目根目录下的 conftest.py，
无需任何 import。它承担以下四项职责：

1. 把项目根目录加入 sys.path，保证测试文件中 `from config.settings import ...`、
   `from common.http_client import ...` 等绝对导入在任意工作目录下都能生效；
2. 在 pytest_configure 阶段初始化日志系统（common/logger.py），使所有用例运行前
   日志已按 config/<env>.yaml 中的 log.* 配置就绪；
3. 通过 collection hook 给未标记用例自动补 p2 优先级标记，避免报告分层缺漏；
4. 在会话结束时生成 Allure 报告的 environment.properties，并在用例失败时
   自动把失败截图附加到 Allure 报告。

依赖关系：
- 依赖 config/settings.py 读取环境配置（api/web/log/database 各节）；
- 依赖 common/logger.py 的 _log_manager 完成日志初始化；
- 被项目内所有 pytest 测试隐式加载，是整个测试框架的"总装配点"。
"""

import sys
import os
import pytest
from common.logger import log


# ===== 将项目根目录加入 Python 搜索路径 =====
# __file__ 是 conftest.py 自身路径；abspath 把它转成绝对路径，dirname 取到项目根目录。
# 之所以要手动注入，是因为 pytest 以 rootdir 方式收集用例时，若从其他目录启动
# （如 CI 中 `pytest tests/`），项目根目录可能不在 sys.path 中，导致 import 失败。
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:  # 幂等保护：重复 import conftest 时不会重复插入
    sys.path.insert(0, PROJECT_ROOT)  # 插到最前面，优先于 site-packages 命中项目内模块


def pytest_configure(config):
    """Pytest 启动时执行：初始化日志系统 + 注册全局配置

    pytest_configure 是 pytest 的核心 hook，在命令行解析完成后、用例收集之前
    调用一次。在这里初始化日志可以保证：所有 fixture 和用例执行时日志系统已就绪，
    不会出现日志丢失或 Loguru 默认格式输出的问题。
    """
    # ---- 初始化日志系统 ----
    # 函数内延迟 import 而非模块顶部 import：确保上面的 sys.path 注入已生效，
    # 否则 `config`、`common` 这两个包可能无法被找到。
    from config.settings import settings
    from common.logger import _log_manager

    # 从 YAML 配置中拼装日志配置字典；settings.get 的第二个参数是键缺失时的兜底值
    log_cfg = {
        "log": {
            "level": settings.get("log.level", "INFO"),          # 如 "DEBUG"/"INFO"
            "rotation": settings.get("log.rotation", "10 MB"),   # 单文件超 10MB 滚动
            "retention": settings.get("log.retention", "7 days"),  # 旧日志保留 7 天
            "format": settings.get("log.format"),                # None → logger 内部用默认格式
            "file": settings.get("log.file", "logs/test_run.log"),  # 日志文件相对 CWD
            "stderr_level": settings.get("log.stderr_level", "INFO")
        }
    }
    # _log_manager 是单例；init_from_config 会先 remove 再重新 add，重复调用无副作用
    # （模块导入时 init_default 已接管过 loguru，这里把它升级成"控制台 + 文件"配置）
    _log_manager.init_from_config(log_cfg)

    log.info(f"配置环境: {os.environ.get('TEST_ENV', 'dev')} | Base URL: {settings.get('api.base_url')} ===")

    # ---- Allure 环境信息 ----
    # 挂在 config 对象上的自定义属性，供 pytest_sessionfinish 读取使用；
    # pytest 的 config 对象本质是普通对象，可以随意附加属性来跨 hook 传数据
    config._allure_environment = {
        "测试环境": settings.get("api.base_url"),              # 如 "http://127.0.0.1:8000"
        "浏览器": settings.get("web.browser", "chromium"),     # 如 "chromium"/"firefox"
    }


def pytest_collection_modifyitems(config, items):
    """
    Hook: 收集完成后的处理
    - 自动为未标记用例添加 'regression' 标记
    - 确保所有用例至少有一个优先级标记

    items 是收集到的全部用例（pytest.Item 列表），此时还没开始执行，
    在这里修改 item 的标记是安全的，标记会随用例一起出现在报告里。
    """
    for item in items:
        # get_closest_marker 返回 item 及其所在类/模块上最近的同名标记；
        # any(...) 检查是否已有 smoke/p0/p1/p2 中任意一个优先级标记，
        # 一个都没有 → 默认补上 p2（最低优先级），保证报告里每个用例都有层级
        if not any(item.get_closest_marker(m) for m in ['smoke', 'p0', 'p1', 'p2']):
            item.add_marker(pytest.mark.p2)  # pytest.mark.p2 是通过 markers 配置注册的标记


def pytest_sessionfinish(session):
    """
    Hook: 测试会话结束 → 写入 Allure 环境信息

    生成 reports/allure/environment.properties，包含：
    - 执行环境（dev/test/prod）
    - API 地址
    - 浏览器
    - Python 版本

    Allure 报告器在渲染时会读取该 properties 文件，把"环境"页签展示在报告首页，
    这样报告使用者能直观看到本轮测试跑在哪个环境、用的什么浏览器。
    """
    # 局部别名导入：因为顶部已经 import 过 os/sys，这里再取别名 _os/_sys
    # 只是该 hook 内的习惯写法，避免与模块级命名混淆（功能等价）
    import os as _os
    from pathlib import Path

    # 相对路径 → 相对于 pytest 启动时的工作目录；parents=True 允许多级创建
    allure_dir = Path("reports/allure")
    allure_dir.mkdir(parents=True, exist_ok=True)  # exist_ok=True：目录已存在时不报错

    from config.settings import settings
    import sys as _sys

    # 每行一条 "key=value"，中文 key 直接写入（Allure 支持非 ASCII key）
    env_lines = [
        f"测试环境={settings.get('api.base_url', 'N/A')}",          # 缺配置时显示 N/A
        f"浏览器={settings.get('web.browser', 'chromium')}",
        f"数据库={settings.get('database.host', 'N/A')}:{settings.get('database.database', 'N/A')}",
        f"Python版本={_sys.version.split()[0]}",                   # "3.11.4 ..." → "3.11.4"
        f"执行时间={_os.environ.get('TEST_ENV', 'dev')}",           # 环境变量未设 → "dev"
    ]

    # UTF-8 编码写入，避免中文在 Windows 默认 GBK 环境下乱码；末尾补换行符符合 properties 格式
    with open(allure_dir / "environment.properties", "w", encoding="utf-8") as f:
        f.write("\n".join(env_lines) + "\n")


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """
    Hook: 每个测试阶段结束后触发

    - 失败时附加截图到 Allure 报告
    - 仅在 Web 测试失败时生效（接口测试无截图）

    装饰器参数说明（pytest 插件机制）：
    - hookwrapper=True：把它变成"包装器"hook——先执行原 hook 前半段，在 yield 处
      暂停，等真正生成报告的内部逻辑跑完后，再从 yield 处恢复拿到结果；
    - tryfirst=True：让本包装器尽量排在其他包装器之前执行，保证拿到的是最原始的报告。
    这是 pytest 中"拿到测试执行结果再做后处理"的经典写法。
    """
    outcome = yield            # 暂停点：yield 之前的代码在报告生成前执行，之后在生成后执行
    report = outcome.get_result()  # _pytest.runner.TestReport：包含 when/failed 等字段

    # 只处理"call"阶段（真正执行测试函数的阶段），且用例失败的场合；
    # setup/teardown 阶段的失败不截图（那时页面可能还没打开）
    if report.when == "call" and report.failed:
        try:
            import allure
            from pathlib import Path

            # 尝试附加已保存的失败截图
            # 截图由 web 层的用例/fixture 在失败时主动保存到该目录（文件名以 FAILED_ 开头）
            screenshot_dir = Path("reports/screenshots")
            if screenshot_dir.exists():
                # 规范化用例名：路径分隔符和参数化分隔符在文件名里都是非法/易混淆字符，
                # 统一替换成下划线，与保存截图时的命名规则保持一致
                test_name = item.name.replace("/", "_").replace("::", "_")
                # glob 按模式匹配该用例的所有失败截图，按文件修改时间倒序 → 最新的排最前
                for img in sorted(screenshot_dir.glob(f"FAILED_{test_name}*.png"), key=lambda x: x.stat().st_mtime, reverse=True):
                    # 把最新的一张截图以 PNG 附件形式挂进 Allure 报告
                    allure.attach.file(
                        str(img),
                        name=f"失败截图: {item.name}",
                        attachment_type=allure.attachment_type.PNG,
                    )
                    break  # 只附加最新一张，避免报告被多张重复截图撑大
        except ImportError:
            pass  # allure 未安装时跳过
        except Exception:
            pass  # 截图附加失败不应影响测试流程本身，静默吞掉任何异常


