"""
Web 测试 Playwright fixtures：browser / context / page

本文件是 pytest 的 conftest.py（约定命名，无需 import 即会被自动发现），
为 Web UI 自动化测试提供 Playwright 的三层 fixture 体系：
  1. browser  —— session 级别：整个测试会话只启动一次浏览器（开销最大）
  2. context  —— function 级别：每个测试函数独享一个浏览器上下文（隔离 Cookie/存储）
  3. page     —— function 级别：每个测试函数独享一个页面，失败时自动截图

另外还提供 Login / Home / Cart 三个页面对象（Page Object）的便捷 fixture，
以及一个 pytest hook 用于把每个测试的执行结果"挂"到测试项上，
供 page fixture 的 teardown 阶段判断是否需要截图。
"""

import pytest   # 测试框架，提供 fixture 装饰器和 hook 实现机制
import sys
import os
from pathlib import Path   # 面向对象的路径操作，比 os.path 更现代

# ------------------------------------------------------------
# 确保项目根目录可导入
# 背景：pytest 运行时起点在 testcases/web 附近，默认 sys.path 中可能
# 没有项目根目录，导致 `from config.settings import ...`、
# `from pages.xxx import ...` 这类"以项目根为基准"的导入报 ModuleNotFoundError。
# 解决办法：手动把项目根目录拼出来并插到 sys.path 最前面。
# 本文件路径：<项目根>/testcases/web/conftest.py
#   dirname 一次 -> testcases/web
#   dirname 两次 -> testcases
#   dirname 三次 -> 项目根
# ------------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)   # insert(0) 保证该路径优先于其他路径被搜索

from playwright.sync_api import sync_playwright   # Playwright 同步 API 入口（另有异步版本，此处不使用）
from config.settings import settings   # 项目自带的配置中心，settings.get("key", 默认值) 读取配置


# ================================================================
# Playwright Fixture 三层架构
# 层级从重到轻：browser（最贵）→ context（中等）→ page（最便宜）
# 依赖关系：page 依赖 context，context 依赖 browser
# （pytest 会自动按依赖顺序先执行 browser，再执行 context，最后 page）
# ================================================================

@pytest.fixture(scope="session")
def browser():
    """
    Session 级别：整个测试会话启动一次浏览器

    读取配置决定：
    - browser 类型（chromium/firefox/webkit）
    - headless 模式
    - slow_mo 慢放
    """
    # 从配置文件读取浏览器类型；若未配置则默认 chromium
    browser_type = settings.get("web.browser", "chromium")
    # 是否无头模式（False = 弹出真实浏览器窗口，便于调试观看）
    headless = settings.get("web.headless", False)
    # slow_mo：每步操作之间的延迟毫秒数，0 = 不慢放；调大可肉眼观察执行过程
    slow_mo = settings.get("web.slow_mo", 0)

    # 启动 Playwright 运行时（管理浏览器进程、连接等资源），返回 Playwright 对象
    pw = sync_playwright().start()
    # getattr(pw, "chromium") 等价于 pw.chromium，即根据配置字符串动态取出浏览器类型对象
    browser_launcher = getattr(pw, browser_type)
    # 真正启动浏览器进程
    #本机浏览器
    # browser_instance = browser_launcher.launch(
    #     channel="chrome",
    #     headless=headless,
    #     slow_mo=slow_mo,
    # )
    browser_instance = browser_launcher.launch(
        headless=headless,
        slow_mo=slow_mo,
    )
    # yield 之前 = setup（启动浏览器）；yield 之后 = teardown（测试会话结束时执行）
    yield browser_instance
    # 会话结束：先关浏览器进程，再停掉 Playwright 运行时，释放全部资源
    browser_instance.close()
    pw.stop()


@pytest.fixture(scope="function")
def context(browser):
    """
    Function 级别：每个测试独立 Context

    - 隔离 Cookie / localStorage
    - 配置视口大小
    - 配置录屏
    """
    # 视口（viewport）= 浏览器窗口里网页实际可用的区域大小
    viewport = {
        "width": settings.get("web.viewport_width", 1920),
        "height": settings.get("web.viewport_height", 1080),
    }

    # 录屏目录：默认 None（不录屏）；开启后录像会存到 reports/screenshots
    # 注意：每个测试的录像会放在以其 test id 命名的子目录中，close() 后才能查看
    video_dir = None
    if settings.get("web.video_on_failure", False):
        video_dir = str(Path("reports/screenshots").resolve())

    # 后端服务的基地址，作为浏览器的 base_url
    base_url = settings.get("api.base_url", "http://127.0.0.1:8000")

    # 在共享的 browser 里开一个新"浏览器上下文"。
    # 一个 Context 相当于一个独立的"隐身浏览器档案"：
    # 各 Context 之间 Cookie、localStorage、缓存完全隔离 → 测试之间互不污染
    context_instance = browser.new_context(
        base_url=base_url,  # ← 所有 page.goto("/path") 自动拼接
        viewport=viewport,
        record_video_dir=video_dir,
        record_video_size={"width": viewport["width"], "height": viewport["height"]},
    )
    # teardown：测试函数结束后立即关闭该 Context，
    # 其中的 Cookie/存储随之销毁，录像文件也在此时落盘
    yield context_instance
    context_instance.close()


