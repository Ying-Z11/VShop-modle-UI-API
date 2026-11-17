"""
登录页面 UI 自动化测试

覆盖场景：
1. 页面加载验证
2. 登录模式/注册模式切换
3. 表单元素可见性
4. 登录后跳转到首页

与 fixtures 的配合：page / login_page / home_page 均来自 testcases/web/conftest.py
（Playwright Page 与 Page Object 封装）。测试数据准备借助 common.http_client 的
client（API 层注册用户）与 pages 层的选择器常量（如 LoginPage.SUBMIT_BTN）。
UI 用例不校验业务码，而是断言页面元素状态与跳转行为。
"""
import time

import pytest
from pages.login_page import LoginPage

@pytest.mark.p1
@pytest.mark.web
class TestLoginPageUI:
    """登录页面基本 UI 测试

    标记说明：p1 = 重要但非冒烟；web = UI 用例分组，
    可用 -m "not web" 在纯接口回归中跳过。
    本组只测页面元素本身，不涉及登录业务流程。
    """

    def test_page_load(self, login_page):
        """页面加载：标题正确"""
        login_page.goto()    # Page Object 封装：导航到登录页 URL
        assert "VShop" in login_page.get_title()   # 页面 <title> 必须包含产品名

    def test_default_mode_is_login(self, login_page):
        """默认模式为登录模式"""
        login_page.goto()
        assert login_page.is_login_mode()           # 进入页面默认是"登录"表单
        assert not login_page.is_register_mode()    # 同时不能处于"注册"表单

    def test_toggle_to_register(self, login_page):
        """切换到注册模式"""
        login_page.goto()
        login_page.toggle_form()                     # 点击"切换到注册"链接/按钮
        assert login_page.is_register_mode()         # 表单应切换为注册模式
        # 注册模式下邮箱字段可见
        # 登录模式没有邮箱输入框，这是区分两种模式的关键元素
        assert login_page.is_email_field_visible()

    def test_toggle_to_login(self, login_page):
        """从注册模式切换回登录模式"""
        login_page.goto()
        login_page.toggle_form()  # → 注册
        login_page.toggle_form()  # → 登录（连续点两次，验证可双向切换）
        assert login_page.is_login_mode()
        # 回到登录模式后邮箱字段必须隐藏
        assert not login_page.is_email_field_visible()

    def test_submit_button_text_changes(self, login_page):
        """切换模式后提交按钮文本变化"""
        from playwright.sync_api import Page   # 仅类型参考 import，不影响运行逻辑
        login_page.goto()
        # LoginPage.SUBMIT_BTN 是 Page Object 里的选择器常量，
        # get_text() 取按钮当前文案
        assert "登 录" in login_page.get_text(LoginPage.SUBMIT_BTN)   # 登录模式按钮文案
        login_page.toggle_form()
        assert "注 册" in login_page.get_text(LoginPage.SUBMIT_BTN)   # 切换后应变为"注 册"


@pytest.mark.p0
@pytest.mark.web
class TestLoginFlow:
    """登录/注册流程测试

    P0 = 核心用户旅程：真实"注册→登录→进入首页"的端到端链路，
    每次回归必跑。
    """

    def test_login_success(self, page, login_page, home_page):
        """成功登录后跳转到首页"""
        # 先通过 API 注册用户
        # UI 测试里用 API 造数据比走 UI 注册更快更稳（测试金字塔最佳实践）
        from common.http_client import client
        from utils.data_generator import random_username
        username = random_username("web_login")   # → "web_login_1712..._xxxx"
        password = "Test1234"
        client.post("/api/auth/register", json={
            "username": username, "password": password
        })

        # Web 端登录
        login_page.goto()
        login_page.login(username, password)   # Page Object：填表单 + 点提交

        # 等待跳转到首页
        login_page.wait_for_redirect()         # 内部等待 URL/页面变化，避免硬编码 sleep

        # 验证在首页
        assert "VShop" in home_page.get_title()

    def test_login_wrong_password(self, login_page):
        """错误密码显示错误提示"""
        login_page.goto()
        # 用不存在的用户+错误密码触发服务端失败分支
        login_page.login("nonexistent_user", "wrong_password")

        # 等待错误信息出现
        # page 从 login_page.page 取底层 Playwright Page 对象
        page = login_page.page
        page.wait_for_timeout(2000)    # 给前端留出渲染错误提示的时间
        error = login_page.get_error_message()
        assert len(error) > 0, "应有错误提示"   # 错误文案非空即认为有提示


@pytest.mark.p2
@pytest.mark.web
class TestRegisterFlow:
    """注册流程测试"""

    def test_register_and_redirect(self, page, login_page, home_page):
        """注册成功后跳转到首页"""
        from utils.data_generator import random_username
        username = random_username("web_reg")
        password = "Test1234"
        email = "web_reg@test.com"

        login_page.goto()
        login_page.register(username, password, email)   # Page Object：切到注册模式并提交

        # 等待跳转
        # try/except 结构：跳转失败时先区分"注册被服务端拒绝"与"前端未跳转"两种情况
        try:
            login_page.wait_for_redirect()
            assert "VShop" in home_page.get_title()
        except Exception:
            # 如果没跳转，检查是否有错误提示
            # 有错误提示 → 明确是注册失败，给出可读的失败信息；
            # 无错误提示 → 说明是其他异常，原样抛出保留堆栈
            error = login_page.get_error_message()
            if error:
                pytest.fail(f"注册失败: {error}")
            raise
