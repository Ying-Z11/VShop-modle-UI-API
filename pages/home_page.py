"""
首页 —— Page Object

对应页面: / (index.html)
页面功能: 商品浏览、搜索、加入购物车、用户信息展示

本项目 POM（Page Object Model）模式中的"首页"封装：把首页的商品卡片、
搜索框、导航栏链接等元素定位器和操作集中到 HomePage 类，测试用例只调用
这些方法，不直接接触选择器。
继承自 pages/base_page.py 的 BasePage，复用等待、点击、输入、计数等通用能力。
"""

from playwright.sync_api import Page
from pages.base_page import BasePage


class HomePage(BasePage):
    """首页（商品列表）"""

    # ===== 元素定位器 =====
    HEADER_TITLE = ".header h1"             # 顶部页头标题（站点名称）
    USER_INFO = "#user-info"                # 右上角用户信息区域（如"欢迎，xxx"或"游客"）
    LOGIN_LINK = "a[href='/login.html']"    # 导航栏"登录"链接（未登录时展示）
    CART_LINK = "a[href='/cart.html']"      # 导航栏"购物车"链接
    SEARCH_INPUT = "#search-input"          # 搜索关键词输入框
    PRODUCT_GRID = "#product-grid"          # 商品列表容器（搜索结果会刷新这个区域）
    PRODUCT_CARDS = ".product-card"         # 每个商品对应一张卡片，class 复数表示会匹配多个
    EMPTY_TEXT = ".empty"                   # 无商品时的空提示（如"暂无商品"）

    def __init__(self, page: Page):
        """
        初始化首页对象

        Args:
            page: Playwright 的 Page 对象，由 fixture 创建后传入
        """
        super().__init__(page)

    # ---- 导航 ----

    def goto(self) -> None:
        """打开首页"""
        self.navigate("/")  # 相对路径，由配置的 base_url 拼接

    # ---- 搜索 ----

    def search(self, keyword: str) -> None:
        """
        搜索商品

        Args:
            keyword: 搜索关键词
        """
        self.fill(self.SEARCH_INPUT, keyword)  # 填入搜索关键词（fill 先清空再输入）
        # 点击搜索按钮
        search_btn = self.page.locator(".search-bar button")  # 定位搜索栏内的按钮（临时局部定位，非页面公共定位器）
        search_btn.click()                                    # 触发搜索请求
        self.page.wait_for_timeout(500)  # 等待 AJAX 响应

    def clear_search(self) -> None:
        """清空搜索框"""
        self.fill(self.SEARCH_INPUT, "")  # fill 传空串即整体替换为空 → 清空

    # ---- 商品操作 ----

    def get_product_count(self) -> int:
        """获取当前显示的商品数量

        Returns:
            商品卡片数量，"电子产品: 8" → 8
        """
        return self.count_elements(self.PRODUCT_CARDS)

    def get_product_names(self) -> list[str]:
        """获取所有商品名称列表

        Returns:
            依次取出每张商品卡片内 h3 标题的文本，
            例如 ["无线鼠标", "机械键盘", ...]
        """
        cards = self.get_elements(self.PRODUCT_CARDS)                    # 取出所有商品卡片 Locator
        return [card.locator("h3").inner_text() for card in cards]      # 每张卡片的名称在其 <h3> 里

    def get_product_prices(self) -> list[str]:
        """获取所有商品价格列表

        Returns:
            依次取出每张商品卡片 .price 元素的文本（含符号，如 "￥99.00"），
            顺序与商品展示顺序一致
        """
        cards = self.get_elements(self.PRODUCT_CARDS)
        return [card.locator(".price").inner_text() for card in cards]  # 每张卡片的价格在 .price 元素里

    def click_add_to_cart(self, product_name: str) -> None:
        """
        点击指定商品的"加入购物车"按钮

        Args:
            product_name: 商品名称（精确匹配）
        """
        cards = self.get_elements(self.PRODUCT_CARDS)   # 遍历所有商品卡片
        for card in cards:
            name = card.locator("h3").inner_text()      # 卡片标题即商品名
            if name == product_name:                    # 精确匹配目标商品（避免误点同前缀的其他商品）
                card.locator("button").click()          # 点击该卡片上的"加入购物车"按钮
                # 处理弹窗
                self.page.on("dialog", lambda dialog: dialog.accept())  # 注册监听器，后续弹出的 alert 自动点"确定"
                return                                  # 命中目标商品即结束，不再继续遍历
        raise ValueError(f"未找到商品: {product_name}")  # 遍历完都没匹配 → 商品名写错或未加载

    def is_empty(self) -> bool:
        """商品列表是否为空

        Returns:
            空提示可见（搜索无结果等场景）返回 True
        """
        return self.is_visible(self.EMPTY_TEXT)

    # ---- 导航栏 ----

    def get_user_info_text(self) -> str:
        """获取右上角用户信息文本

        Returns:
            如 "欢迎，alice"（已登录）或 "游客"（未登录）
        """
        return self.get_text(self.USER_INFO)

    def go_to_cart(self) -> None:
        """点击购物车链接"""
        self.click(self.CART_LINK)  # 触发跳转到 /cart.html

    def go_to_login(self) -> None:
        """点击登录链接"""
        self.click(self.LOGIN_LINK)  # 触发跳转到 /login.html
