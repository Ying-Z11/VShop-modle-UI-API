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
import allure
from common.assertion import Assertion as A
from utils.data_generator import random_username, random_password,radom_username_len,random_password_len
from data.data_load import load_test_data

login_cases = load_test_data("login_data.yaml")

register_cases = [c for c in login_cases if (c.get("priority") == "P0") and (c.get("module") == "register")]
reg_login_cases = [c for c in login_cases if (c.get("priority") == "P0") and (c.get("module") == "register+login")]
token_cases = [c for c in login_cases if (c.get("priority") == "P0") and (c.get("module") == "token")]
token_expired_cases = [c for c in login_cases if (c.get("priority") != "P0") and (c.get("module") == "token+expired")]
register_only_cases = [c for c in login_cases if (c.get("priority") != "P0") and (c.get("module") == "register")]
login_only_cases = [c for c in login_cases if (c.get("priority") != "P0") and (c.get("module") == "login")]


@pytest.mark.p0
@pytest.mark.smoke
@allure.epic("API自动化测试")
@allure.feature("认证/登录模块")
class TestRegisterAndLogin:
    """注册 + 登录核心流程（P0 冒烟测试）

    优先级说明：p0 = 最高优先级核心链路，smoke = 冒烟集，
    CI 中任何一次运行都必须包含这两个标记的用例。
    """
    # def test_register_manager(self, auth_api):
    #     管理员注册
    #     auth_api.register("Test", '123456')
    #     assert 1
    @allure.story("注册/登录正向测试")
    @pytest.mark.parametrize(
        "case",
        register_cases,
        ids=[c["title"] for c in register_cases],
    )
    def test_register_success(self, case,auth_api):
        """正常注册：用户名+密码+邮箱+手机号"""

    #------------------代码段重复，考虑如何复用----------------
    #------------------和后面根据长度生成u\p 通过case.get("auto","")解决----------
        allure.dynamic.title(case["title"])
        allure.dynamic.description(case.get("description", ""))

        req = case["request"]
        exp=case["expected"]
        #case['mark']:标记是否需要随机生成,用get()获取，并给初始值，否则会报错
        if case.get('mark',0):
            if case["auto"]["pre_u"]:
                req["username"]=random_username(case["auto"]["pre_u"])
            if case["auto"]["vai_p"]:
                req["password"] = random_password()
    # ------------------代码段重复，考虑如何复用----------------
        biz = auth_api.register(req["username"],req["password"])

        A.status_code(biz)                     #断言HTTP响应
        A.biz_success(biz)                     # 断言 code == 0，注册成功
        A.message_equal(biz.message, exp['message'])
        A.token_valida(biz.data)                #断言token存在且为JWT格式
        A.field_type(biz.data, "user_id", int)  # user_id 应为整数，防止返回字符串或 None

    @allure.story("注册/登录正向测试")
    @pytest.mark.parametrize(
        "case",
        reg_login_cases,
        ids=[c["title"] for c in reg_login_cases],
    )
    def test_login_success(self, case,auth_api):
        """正常登录：注册后立即登录"""
        allure.dynamic.title(case["title"])
        allure.dynamic.description(case.get("description", ""))

        req = case["request"]
        exp=case["expected"]
        #case['mark']:标记是否需要随机生成,用get()获取，并给初始值，否则会报错
        if case.get('mark',0):
            if case["auto"]["pre_u"]:
                req["username"]=random_username(case["auto"]["pre_u"])
            if case["auto"]["vai_p"]:
                req["password"] = random_password()

        biz0 = auth_api.register(req["username"],req["password"])
        #确保注册成功
        A.status_code(biz0)                     #断言HTTP响应
        A.biz_success(biz0)
        # 再用同一组凭据登录
        biz = auth_api.login(req["username"],req["password"])

        A.status_code(biz)                     #断言HTTP响应
        A.biz_success(biz)
        A.message_equal(biz.message, exp['message'])
        A.token_valida(biz.data)                #断言token存在且为JWT格式
        A.field_type(biz.data, "user_id", int)  # user_id 应为整数，防止返回字符串或 None

    @allure.story("Token测试")
    @pytest.mark.parametrize(
        "case",
        token_cases,
        ids=[c["title"] for c in token_cases],
    )
    def test_login_and_set_token(self, case,auth_api):
        """login_and_set_token：登录后 Token 自动注入"""
        allure.dynamic.title(case["title"])
        allure.dynamic.description(case.get("description", ""))

        req = case["request"]
        exp=case["expected"]
        if case.get('mark',0):
            if case["auto"]["pre_u"]:
                req["username"]=random_username(case["auto"]["pre_u"])
            if case["auto"]["vai_p"]:
                req["password"] = random_password()

        biz0 = auth_api.register(req["username"],req["password"])
        A.status_code(biz0)                     #断言HTTP响应
        A.biz_success(biz0)
        # login_and_set_token 与 login 的区别：成功后自动把 Token
        # 写进全局 client，后续请求无需手动带 Token
        biz = auth_api.login_and_set_token(req["username"],req["password"])
        A.status_code(biz)
        A.biz_success(biz)
        # 登录后可以直接访问受保护接口
        # 这是验证"Token 注入生效"的关键：get_me 需要有效 Token，
        # 若注入失败会因未授权而失败
        biz_me = auth_api.get_me()
        A.status_code(biz_me)
        A.biz_success(biz_me)
        A.field_equal(biz_me.data, "username", req["username"])  # /me 应返回登录者自己的用户名


