"""
搜索功能 UI 自动化测试

覆盖场景：
1. 登录后查看商品列表
2. 搜索商品
3. 搜索无结果

与 fixtures 的配合：page / login_page / home_page 来自 testcases/web/conftest.py。
商品数据通过 common.http_client 的 client 以 API 方式批量造数（比 UI 操作快且稳），
造数时临时 set_token、结束后 clear_token，避免污染后续请求。
UI 层只断言页面展示（商品数量/名称/空状态），不校验业务码。
"""

import pytest


@pytest.mark.p1
@pytest.mark.web
class TestSearchFlow:
    """商品搜索流程

    标记说明：p1 = 重要功能；web = UI 分组。
    每个用例都自建独立用户和商品数据，用例之间互不依赖。
    """

    def test_product_list_after_login(self, page, login_page, home_page):
        """登录后首页显示商品列表"""
        # 先通过 API 注册+登录，然后将 token 注入 localStorage
        # 注：这里用 client.post 的返回对象直接取 token（biz.data["token"]）
        from common.http_client import client
        from utils.data_generator import random_username
        username = random_username("web_search")
        password = "Test1234"

        biz = client.post("/api/auth/register", json={
            "username": username, "password": password
        })
        token = biz.data["token"]   # 注册返回体里直接带 token，无需再调登录接口

        # 创建一些商品
        # set_token → 造数请求自动携带鉴权头；造完立即 clear_token 防泄漏
        client.set_token(token)
        client.post("/api/product/create", json={
            "name": "Web测试商品A", "price": 99.0, "stock": 50
        })
        client.post("/api/product/create", json={
            "name": "Web测试商品B", "price": 199.0, "stock": 30
        })
        client.post("/api/product/create", json={
            "name": "iPhone 15", "price": 5999.0, "stock": 10
        })
        client.clear_token()

        # 通过 Web 登录
        # 走真实 UI 登录链路，验证前端把 token 存入 localStorage 后首页能正常拉取商品
        login_page.goto()
        login_page.login(username, password)
        login_page.wait_for_redirect()

        # 验证商品列表非空
        # >=3：因为之前可能有别的用例留下的商品，只断言下限而非精确数量
        assert home_page.get_product_count() >= 3, "首页应显示至少 3 个商品"

    def test_search_product(self, page, login_page, home_page):
        """搜索商品"""
        from common.http_client import client
        from utils.data_generator import random_username
        username = random_username("web_s2")
        password = "Test1234"

        biz = client.post("/api/auth/register", json={
            "username": username, "password": password
        })
        token = biz.data["token"]
        client.set_token(token)
        # 造两个关键词可区分的商品："华为" 能命中其一
        client.post("/api/product/create", json={
            "name": "华为Mate 60 Pro", "price": 6999.0, "stock": 20
        })
        client.post("/api/product/create", json={
            "name": "小米14 Ultra", "price": 4999.0, "stock": 30
        })
        client.clear_token()

        # Web 登录
        login_page.goto()
        login_page.login(username, password)
        login_page.wait_for_redirect()

        # 搜索 "华为"
        home_page.search("华为")                       # Page Object：填搜索框 + 触发搜索
        names = home_page.get_product_names()          # 拿到结果列表的所有商品名
        # any()：只要有一条结果含"华为"即通过；失败时打印完整 names 便于排查
        assert any("华为" in n for n in names), f"搜索结果应包含华为: {names}"

    def test_search_no_result(self, page, login_page, home_page):
        """搜索无结果"""
        from common.http_client import client
        from utils.data_generator import random_username
        username = random_username("web_s3")
        password = "Test1234"

        biz = client.post("/api/auth/register", json={
            "username": username, "password": password
        })
        token = biz.data["token"]
        client.set_token(token)
        client.clear_token()   # 本用例无需造商品数据：新用户本身就没有任何商品

        login_page.goto()
        login_page.login(username, password)
        login_page.wait_for_redirect()

        # 用几乎不可能命中的关键词搜索
        home_page.search("不存在的商品XYZ123")
        # 无结果时应显示"暂无商品"
        # is_empty() 检查页面空状态提示，而不是商品数为 0 的其他表现
        assert home_page.is_empty(), "搜索无结果应显示空状态"
