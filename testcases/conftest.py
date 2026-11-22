"""接口测试 fixtures 与 Hook

本文件是 pytest 的 conftest.py：pytest 会在收集测试时自动加载它，
不需要任何 import。testcases/ 目录下的所有测试（含 api/ 与 web/ 子目录）
都可以直接使用这里定义的 fixture。

包含三类内容：
1. API 对象 fixture：把 apis/ 层封装好的接口对象注入给测试方法；
2. logged_in fixture：注册新用户 → 登录 → Token 注入 HTTP 客户端，
   为需要"已登录状态"的测试提供前置条件；
3. pytest hook：在用例失败时把异常信息附加到 Allure 报告（当前为预留）。
"""

import pytest
import sys
import os
import time
from uuid import uuid4
from utils.data_generator import random_username, random_password,radom_username_len,random_password_len


# 确保项目根目录可导入（当从 testcases/ 目录执行时）
# __file__ = testcases/conftest.py → dirname 两次得到项目根目录 D:\Code\vshop-autotest
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# "os.path.dirname(os.path.dirname('.../testcases/conftest.py'))" → "D:/Code/vshop-autotest"
if PROJECT_ROOT not in sys.path:
    # 插到 sys.path[0]，保证优先于 site-packages，从而能 import common/apis/utils 包
    sys.path.insert(0, PROJECT_ROOT)

from common.http_client import client          # 全局单例 HTTP 客户端（带 Token 注入）
from common.assertion import Assertion as A    # 六层断言封装（业务码/字段/列表/DB 等）
from utils.data_generator import random_username, random_email, random_mobile  # 随机测试数据生成器
from apis.login_api import AuthApi             # 认证接口：注册/登录/获取当前用户
from apis.user_api import UserApi              # 用户接口：列表/更新/删除
from apis.product_api import ProductApi        # 商品接口：CRUD/搜索
from apis.order_api import OrderApi            # 订单接口：创建/查询/取消
from apis.upload_api import FileApi            # 文件接口：上传/下载
from config.settings import settings           # 多环境配置（管理员账号等）
from common.logger import log


# ================================================================
# API 对象 fixture（每个测试类共享）
# ================================================================
# scope="class"：对象在同一个测试类内只创建一次，
# 这些 API 对象是无状态的（Token 存在全局 client 里），共享是安全的，
# 同时避免每个用例重复实例化，加快执行速度。

@pytest.fixture(scope="class")
def auth_api():
    """认证 API 对象：提供 register / login / get_me 等方法"""
    return AuthApi()


@pytest.fixture(scope="class")
def user_api():
    """用户 API 对象：提供用户列表 / 更新 / 删除"""
    return UserApi()


@pytest.fixture(scope="class")
def product_api():
    """商品 API 对象：提供商品 CRUD / 搜索"""
    return ProductApi()


@pytest.fixture(scope="class")
def order_api():
    """订单 API 对象：提供下单 / 订单查询 / 取消"""
    return OrderApi()


@pytest.fixture(scope="class")
def file_api():
    """文件 API 对象：提供文件上传 / 下载"""
    return FileApi()


# ================================================================
# 登录 fixture（scope="class"：同 class 内共享 Token）
# ================================================================
####实际测试，可以考虑直接用管理员账号
@pytest.fixture(scope="class")
def logged_in(auth_api,user_api):
    """
    注册新用户 → 登录 → 注入 Token

    scope="class"：同一类测试用例只执行一次登录
    yield 之后自动清理 Token

    Usage:
        class TestProduct:
            def test_xxx(self, logged_in, product_api):
                ...
    """
    # 每个类生成一套全新的随机用户信息，避免与其他类/历史数据冲突
    username = random_username("apitest")   # → 例如 "apitest_1712345678_ab3d"
    password = "Test123456"                 # 密码用固定值即可，无需随机
    email = random_email("apitest")         # → 例如 "apitest_xxx@test.com"
    phone = random_mobile()                 # → 例如 "13812345678"

    # 注册
    # register() 返回 Assertion 包装的响应对象（biz），
    # biz.success 为 True 表示 HTTP 200 且业务码 code == 0
    biz = auth_api.register(username, password, email=email, phone=phone)
    assert biz.success, f"登录 fixture 注册失败: {biz.message}"

    # 登录
    # login_and_set_token() 在登录成功后把返回的 Token 写入全局 client，
    # 之后该类里所有 API 调用都会自动带上 Authorization 头
    biz = auth_api.login_and_set_token(username, password)
    assert biz.success, f"登录 fixture 登录失败: {biz.message}"

    # 将用户信息返回给测试用例
    # 测试方法里的 logged_in 参数就是下面这个 dict，
    # 例如 logged_in["user_id"] 可拿到本次登录用户的 ID
    user_info = {
        "username": username,
        "password": password,
        "email": email,
        "phone": phone,
        "token": biz.data["token"],    # 登录接口返回的 JWT Token
        "user_id": biz.data["user_id"],
    }

    # yield 之前的代码是 setup，yield 返回值交给测试方法；
    # yield 之后的代码是 teardown，类内所有用例跑完后执行
    yield user_info
    #新增--------
    #增加删除生成的随机用户
    user_api.delete(biz.data["user_id"])
    #-----------------------
    # teardown：清除 Token
    # 防止下一个测试类复用残留 Token 造成用例间状态污染
    client.clear_token()

