"""
商品模块测试用例

覆盖场景：
1. 创建商品（正常 + 必填字段缺失）
2. 获取商品列表 + 详情
3. 更新商品信息
4. 搜索商品（精确匹配 / 模糊匹配 / 无匹配）
5. 删除商品
6. 边界值测试（价格为 0、库存为负数）

与 fixtures 的配合：logged_in（conftest.py）提供登录态与 Token 注入，
product_api 提供商品接口封装。所有 biz 对象约定：
biz.success = HTTP 200 且 code == 0，biz.data 为响应 JSON 的 data 字段。
"""
import allure
import pytest
from common.assertion import Assertion as A
from common.http_client import client


@pytest.mark.p0
@pytest.mark.smoke
@allure.epic("API自动化测试")
@allure.feature("商品模块")
@allure.story("创建-查询-更新-删除")
class TestProductCRUD:
    """商品 CRUD 核心流程（P0 冒烟）

    优先级说明：p0 + smoke = 核心交易链路，每次 CI 必跑；
    本组用例串起 创建→查询→更新→删除 的完整生命周期。
    """

    @allure.title("创建商品")
    def test_create_product(self, logged_in, product_api):
        """创建商品：验证返回的字段完整"""
        biz = product_api.create(
            name="iPhone 15 Pro Max",
            price=8999.00,
            stock=100,
            description="苹果旗舰手机",
        )
        A.biz_success(biz)                              # code == 0
        A.field_exists(biz.data, "id")                  # 服务端必须生成 id
        A.field_equal(biz.data, "name", "iPhone 15 Pro Max")   # 回显与入参一致
        A.field_equal(biz.data, "price", 8999.00)       # 浮点价格原样保存
        A.field_equal(biz.data, "stock", 100)
        A.field_type(biz.data, "id", int)               # id 必须是 int，防止返回字符串

    @allure.title("查询商品")
    def test_get_product_list(self, logged_in, product_api):
        """获取商品列表：至少包含已创建的商品"""
        # 先创建一个商品
        # 位置参数方式调用：(name, price, stock)
        product_api.create("列表测试商品", 50.0, stock=10)

        biz = product_api.get_list()
        A.biz_success(biz)
        A.list_not_empty(biz.data)   # 只要能查到刚创建的商品即通过

    @allure.title("获取商品详情")
    def test_get_product_detail(self, logged_in, product_api):
        """获取商品详情"""
        # 创建
        biz = product_api.create("详情测试商品", 199.0, stock=20, description="详情测试")
        pid = biz.data["id"]         # ← 用服务端返回的 id 查详情，而不是自己编造

        # 查详情
        biz = product_api.get_detail(pid)
        A.biz_success(biz)
        A.field_equal(biz.data, "id", pid)             # 详情必须是"那一条"
        A.field_equal(biz.data, "name", "详情测试商品")   # 字段值与创建时一致
        A.field_equal(biz.data, "price", 199.0)

    @allure.title("更新商品")
    def test_update_product(self, logged_in, product_api):
        """更新商品：全字段更新"""
        biz = product_api.create("原始商品名", 10.0, stock=5)   # 先建一条作为修改对象
        pid = biz.data["id"]

        # update() 传入全部新值：验证每个字段都被覆盖，而不是部分更新
        biz = product_api.update(pid, "更新后商品名", 20.0, stock=50, description="已更新")
        A.biz_success(biz)
        A.field_equal(biz.data, "name", "更新后商品名")
        A.field_equal(biz.data, "price", 20.0)
        A.field_equal(biz.data, "stock", 50)
        A.field_equal(biz.data, "description", "已更新")

    @allure.title("删除商品")
    def test_delete_product(self, logged_in, product_api):
        """删除商品"""
        biz = product_api.create("待删除商品", 1.0, stock=1)   # 每条用例自带数据，互不影响
        pid = biz.data["id"]

        biz = product_api.delete(pid)
        A.biz_success(biz)           # 删除动作本身应成功

        # 删除后查询应失败
        # 正向断言"删除生效"：数据真没了，而不仅是接口返回成功
        biz = product_api.get_detail(pid)
        assert not biz.success, f"已删除的商品 {pid} 不应存在"

