"""
登录页面 —— Page Object

对应页面: /login.html
页面功能: 登录/注册切换、表单填写、提交

本项目 POM（Page Object Model）模式中的"登录页"封装：把登录页上的
元素定位器和操作（填表单、切换登录/注册模式、提交）集中到 LoginPage 类，
测试用例只调用这些方法，不直接接触选择器。
继承自 pages/base_page.py 的 BasePage，复用等待、点击、输入、取值等通用能力。
"""

from playwright.sync_api import Page
from pages.base_page import BasePage


class LoginPage(BasePage):
    """登录页面对象

    该页面是一个登录/注册二合一表单：通过"切换"按钮在两种模式间转换，
    注册模式会额外显示邮箱输入框。
    """

    # ===== 元素定位器 =====
    FORM_TITLE = "#form-title"     # 表单标题，文本为 "VShop 登录" 或 "VShop 注册"，用于判断当前模式
    USERNAME_INPUT = "#username"   # 用户名输入框（登录/注册模式共用）
    PASSWORD_INPUT = "#password"   # 密码输入框（登录/注册模式共用）
    EMAIL_INPUT = "#email"         # 邮箱输入框（仅注册模式显示）
    EMAIL_GROUP = "#email-group"   # 邮箱输入框的容器，切换模式时整组显示/隐藏
    SUBMIT_BTN = "#submit-btn"     # 提交按钮（登录模式是"登录"，注册模式是"注册"）
    TOGGLE_BTN = "#toggle-btn"     # 登录/注册切换按钮，点击后在两种模式间转换
    ERROR_MSG = "#error-msg"       # 错误提示框（如"用户名或密码错误"），正常时隐藏

    def __init__(self, page: Page):
        """
        初始化登录页面对象

        Args:
            page: Playwright 的 Page 对象，由 fixture 创建后传入
        """
        super().__init__(page)      #调用BasePage的初始化方法

    # ---- 页面导航 ----

    def goto(self) -> None:
        """打开登录页"""
        self.navigate("/login.html")  # 相对路径，由配置的 base_url 拼接

    # ---- 表单操作 ----

    def login(self, username: str, password: str) -> None:
        """
        登录操作

        Args:
            username: 用户名
            password: 密码
        """
        self.fill(self.USERNAME_INPUT, username)   # 填入用户名（fill 会先清空再输入）
        self.fill(self.PASSWORD_INPUT, password)   # 填入密码
        self.click(self.SUBMIT_BTN)                # 点击提交按钮触发登录请求

    def register(self, username: str, password: str, email: str = "") -> None:
        """
        注册操作

        Args:
            username: 用户名
            password: 密码
            email:    邮箱（可选）
        """
        # 切换到注册模式
        self.toggle_to_register()                  # 表单默认是登录模式，先切到注册
        self.fill(self.USERNAME_INPUT, username)
        self.fill(self.PASSWORD_INPUT, password)
        if email:                                  # email 为空串时跳过，保持邮箱框留空
            self.fill(self.EMAIL_INPUT, email)
        self.click(self.SUBMIT_BTN)                # 此时按钮语义是"注册"

    # ---- 模式切换 ----

    def toggle_form(self) -> None:
        """切换登录/注册模式"""
        self.click(self.TOGGLE_BTN)  # 点击切换按钮，表单标题和字段随模式变化

    def toggle_to_register(self) -> None:
        """切换到注册模式（如果当前是登录模式）

        先判断再切换，避免在已是注册模式时误点一次又切回登录模式。
        """
        if self.is_login_mode():     # 仅当当前是登录模式时才需要切换
            self.toggle_form()

    def toggle_to_login(self) -> None:
        """切换到登录模式（如果当前是注册模式）"""
        if not self.is_login_mode():  # 当前是注册模式才切换，否则不动
            self.toggle_form()

    # ---- 状态查询 ----

    def is_login_mode(self) -> bool:
        """判断当前是否为登录模式

        通过读取表单标题文本判断，与具体样式无关，最可靠。

        Returns:
            标题为 "VShop 登录" 返回 True，否则 False
        """
        return self.get_text(self.FORM_TITLE) == "VShop 登录"  # "VShop 登录" → True（登录模式）

    def is_register_mode(self) -> bool:
        """判断当前是否为注册模式

        Returns:
            标题为 "VShop 注册" 返回 True，否则 False
        """
        return self.get_text(self.FORM_TITLE) == "VShop 注册"  # "VShop 注册" → True（注册模式）

    def is_email_field_visible(self) -> bool:
        """邮箱字段是否可见（注册模式可见，登录模式隐藏）

        Returns:
            邮箱输入框所在分组可见返回 True
        """
        return self.is_visible(self.EMAIL_GROUP)

    def get_error_message(self) -> str:
        """获取错误提示文本（为空表示无错误）

        Returns:
            错误提示文本；错误框未显示（如登录成功、还没提交）时返回 ""
        """
        if self.is_visible(self.ERROR_MSG, timeout=2000):  # 最多等 2 秒；错误框可能根本不出现
            return self.get_text(self.ERROR_MSG)
        return ""   # ← 错误框不可见，说明没有错误，返回空串

    def wait_for_redirect(self) -> None:
        """等待登录成功后跳转到首页"""
        self.wait_for_url("/", timeout=15000)  # 等 URL 变为 "/"，15 秒兜底；成功前 URL 不会变化