@pytest.mark.p1
@allure.epic("API自动化测试")
@allure.feature("认证/登录模块")
class TestLoginAbnormal:
    """边界值+注册登录异常场景（P1）

    P1 = 重要但非冒烟。异常场景验证服务端校验逻辑：
    非法请求应失败且不产生副作用。
    """

    @allure.story("数据驱动-边界值+异常注册测试")
    @pytest.mark.parametrize(
        "case",
        register_only_cases,
        ids=[c["title"] for c in register_only_cases],
    )
    def test_false_register(self, case,auth_api):
        """注册异常情况"""
        allure.dynamic.title(case["title"])
        allure.dynamic.description(case.get("description", ""))
        req = case["request"]
        exp=case["expected"]
        #case['mark']:标记是否需要随机生成,用get()获取，并给初始值，否则会报错
        if case.get('mark',0):
            if case["auto"]["len_u"]:
                req["username"]=radom_username_len(case["auto"]["len_u"])
            if case["auto"]["len_p"]:
                req["password"] = random_password_len(case["auto"]["len_p"])

        biz = auth_api.register(req["username"],req["password"])

        A.status_code(biz,exp["http_status"])  # 断言HTTP响应
        if biz.message:
            A.message_equal(biz.message,exp["message"])
        if biz.detail:
            A.detail_equal(biz.detail, exp["detail"])


    @allure.story("数据驱动-异常登录测试")
    @pytest.mark.parametrize(
        "case",
        login_only_cases,
        ids=[c["title"] for c in login_only_cases],
    )
    def test_false_login(self, case,auth_api):
        """登录异常情况测试"""

        allure.dynamic.title(case["title"])
        allure.dynamic.description(case.get("description", ""))
        req = case["request"]
        exp=case["expected"]
        # 错误密码登录（Mock 返回 400）
        # 用户名存在但密码错误 → 仍应拒绝，防止暴力破解
        biz = auth_api.login(req["username"],req["password"])
        A.status_code(biz,exp["http_status"])  # 断言HTTP响应
        A.detail_equal(biz.detail, exp["detail"])

@pytest.mark.p1
@allure.epic("API自动化测试")
@allure.feature("认证/登录模块")
@allure.story("Token测试")
class TestTokenExpired:
    """Token 过期场景（P1）

    验证受保护接口对过期 Token 的防护：
    过期 Token 访问 /me 应被 401 拒绝，而不是返回用户数据。
    """

    @pytest.mark.parametrize(
        "case",
        token_expired_cases,
        ids=[c["title"] for c in token_expired_cases],
    )
    def test_expired_token_access(self, case,auth_api):
        """使用过期 Token 访问受保护接口"""
        allure.dynamic.title(case["title"])
        allure.dynamic.description(case.get("description", ""))

        exp = case["expected"]
        if case.get("request",0):
            req = case["request"]
            if case.get('mark',0):
                if case["auto"]["pre_u"]:
                    req["username"]=random_username(case["auto"]["pre_u"])
                if case["auto"]["vai_p"]:
                    req["password"] = random_password()

            biz0 = auth_api.register(req["username"],req["password"])
            A.status_code(biz0)                     #断言HTTP响应
            A.biz_success(biz0)

            # 获取过期 Token
            # Mock 服务提供专门的接口生成一个"已过期"的 Token，用于测试 401 分支
            biz = auth_api.get_expired_token(req["username"])
            A.status_code(biz)
            A.biz_success(biz)
            expired_token = biz.data["token"]
        else:
            expired_token = case["expired_token"]

        # 设置过期 Token 后访问受保护接口
        # 直接操作全局 client，把过期 Token 强行注入后续请求
        from common.http_client import client
        client.set_token(expired_token)

        # 应该返回 401 或非 0 code
        biz_me = auth_api.get_me()
        # Mock 服务对过期 Token 返回 401（HTTP 异常），所以 biz_me 的 success 为 False
        # 断言"两个条件至少一个成立"：业务码非 0，或 HTTP 非 200，
        # 只要任一为真即说明请求被拒，防止过期 Token 通过校验
        A.status_code(biz_me,exp["http_status"])  # 断言HTTP响应
        A.detail_equal(biz_me.detail, exp["detail"])

        # teardown：清掉过期 Token，避免污染同一进程内后续用例
        client.clear_token()