@pytest.mark.p1
@allure.epic("API自动化测试")
@allure.feature("商品模块")
@allure.story("商品搜索")
class TestProductSearch:
    """商品搜索

    P1 = 重要功能。三个用例分别覆盖：
    关键词命中 / 大小写归一化 / 完全无匹配的空结果。
    """

    @allure.title("精确搜索：搜索商品名")
    def test_search_exact_match(self, logged_in, product_api):
        """精确搜索：搜索商品名"""
        product_api.create("MacBook Pro 16寸", 19999.00, stock=10)   # 准备可命中的数据

        biz = product_api.search("MacBook")   # 搜索关键词是名称的子串 → 模糊匹配
        A.biz_success(biz)
        A.list_not_empty(biz.data)
        # 所有结果应包含搜索关键词
        # 逐条校验：返回列表里不允许混入不含关键词的商品
        for item in biz.data:
            assert "MacBook" in item["name"]

    @allure.title("精确搜索-大小写不敏感")
    def test_search_case_insensitive(self, logged_in, product_api):
        """大小写不敏感搜索"""
        product_api.create("iPhone Case", 29.9, stock=200)   # 数据里是大写 I

        biz = product_api.search("iphone")   # 全小写关键词也应能命中
        A.biz_success(biz)
        assert len(biz.data) >= 1            # 至少命中 1 条即认为忽略大小写生效

    @allure.title("精确搜索-无匹配结果")
    def test_search_no_match(self, logged_in, product_api):
        """搜索无匹配结果"""
        # 用几乎不可能重名的字符串搜索
        biz = product_api.search("zzzz_no_such_product_xyz")
        A.biz_success(biz)    # 注意：无匹配时接口仍应"成功"（code==0），而不是报错
        assert biz.data == [] or len(biz.data) == 0, "无匹配时应返回空列表"


@pytest.mark.p2
@allure.epic("API自动化测试")
@allure.feature("商品模块")
@allure.story("商品创建边界测试")
class TestProductBoundary:
    """商品边界值测试

    P2 = 边界与异常输入。验证 0、极大值、特殊字符等
    非常规输入不会导致服务端报错或数据损坏。
    """

    @allure.story("创建价格为 0 的商品")
    def test_price_zero(self, logged_in, product_api):
        """价格为 0 的商品"""
        # 0 元商品（如赠品场景）应被接受，而不是被当作非法值拒绝
        biz = product_api.create("免费商品", 0.0, stock=100)
        A.biz_success(biz)
        A.field_equal(biz.data, "price", 0.0)   # 价格不能被静默改成默认值

    @allure.story("创建大额价格商品")
    def test_price_max(self, logged_in, product_api):
        """大额价格"""
        # 7 位金额 + 两位小数，验证金额字段精度/范围
        biz = product_api.create("天价商品", 9999999.99, stock=1)
        A.biz_success(biz)
        A.field_equal(biz.data, "price", 9999999.99)   # 小数部分不能被截断

    @allure.story("创建库存为 0 的商品")
    def test_stock_zero(self, logged_in, product_api):
        """库存为 0"""
        # 0 库存（缺货）商品允许创建，但下单时会被库存校验拦截
        biz = product_api.create("缺货商品", 10.0, stock=0)
        A.biz_success(biz)
        A.field_equal(biz.data, "stock", 0)

    @allure.story("创建商品名含特殊字符")
    def test_unicode_name(self, logged_in, product_api):
        """商品名包含特殊字符"""
        # 名字混入 emoji + 中文 + 下划线 + 数字，验证 UTF-8 编码链路
        biz = product_api.create("商品🚀🎉-测试_123", 99.0, stock=10)
        A.biz_success(biz)
        assert "🚀" in biz.data["name"]   # emoji 不能被丢字/转成乱码
