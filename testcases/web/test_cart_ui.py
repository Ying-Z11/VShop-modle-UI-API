"""
购物车 UI 自动化测试

覆盖场景：
1. 购物车页面加载
2. 购物车为空状态
3. 购物车有商品时的展示

与 fixtures 的配合：page / cart_page 来自 testcases/web/conftest.py。
与 search 用例不同，本文件采用"直接注入 localStorage"的方式模拟登录态：
先 page.goto("/login.html")（同源页面，获得操作 localStorage 的权限），
再用 page.evaluate 写入 token / cart 数据，跳过 UI 登录流程，
聚焦验证购物车页面本身的渲染逻辑。
"""

import pytest


@pytest.mark.p2
@pytest.mark.web
class TestCartUI:
    """购物车页面 UI 测试

    标记说明：p2 = 一般优先级（页面展示类验证）；
    web = UI 分组，可被 -m 过滤。
    购物车数据存于前端 localStorage（键名 "cart"），
    因此可以直接注入数据来构造各种购物车状态。
    """

    def test_cart_page_loads(self, page, cart_page):
        """购物车页面正常加载"""
        # 先通过 API 注册并登录，注入 token 到 localStorage
        from common.http_client import client
        from utils.data_generator import random_username
        username = random_username("web_cart")
        password = "Test1234"

        biz = client.post("/api/auth/register", json={
            "username": username, "password": password
        })
        token = biz.data["token"]

        # 将 token 写入 localStorage（模拟登录）
        # 必须先 goto 同源页面：Playwright 的 evaluate 只能在已加载的页面上执行，
        # 否则 localStorage 不可访问
        page.goto("/login.html")
        page.evaluate(f"localStorage.setItem('token', '{token}')")

        # 访问购物车页
        # 此时页面 JS 会从 localStorage 读取 token 作为鉴权凭据
        cart_page.goto()
        assert "VShop" in cart_page.get_title()   # 页面加载成功的基本标志

    def test_empty_cart(self, page, cart_page):
        """购物车为空状态"""
        from common.http_client import client
        from utils.data_generator import random_username
        username = random_username("web_empty")
        password = "Test1234"

        biz = client.post("/api/auth/register", json={
            "username": username, "password": password
        })
        token = biz.data["token"]

        # 新注册用户从未写入过 "cart" 键 → 天然就是空购物车场景
        page.goto("/login.html")
        page.evaluate(f"localStorage.setItem('token', '{token}')")

        cart_page.goto()
        # 断言一：页面应渲染空状态提示（如"购物车是空的"）
        assert cart_page.is_empty(), "新用户购物车应为空"
        # 断言二：空购物车时结算按钮必须禁用，防止用户对空单结算
        assert not cart_page.is_checkout_enabled(), "空购物车结算按钮应禁用"

    def test_cart_with_items(self, page, cart_page):
        """购物车有商品时正常展示"""
        from common.http_client import client
        from utils.data_generator import random_username
        username = random_username("web_cart2")
        password = "Test1234"

        biz = client.post("/api/auth/register", json={
            "username": username, "password": password
        })
        token = biz.data["token"]

        # 注入 token 和购物车数据
        # 直接伪造 localStorage["cart"]，无需真实下单即可构造"有商品"的状态，
        # 2 条明细：商品A×2（99 元）、商品B×1（50 元）
        page.goto("/login.html")
        cart_data = [
            {"id": 1, "name": "商品A", "price": 99.0, "quantity": 2},
            {"id": 2, "name": "商品B", "price": 50.0, "quantity": 1},
        ]
        import json
        # json.dumps 把 Python list 序列化为 JSON 字符串，嵌入 JS 代码里执行
        page.evaluate(f"""
            localStorage.setItem('token', '{token}');
            localStorage.setItem('cart', '{json.dumps(cart_data)}');
        """)

        cart_page.goto()   # 购物车页 JS 读取注入的 cart 数据并渲染
        # 断言一：明细条数 == 注入的 2 条
        assert cart_page.get_item_count() == 2, "购物车应有 2 件商品"
        # 断言二：非空购物车时结算按钮应可用
        assert cart_page.is_checkout_enabled(), "有商品时结算按钮应启用"
        # 断言三：页面能看到"商品A"的名字（str() 兜底防止返回 None 报类型错）
        assert "商品A" in str(cart_page.get_item_names())
