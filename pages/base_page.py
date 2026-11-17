"""
页面对象基类：封装 Playwright 常用操作

本文件是整个自动化测试项目 POM（Page Object Model，页面对象模型）架构的地基。
POM 的核心思想是：把每个网页封装成一个 Python 类，测试用例只通过页面对象的
方法来操作页面，从而把"怎么操作页面"（定位器、点击、等待等细节）与
"测试什么"（业务断言）解耦，页面改版时只需修改本层，测试用例基本不用动。

所有具体页面类（pages/login_page.py、pages/home_page.py、pages/cart_page.py 等）
都继承本文件中的 BasePage，复用这里的通用等待、点击、输入、取值、截图等方法；
各子类只补充自己页面特有的元素定位器和业务操作。
"""

from playwright.sync_api import Page, Locator
from pathlib import Path
from typing import Optional


class BasePage:
    """页面基类：封装通用操作

    持有一个 Playwright 的 Page 对象，把"先等待元素出现再操作"的通用套路
    封装成方法，供所有页面对象子类调用，避免每个页面重复写等待逻辑。
    """

    def __init__(self, page: Page):
        """
        初始化页面对象

        Args:
            page: Playwright 的 Page 对象（浏览器中的一个标签页），
                  由上层 fixture 创建后传入，所有页面操作都通过它进行
        """
        self.page = page  # Playwright Page 对象

    # ---- 等待策略 ----

    def wait_for_visible(self, selector: str, timeout: int = 10000) -> Locator:
        """等待元素可见

        Args:
            selector: CSS/Playwright 选择器字符串
            timeout:  最长等待时间（毫秒），默认 10 秒——页面异步渲染
                      （AJAX 加载商品列表等）时，元素不会立即存在，
                      必须显式等待，否则会偶发"元素找不到"的失败

        Returns:
            等待成功后返回该元素的 Locator（可继续链式操作）
        """
        locator = self.page.locator(selector)          # 创建定位器（此时还未真正查找元素）
        locator.wait_for(state="visible", timeout=timeout)  # 阻塞直到元素渲染完成且可见
        return locator

    def wait_for_hidden(self, selector: str, timeout: int = 10000) -> None:
        """等待元素隐藏

        Args:
            selector: 选择器字符串
            timeout:  最长等待时间（毫秒），默认 10 秒
        """
        self.page.locator(selector).wait_for(state="hidden", timeout=timeout)

    def wait_for_url(self, pattern: str, timeout: int = 10000) -> None:
        """等待 URL 匹配

        Args:
            pattern:  URL 模式，可以是字符串（如 "/"）、glob 或正则
            timeout:  最长等待时间（毫秒），默认 10 秒
        """
        self.page.wait_for_url(pattern, timeout=timeout)

    # ---- 页面操作 ----

    def navigate(self, url: str) -> None:
        """导航到指定 URL

        Args:
            url: 目标地址；项目里常用相对路径（如 "/login.html"），
                 配合 base_url 拼出完整地址
        """
        # wait_until="domcontentloaded"：DOM 解析完成即返回，不等待
        # 图片等资源加载完，兼顾速度与稳定性
        self.page.goto(url, wait_until="domcontentloaded")

    def click(self, selector: str) -> None:
        """点击元素（自动等待可见）

        Args:
            selector: 选择器字符串
        """
        self.wait_for_visible(selector)  # 先等元素渲染出来，避免点击时报错
        self.page.locator(selector).click()

    def fill(self, selector: str, text: str) -> None:
        """输入文本（先清空再填入）

        Args:
            selector: 选择器字符串
            text:     要输入的文本；fill 会整体替换原值，所以
                      传 "" 即可清空输入框（见 clear_search 的用法）
        """
        self.wait_for_visible(selector)  # 输入框必须先可见
        self.page.locator(selector).fill(text)

    def get_text(self, selector: str) -> str:
        """获取元素文本

        Args:
            selector: 选择器字符串

        Returns:
            元素的 inner_text 文本（渲染后用户看到的文字）
        """
        self.wait_for_visible(selector)  # 异步渲染的文本需要等待后才可靠
        return self.page.locator(selector).inner_text()

    def get_input_value(self, selector: str) -> str:
        """获取 input 的值

        与 get_text 的区别：input 元素没有 inner_text，
        必须用 input_value() 读取其 value 属性。

        Args:
            selector: 选择器字符串

        Returns:
            input 的当前值
        """
        return self.page.locator(selector).input_value()

    def is_visible(self, selector: str, timeout: int = 3000) -> bool:
        """检查元素是否可见

        用于"元素可能不存在"的场景（如错误提示框、空购物车提示），
        通过 try/except 把 Playwright 的超时异常转成 False，
        避免测试脚本直接抛错。

        Args:
            selector: 选择器字符串
            timeout:  最长等待时间（毫秒），默认 3 秒

        Returns:
            元素可见返回 True；超时不可见（或不存在）返回 False
        """
        try:
            self.page.locator(selector).wait_for(state="visible", timeout=timeout)
            return True    # ← 在超时前等到元素可见
        except Exception:
            return False   # ← 超时仍未可见，视为"不可见"

    def is_enabled(self, selector: str) -> bool:
        """检查元素是否可交互

        Args:
            selector: 选择器字符串

        Returns:
            元素未被禁用（disabled）返回 True，否则 False
        """
        return self.page.locator(selector).is_enabled()

    def get_elements(self, selector: str) -> list[Locator]:
        """获取匹配的所有元素

        Args:
            selector: 选择器字符串

        Returns:
            匹配到的每个元素对应一个 Locator 的列表
        """
        return self.page.locator(selector).all()

    def count_elements(self, selector: str) -> int:
        """计数匹配元素

        Args:
            selector: 选择器字符串

        Returns:
            当前匹配到的元素个数（如首页商品卡片数量）
        """
        return self.page.locator(selector).count()

    # ---- 截图 ----

    def screenshot(self, name: str = "screenshot") -> str:
        """截图（返回文件路径）

        Args:
            name: 截图文件名前缀，最终文件名会拼上时间戳避免互相覆盖

        Returns:
            截图文件的路径字符串（测试报告/失败排查时可用）
        """
        screenshot_dir = Path("reports/screenshots")         # 截图统一保存目录
        screenshot_dir.mkdir(parents=True, exist_ok=True)    # 目录不存在则递归创建
        filepath = screenshot_dir / f"{name}_{_timestamp()}.png"  # "login_20260112_103000.png" → 带时间戳的文件名
        self.page.screenshot(path=str(filepath), full_page=True)  # full_page=True 截取整个页面（含需滚动部分）
        return str(filepath)

    # ---- 页面标题 ----

    def get_title(self) -> str:
        """获取页面标题

        Returns:
            浏览器标签页标题（<title> 标签内容）
        """
        return self.page.title()


def _timestamp() -> str:
    """生成时间戳（用于截图文件名）

    Returns:
        形如 "20260112_103000" 的字符串，保证同一天内截图不重名
    """
    import time
    return time.strftime("%Y%m%d_%H%M%S")  # "%Y%m%d_%H%M%S" → "20260112_103000"