@pytest.fixture(scope="function")
def page(context, request):
    """
    Function 级别：每个测试独立 Page

    base_url 从配置读取，所有 page.goto("/path") 自动拼接

    测试失败时自动截图
    """
    # 在当前测试专属的 Context 中新建一个标签页（Page 对象）
    page_instance = context.new_page()
    # 设置默认超时：settings 里的秒数 * 1000 换算成毫秒。
    # 之后所有点击/等待/goto 等操作超过该时间未完成就会抛 TimeoutError
    page_instance.set_default_timeout(settings.get("api.timeout", 30) * 1000)

    # yield 把页面交给测试函数使用；测试函数结束（无论成败）后执行下面的 teardown
    yield page_instance

    # teardown：失败截图
    # request 是 pytest 注入的"当前测试项"信息；request.node 即测试用例对象
    # rep_call 是本 hook 中挂上去的"测试执行(call 阶段)结果"（见文件末尾 hook）
    # hasattr 先判断属性是否存在：若 hook 未执行过（如 setup 阶段就失败），直接跳过
    if hasattr(request.node, "rep_call") and request.node.rep_call.failed:
        # 创建截图目录（parents=True 允许一次创建多级目录，exist_ok=True 已存在不报错）
        screenshot_dir = Path("reports/screenshots")
        screenshot_dir.mkdir(parents=True, exist_ok=True)
        # 用测试名生成文件名；把非法字符 "/" 和 "::"（pytest test id 分隔符）替换成下划线
        test_name = request.node.name.replace("/", "_").replace("::", "_")
        filepath = screenshot_dir / f"FAILED_{test_name}.png"
        try:
            # full_page=True 截取整个网页高度（含需滚动的部分），而非仅可视区域
            page_instance.screenshot(path=str(filepath), full_page=True)
        except Exception:
            # 截图失败（如页面已崩溃）也不影响测试收尾流程，静默忽略
            pass

    # 最后关闭页面，释放资源
    page_instance.close()


# ================================================================
# Fixture 工具：便捷的页面对象
# 以下 fixture 直接依赖上面的 page fixture，
# 测试函数只需声明 login_page/home_page/cart_page 参数，
# 即可自动得到"已绑定当前页面"的 Page Object，省去手动实例化的样板代码。
# 延迟导入（函数内 import）的好处：只有真正用到该 fixture 时才会加载模块
# ================================================================

@pytest.fixture(scope="function")
def login_page(page):
    """登录页面对象：封装登录页的元素定位和操作（填账号、点登录等）"""
    from pages.login_page import LoginPage
    return LoginPage(page)


@pytest.fixture(scope="function")
def home_page(page):
    """首页页面对象：封装首页的元素定位和操作（搜索商品、加入购物车等）"""
    from pages.home_page import HomePage
    return HomePage(page)


@pytest.fixture(scope="function")
def cart_page(page):
    """购物车页面对象：封装购物车的元素定位和操作（改数量、结算等）"""
    from pages.cart_page import CartPage
    return CartPage(page)


# ================================================================
# Hook：记录测试结果用于失败截图
# ================================================================

# pytest_runtest_makereport 是 pytest 的内置 hook：每个测试的每个阶段
# （setup / call / teardown）结束时都会被调用一次，用于生成该阶段的结果报告。
# 参数含义：
#   - hookwrapper=True：表示这是"外层包装"模式，yield 前是原 hook 执行前，yield 后拿到结果
#   - tryfirst=True：尽早注册，确保 rep_call 在其他 hook 之前就绪
@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """捕获测试结果，供 page fixture 使用"""
    # yield 处暂停，等 pytest 完成本阶段测试并生成结果对象后从这里继续
    outcome = yield
    # 从包装结果中取出真正的报告对象（包含 when、failed/passed 等信息）
    rep = outcome.get_result()
    # 关键一步：把结果报告按阶段名挂到测试项 item 上，
    # 例如 call 阶段的结果存为 item.rep_call，setup 阶段存为 item.rep_setup。
    # page fixture 的 teardown 正是靠 request.node.rep_call.failed
    # 才能知道"刚才这个测试到底跑没跑失败"，从而决定要不要截图。
    setattr(item, "rep_" + rep.when, rep)
