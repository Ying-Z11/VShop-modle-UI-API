"""
购物车页面 —— Page Object

对应页面: /cart.html
页面功能: 查看购物车、删除商品、结算

本项目 POM（Page Object Model）模式中的"购物车页"封装：把购物车的
商品条目、合计金额、结算按钮等元素定位器和操作集中到 CartPage 类，
测试用例只调用这些方法，不直接接触选择器。
继承自 pages/base_page.py 的 BasePage，复用等待、点击、计数等通用能力。
"""

from playwright.sync_api import Page
from pages.base_page import BasePage


class CartPage(BasePage):
    """购物车页面"""

    # ===== 元素定位器 =====
    CART_ITEMS_CONTAINER = "#cart-items"  # 购物车条目列表的容器
    CART_ITEMS = ".cart-item"             # 每种商品对应一个条目，class 复数表示会匹配多个
    TOTAL_PRICE = "#total-price"          # 合计金额展示区域
    CHECKOUT_BTN = "#checkout-btn"        # "结算"按钮（购物车为空时通常禁用）
    BACK_LINK = "a[href='/']"             # "返回首页"链接（href 指向站点根路径）
    EMPTY_TEXT = ".empty"                 # 购物车为空时的空提示

    def __init__(self, page: Page):
        """
        初始化购物车页面对象

        Args:
            page: Playwright 的 Page 对象，由 fixture 创建后传入
        """
        super().__init__(page)

    # ---- 导航 ----

    def goto(self) -> None:
        """打开购物车页"""
        self.navigate("/cart.html")  # 相对路径，由配置的 base_url 拼接

    # ---- 状态查询 ----

    def get_item_count(self) -> int:
        """获取购物车中商品种类数

        Returns:
            条目数量（同款多件只算一个条目），"购物车: 3" → 3
        """
        return self.count_elements(self.CART_ITEMS)

    def is_empty(self) -> bool:
        """购物车是否为空

        Returns:
            空提示可见（删除全部商品后）返回 True
        """
        return self.is_visible(self.EMPTY_TEXT)

    def get_total_price(self) -> str:
        """获取合计金额文本

        Returns:
            合计金额文本（含符号，如 "￥297.00"）
        """
        return self.get_text(self.TOTAL_PRICE)

    def get_item_names(self) -> list[str]:
        """获取购物车中所有商品名称

        Returns:
            依次取出每个条目内 h3 标题的文本，
            例如 ["无线鼠标", "机械键盘", ...]
        """
        items = self.get_elements(self.CART_ITEMS)                      # 取出所有购物车条目 Locator
        return [item.locator("h3").inner_text() for item in items]      # 每个条目的商品名在其 <h3> 里

    def is_checkout_enabled(self) -> bool:
        """结算按钮是否可用

        Returns:
            按钮未被禁用返回 True（购物车为空时按钮 disabled，返回 False）
        """
        return self.is_enabled(self.CHECKOUT_BTN)

    # ---- 操作 ----

    def remove_item(self, index: int = 0) -> None:
        """
        删除指定位置的商品

        Args:
            index: 商品索引（0-based）
        """
        items = self.get_elements(self.CART_ITEMS)   # 先拿到当前所有条目（DOM 快照式的 Locator 列表）
        if index >= len(items):                      # 索引越界校验，提前给出更可读的报错信息
            raise IndexError(f"购物车只有 {len(items)} 件商品，索引 {index} 无效")
        items[index].locator("button").click()       # 点击该条目上的"删除"按钮

    def checkout(self) -> None:
        """点击结算按钮"""
        self.click(self.CHECKOUT_BTN)  # 触发结算请求
        # 处理弹窗
        self.page.on("dialog", lambda dialog: dialog.accept())  # 注册监听器，结算弹出的 alert 自动点"确定"

    def go_back(self) -> None:
        """返回首页"""
        self.click(self.BACK_LINK)  # 点击"返回首页"链接，跳转到 "/"
