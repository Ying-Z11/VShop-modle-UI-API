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
import hashlib
from common.assertion import Assertion as A
from common.allure_helper import step, case_param
from data.data_load import load_test_data
from common.db_utils import db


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
    def test_register_manager(self, auth_api):
        """管理员注册
        失败会在allure报告中看到断言细节：pytest 与 allure-pytest 插件的默认行为
        即assert 条件（massage）--massage会出现在Allure中
        用例里 A.biz_success(biz)
          → assert 失败，抛 AssertionError("业务响应失败\n 期望...\n 实际...\n 消息:")
          → pytest 记录该用例 failed（captured exception）
          → allure_pytest 在 pytest_runtest_makereport 阶段把它写进 reports/allure/<uuid>-result.json
          → Allure 前端读取 statusDetails.message 展示在失败详情顶部
        """
        biz=auth_api.register("Test", '123456')
        A.biz_success(biz)
        #
        # assert 1

    #可以写个函数在assertion里面，判断excepted里面有什么直接判断什么
    # def assert_excepted(self):
    #     pass

    @allure.story("注册/登录正向测试")
    @pytest.mark.parametrize(
        "case",
        register_cases,
        ids=[c["title"] for c in register_cases],
    )
    def test_register_success(self, case,auth_api,prepared_case ):
        """正常注册：用户名+密码+邮箱+手机号"""
        #prepared_case ：将request内容按需求处理
        #pytest 会在用例执行前调用这个 fixture，
        #并把返回值（处理后的 case 字典）塞进同名参数。

    #-----和后面根据长度生成u\p 通过case.get("auto","")解决----------
        allure.dynamic.title(case["title"])
        allure.dynamic.description(case.get("description", ""))
        case_param(case)          # 写入唯一参数，防止 Allure 把 N 条数据行合并成 1 条
        req = case["request"]
        exp = case["expected"]

        with step(f"执行注册"):
            biz = auth_api.register(req["username"],req["password"])
        #根据yaml 用例excepted内容断言
        A.assert_excepted(biz,exp)
        A.token_valida(biz.data)                #断言token存在且为JWT格式
        A.field_type(biz.data, "user_id", int)  # user_id 应为整数，防止返回字符串或 None

        #---------校验users表：已新增用户且密码是哈希而非明文----------
        # 把密码加密再与数据库对比
        req["password"] = hashlib.md5(req["password"].encode()).hexdigest()
        user_row = db.execute_query_one(
            "SELECT username,password FROM users WHERE username = %s",
            (req["username"],),
        )
        A.db_consistency(req,user_row)

    @allure.story("注册/登录正向测试")
    @pytest.mark.parametrize(
        "case",
        reg_login_cases,
        ids=[c["title"] for c in reg_login_cases],
    )
    def test_login_success(self, case,auth_api,prepared_case):
        """正常登录：注册后立即登录"""
        allure.dynamic.title(case["title"])
        allure.dynamic.description(case.get("description", ""))
        case_param(case)          # 写入唯一参数，防止 Allure 把 N 条数据行合并成 1 条

        req = case["request"]
        exp=case["expected"]

        with step(f"1.注册"):
            biz0 = auth_api.register(req["username"],req["password"])
        #确保注册成功
        A.status_code(biz0)                     #断言HTTP响应
        A.biz_success(biz0)
        # 再用同一组凭据登录
        with step(f"2.登录"):
            biz = auth_api.login(req["username"],req["password"])

        A.assert_excepted(biz,exp)
        A.token_valida(biz.data)                #断言token存在且为JWT格式
        A.field_type(biz.data, "user_id", int)  # user_id 应为整数，防止返回字符串或 None

    @allure.story("Token测试")
    @pytest.mark.parametrize(
        "case",
        token_cases,
        ids=[c["title"] for c in token_cases],
    )
    def test_login_and_set_token(self, case,auth_api,prepared_case):
        """login_and_set_token：登录后 Token 自动注入"""
        allure.dynamic.title(case["title"])
        allure.dynamic.description(case.get("description", ""))
        case_param(case)          # 写入唯一参数，防止 Allure 把 N 条数据行合并成 1 条

        req = case["request"]
        exp=case["expected"]

        with step(f"1.注册"):
            biz0 = auth_api.register(req["username"],req["password"])
        A.status_code(biz0)                     #断言HTTP响应
        A.biz_success(biz0)
        # login_and_set_token 与 login 的区别：成功后自动把 Token
        # 写进全局 client，后续请求无需手动带 Token
        with step(f"2.登录"):
            biz = auth_api.login_and_set_token(req["username"],req["password"])
        A.status_code(biz)
        A.biz_success(biz)
        # 登录后可以直接访问受保护接口
        # 这是验证"Token 注入生效"的关键：get_me 需要有效 Token，
        # 若注入失败会因未授权而失败
        with step(f"3.访问受保护接口"):
            biz_me = auth_api.get_me()
        A.assert_excepted(biz_me,exp)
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
    def test_false_register(self, case,auth_api,prepared_case):
        """注册异常情况"""
        allure.dynamic.title(case["title"])
        allure.dynamic.description(case.get("description", ""))
        case_param(case)          # 写入唯一参数，防止 Allure 把 N 条数据行合并成 1 条

        req = case["request"]
        exp=case["expected"]
        biz = auth_api.register(req["username"],req["password"])
        #根据yaml 用例excepted内容断言
        A.assert_excepted(biz,exp)


    @allure.story("数据驱动-异常登录测试")
    @pytest.mark.parametrize(
        "case",
        login_only_cases,
        ids=[c["title"] for c in login_only_cases],
    )
    def test_false_login(self, case,auth_api,prepared_case):
        """登录异常情况测试"""
        allure.dynamic.title(case["title"])
        allure.dynamic.description(case.get("description", ""))
        case_param(case)          # 写入唯一参数，防止 Allure 把 N 条数据行合并成 1 条

        req = case["request"]
        exp=case["expected"]
        # 错误密码登录（Mock 返回 400）
        # 用户名存在但密码错误 → 仍应拒绝，防止暴力破解
        biz = auth_api.login(req["username"],req["password"])
        A.assert_excepted(biz,exp)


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
    def test_expired_token_access(self, case,auth_api,prepared_case):
        """使用过期 Token 访问受保护接口"""
        allure.dynamic.title(case["title"])
        allure.dynamic.description(case.get("description", ""))
        case_param(case)          # 写入唯一参数，防止 Allure 把 N 条数据行合并成 1 条

        req = case.get("request")
        exp = case["expected"]
        if case.get("request"):
            with step(f"1.注册"):
                biz0 = auth_api.register(req["username"],req["password"])
            A.status_code(biz0)                     #断言HTTP响应
            A.biz_success(biz0)
            # 获取过期 Token
            # Mock 服务提供专门的接口生成一个"已过期"的 Token，用于测试 401 分支
            with step(f"2.使用注册账号获取过期token"):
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

        # 应该返回 401
        with step(f"使用过期/无效token访问受保护接口"):
            biz_me = auth_api.get_me()
        # Mock 服务对过期 Token 返回 401（HTTP 异常）
        A.assert_excepted(biz_me,exp)
        # teardown：清掉过期 Token，避免污染同一进程内后续用例
        client.clear_token()
