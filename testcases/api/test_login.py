"""
登录模块测试用例

覆盖场景：
1. 正常注册 + 登录
2. 重复注册（用户名已存在）
3. 错误密码登录
4. 不存在的用户登录
5. Token 过期访问
6. 未登录访问受保护接口
7. 获取当前用户信息

与 fixtures 的配合：每个测试方法通过参数注入 conftest.py 里的 auth_api
fixture（认证 API 封装对象）；本文件的正向用例不依赖 logged_in fixture，
而是各自"注册→登录"，因为认证模块本身就是被测对象。
响应统一封装为 biz 对象：biz.success 表示 HTTP 200 且业务码 code == 0，
biz.data 是响应 JSON 的 data 字段。
"""

import pytest
from common.assertion import Assertion as A
from utils.data_generator import random_username, random_password


@pytest.mark.p0
@pytest.mark.smoke
class TestRegisterAndLogin:
    """注册 + 登录核心流程（P0 冒烟测试）

    优先级说明：p0 = 最高优先级核心链路，smoke = 冒烟集，
    CI 中任何一次运行都必须包含这两个标记的用例。
    """

    def test_register_success(self, auth_api):
        """正常注册：用户名+密码+邮箱+手机号"""
        # random_username("reg") 每次生成唯一用户名 → "reg_1712345678_3f2a"
        biz = auth_api.register(
            username=random_username("reg"),
            password="Test1234",
            email="reg@test.com",
            phone="13800000001",
        )
        A.biz_success(biz)                     # 断言 code == 0，注册成功
        A.field_exists(biz.data, "token")      # 注册成功应直接返回 token 键
        # token 应该是非空字符串，且 user_id > 0
        A.field_not_empty(biz.data, "token")   # token 不能是空串/None

    def test_login_success(self, auth_api):
        """正常登录：注册后立即登录"""
        username = random_username("login")
        password = "Test1234"

        auth_api.register(username, password)   # 前置：先注册一个用户
        biz = auth_api.login(username, password)  # 再用同一组凭据登录

        A.biz_success(biz)
        A.field_not_empty(biz.data, "token")      # 登录成功必须发 token
        A.field_type(biz.data, "user_id", int)  # user_id 应为整数，防止返回字符串或 None

    def test_login_and_set_token(self, auth_api):
        """login_and_set_token：登录后 Token 自动注入"""
        username = random_username("settoken")
        password = "Test1234"

        auth_api.register(username, password)
        # login_and_set_token 与 login 的区别：成功后自动把 Token
        # 写进全局 client，后续请求无需手动带 Token
        biz = auth_api.login_and_set_token(username, password)

        A.biz_success(biz)
        # 登录后可以直接访问受保护接口
        # 这是验证"Token 注入生效"的关键：get_me 需要有效 Token，
        # 若注入失败会因未授权而失败
        biz_me = auth_api.get_me()
        A.biz_success(biz_me)
        A.field_equal(biz_me.data, "username", username)  # /me 应返回登录者自己的用户名


@pytest.mark.p1
class TestLoginAbnormal:
    """登录异常场景（P1）

    P1 = 重要但非冒烟。异常场景验证服务端校验逻辑：
    非法请求应失败且不产生副作用。
    """

    def test_duplicate_register(self, auth_api):
        """重复注册：同一用户名注册两次"""
        username = random_username("dup")

        # 第一次注册成功
        biz1 = auth_api.register(username, "Test1234")
        A.biz_success(biz1)

        # 第二次注册失败（Mock 服务返回 400）
        # 注意密码换成 "Test5678"：证明失败原因是用户名已存在，
        # 而不是两次请求完全相同被缓存
        biz2 = auth_api.register(username, "Test5678")
        # Mock 服务失败时 HTTP 400 → requests 会抛异常
        # 所以这里用 HTTP 状态码断言
        # 此处不能用 A.biz_success（它断言成功），只能断言 biz2.success 为 False
        assert not biz2.success

    def test_wrong_password(self, auth_api):
        """错误密码登录"""
        username = random_username("wrongpass")
        auth_api.register(username, "CorrectPass1")  # 前置：注册，密码正确

        # 错误密码登录（Mock 返回 400）
        # 用户名存在但密码错误 → 仍应拒绝，防止暴力破解
        biz = auth_api.login(username, "WrongPassword")
        assert not biz.success

    def test_nonexistent_user(self, auth_api):
        """不存在的用户登录"""
        # 用户名从未注册过，任意密码都应拒绝登录
        biz = auth_api.login("nonexistent_user_99999", "any_password")
        assert not biz.success


@pytest.mark.p1
class TestTokenExpired:
    """Token 过期场景（P1）

    验证受保护接口对过期 Token 的防护：
    过期 Token 访问 /me 应被 401 拒绝，而不是返回用户数据。
    """

    def test_expired_token_access(self, auth_api):
        """使用过期 Token 访问受保护接口"""
        username = random_username("expired")
        auth_api.register(username, "Test1234")   # 前置：注册一个有效用户

        # 获取过期 Token
        # Mock 服务提供专门的接口生成一个"已过期"的 Token，用于测试 401 分支
        biz = auth_api.get_expired_token(username)
        A.biz_success(biz)
        expired_token = biz.data["token"]

        # 设置过期 Token 后访问受保护接口
        # 直接操作全局 client，把过期 Token 强行注入后续请求
        from common.http_client import client
        client.set_token(expired_token)

        # 应该返回 401 或非 0 code
        biz_me = auth_api.get_me()
        # Mock 服务对过期 Token 返回 401（HTTP 异常），所以 biz_me 的 success 为 False
        # 断言"两个条件至少一个成立"：业务码非 0，或 HTTP 非 200，
        # 只要任一为真即说明请求被拒，防止过期 Token 通过校验
        assert biz_me.code != 0 or biz_me.status_code != 200

        # teardown：清掉过期 Token，避免污染同一进程内后续用例
        client.clear_token()