# ================================================================
# 管理员身份 fixture（scope="session"：整个会话只登录一次）
# ================================================================

@pytest.fixture(scope="session")
def admin_client():
    """管理员身份的独立 HTTP 客户端

    为什么单独建一个 client，而不是复用全局 client：
    - 全局 client 的 Token 会被 logged_in 等 fixture 反复改写，
      管理员 Token 需要在整个会话期间保持稳定；
    - 独立实例让"普通用户"和"管理员"两个身份互不干扰，
      用例切身份时不用再 login_and_set_token("Test", ...) 污染全局 Token。

    账号来源：config/<env>.yaml 的 admin.username / admin.password，
    取不到时回退到 Mock 环境默认账号 Test/123456。
    """
    from common.http_client import HttpClient

    admin_user = settings.get("admin.username", "Test")
    admin_pwd = settings.get("admin.password", "123456")

    c = HttpClient()
    api = AuthApi(client=c)

    biz = api.login_and_set_token(admin_user, admin_pwd)
    if not biz.success:
        # Mock 环境允许自助注册；真实项目应去掉这段，由环境准备阶段建号
        log.warning("管理员 {} 登录失败({})，尝试自动注册", admin_user, biz.detail or biz.message)
        api.register(admin_user, admin_pwd)
        biz = api.login_and_set_token(admin_user, admin_pwd)

    assert biz.success, (
        f"管理员登录失败: code={biz.code}, message={biz.message}, detail={biz.detail}\n"
        f"请检查配置 admin.username / admin.password"
    )

    yield c

    # session 结束时清理 Token，避免残留
    c.clear_token()


@pytest.fixture(scope="session")
def admin_user_api(admin_client):
    """管理员视角的用户接口：可查询整个用户列表、删除任意用户

    用法:
        def test_xxx(self, admin_user_api):
            biz = admin_user_api.get_list()      # 以管理员身份查列表
            admin_user_api.delete(user_id)       # 以管理员身份删用户
    """
    return UserApi(client=admin_client)

# @pytest.fixture
# def user_client():
#     from common.http_client import HttpClient
#     c = HttpClient()
#     #uuid4()基于随机数生成一个随机uuid（如550e8400-e29b-41d4-a716-446655440000）
#     #.hex->去掉连字符  uuid4().hex[:6]->取 UUID 的十六进制字符串前 6 位，生成一个短随机标识符
#     username = f"auto_{uuid4().hex[:6]}" + "_" + f"{int(time.time() * 1000):x}"[-6:]  # 每次唯一
#     AuthApi(client=c).register(username, "Test123456")
#     AuthApi(client=c).login_and_set_token(username, "Test123456")
#     yield c
#     # teardown：注销/删除测试账号，或打标记由定时任务清理


# ================================================================
# 测试数据 fixture
# ================================================================

@pytest.fixture(scope="function")
def test_product_data():
    """生成随机商品数据

    scope="function"：每个测试函数都重新生成一份，
    保证商品名不重复。测试方法通过参数注入后可直接作为下单数据。
    """
    return {
        # random_username('') 生成随机串，取前 8 位拼进商品名避免重名
        "name": f"测试商品-{random_username('')[:8]}",
        "price": 99.99,
        "stock": 100,
        "description": "自动化测试生成的商品",
    }

@pytest.fixture(scope="function")
def prepared_case(case:dict):
    req = case.get("request")
    # case['mark']:标记是否需要随机生成,用get()获取，并给初始值，否则会报错
    if req:
        if case.get('mark'):
            # 用get防止不存在这个键时报错
            if case["auto"].get("pre_u"):
                req["username"] = random_username(case["auto"]["pre_u"])
            if case["auto"].get("vai_p"):
                req["password"] = random_password()
            if case["auto"].get("len_u"):
                req["username"] = radom_username_len(case["auto"]["len_u"])
            if case["auto"].get("len_p"):
                req["password"] = random_password_len(case["auto"]["len_p"])
    return case
# ================================================================
# Hook：失败时记录额外信息
# ================================================================

@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """测试结束后将异常信息写入 Allure

    hookwrapper=True：以"包装器"方式拦截 pytest 生成测试报告的过程；
    yield 拿到的是真实的 Report 对象（outcome），
    tryfirst=True 保证本 hook 先于其他同类 hook 执行。
    """
    outcome = yield                    # 暂停，让 pytest 先产出报告结果
    report = outcome.get_result()      # 拿到本次用例的报告对象

    # 只关心 call 阶段（真正执行测试函数的阶段）且失败的情况，
    # setup/teardown 阶段的失败不在此处理
    if report.when == "call" and report.failed:
        # 失败时可将异常信息附加到 Allure 报告
        # TODO：当前为预留位置，后续可用 allure.attach 记录异常堆栈/请求响应
        pass
