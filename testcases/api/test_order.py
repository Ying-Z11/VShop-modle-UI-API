"""
订单模块测试用例

覆盖场景：
1. 创建订单（单品 / 多品 / 库存不足）
2. 订单列表（仅看到自己的订单）
3. 订单详情
4. 取消订单
5. 订单金额计算验证
6. 库存扣减验证

与 fixtures 的配合：logged_in（conftest.py）提供登录态，
product_api 负责准备商品数据，order_api 执行下单/查询/取消。
除接口层断言外，本文件还引入 db（common/db_utils）做
数据库一致性校验——这是断言体系的最深层：接口返回值必须与真实落库数据一致。
"""

import pytest
from common.assertion import Assertion as A
from common.db_utils import db
import allure


@pytest.mark.p0
@pytest.mark.smoke
@allure.epic("API自动化测试")
@allure.feature("订单模块")
class TestOrderCreate:
    """订单创建核心流程（P0 冒烟）

    优先级说明：p0 + smoke = 下单主链路，CI 必跑。
    金额计算与库存扣减是交易系统的核心正确性指标。
    """
###########优化  商品能不能不创建，从数据库/查询列表中拿？创建的化数据每次都一样，数据库中会有同名商品
    @allure.story("创建订单")
    def test_create_single_item_order(self, logged_in, product_api, order_api):
        """创建单品订单"""
        # 准备商品
        biz = product_api.create("单品订单商品", 100.0, stock=50)   # 先有商品才能下单
        pid = biz.data["id"]

        # 创建订单
        # items 为列表结构，每项是 {"product_id": 商品id, "quantity": 数量}
        biz = order_api.create([{"product_id": pid, "quantity": 3}])
        A.biz_success(biz)              # code == 0，下单成功
        A.field_exists(biz.data, "id")  # 服务端必须返回订单号
        A.field_exists(biz.data, "items")  # 订单应包含明细列表
        # 验证总价 = 单价 × 数量
        expected_total = 100.0 * 3      # "100.0 * 3" → 300.0
        A.field_equal(biz.data, "total_price", expected_total)   # 金额不能算错
        A.field_equal(biz.data, "status", "pending")             # 新订单初始状态必须是 pending

        # 数据库一致性校验（第六层断言）：订单真实落库，金额/状态与接口一致
        # 直接用 SQL 查库，绕开接口缓存/序列化的干扰，验证最底层数据
        order_row = db.execute_query_one(
            "SELECT id, user_id, total_price, status FROM orders WHERE id = %s",
            (biz.data["id"],),           # %s 参数化占位符，防 SQL 注入
        )
        # 期望 dict 与实际 DB 行逐字段比对，user_id 必须等于当前登录用户
        A.db_consistency(
            {
                "id": biz.data["id"],
                "user_id": logged_in["user_id"],
                "total_price": expected_total,
                "status": "pending",
            },
            order_row,
        )
#断言值只断言商品总价？和状态
    @allure.story("创建订单")
    def test_create_multi_item_order(self, logged_in, product_api, order_api):
        """创建多品订单：验证总价 = 各商品价格 × 数量之和"""
        # 准备两个商品
        p1 = product_api.create("商品A", 50.0, stock=100)
        p2 = product_api.create("商品B", 30.0, stock=200)

        # 一次下单包含两个明细项
        biz = order_api.create([
            {"product_id": p1.data["id"], "quantity": 2},  # 50×2 = 100
            {"product_id": p2.data["id"], "quantity": 5},  # 30×5 = 150
        ])
        A.biz_success(biz)
        A.field_equal(biz.data, "total_price", 250.0)   # "100 + 150" → 250.0，多明细合计
        # 订单应包含 2 个 item
        A.list_length(biz.data["items"], 2)   # 明细条数必须与入参一致

        # 数据库一致性校验：多品订单总价/状态与接口一致
        order_row = db.execute_query_one(
            "SELECT total_price, status FROM orders WHERE id = %s",
            (biz.data["id"],),
        )
        A.db_consistency({"total_price": 250.0, "status": "pending"}, order_row)

    @allure.story("创建订单")
    def test_create_order_insufficient_stock(self, logged_in, product_api, order_api):
        """库存不足时创建订单应失败"""
        biz = product_api.create("稀缺商品", 10.0, stock=2)   # 只备 2 件库存
        pid = biz.data["id"]

        # 尝试购买超过库存的数量
        # 100 > 2，服务端必须拦截：防止超卖
        biz = order_api.create([{"product_id": pid, "quantity": 100}])
        assert not biz.success, "库存不足应该返回失败"


@pytest.mark.p1
@allure.epic("API自动化测试")
@allure.feature("订单模块")
@allure.story("订单查询")
class TestOrderQuery:
    """订单查询

    P1 = 重要功能。重点验证数据隔离：
    每个用户只能看到自己的订单（user_id 过滤）。
    """
    ###########优化  商品能不能不创建，从数据库/查询列表中拿？创建的化数据每次都一样，数据库中会有同名商品
    @allure.title("用户查询订单列表")
    def test_order_list_my_orders(self, logged_in, product_api, order_api):
        """订单列表：只包含当前用户的订单"""
        biz = product_api.create("订单列表测试商品", 10.0, stock=100)
        pid = biz.data["id"]

        # 创建订单
        # 目的：保证列表非空（否则无法区分"列表为空"与"过滤正确"）
        order_api.create([{"product_id": pid, "quantity": 1}])

        # 查列表
        biz = order_api.get_list()
        A.biz_success(biz)
        A.list_not_empty(biz.data)
        # 所有订单应属于当前用户
        # 逐条核对 user_id：任何一条他人订单都算数据隔离失败
        for order in biz.data:
            A.field_equal(order, "user_id", logged_in["user_id"])

    @allure.title("查询订单详情")
    def test_order_detail(self, logged_in, product_api, order_api):
        """订单详情：字段完整性"""
        biz = product_api.create("详情订单商品", 25.0, stock=50)
        pid = biz.data["id"]

        biz = order_api.create([{"product_id": pid, "quantity": 4}])   # 25×4
        oid = biz.data["id"]

        biz = order_api.get_detail(oid)
        A.biz_success(biz)
        A.field_equal(biz.data, "id", oid)                # 查到的必须是同一单
        A.field_equal(biz.data, "total_price", 100.0)  # 25×4 → 100.0
        A.field_exists(biz.data, "items")                 # 详情应带明细
        A.field_exists(biz.data, "created_at")            # 详情应带创建时间


@pytest.mark.p1
@pytest.mark.p1
@allure.epic("API自动化测试")
@allure.feature("订单模块")
@allure.story("订单取消")
class TestOrderCancel:
    """订单取消"""
    @allure.title("取消存在的订单")
    def test_cancel_order(self, logged_in, product_api, order_api):
        """取消订单后状态变为 cancelled"""
        biz = product_api.create("可取消商品", 15.0, stock=30)
        pid = biz.data["id"]

        biz = order_api.create([{"product_id": pid, "quantity": 1}])   # 先下一单
        oid = biz.data["id"]

        biz = order_api.cancel(oid)
        A.biz_success(biz)   # 取消动作本身应成功

        # 查询确认状态已变
        # 不能只信 cancel 的返回值，必须重新拉详情验证状态机流转
        biz = order_api.get_detail(oid)
        A.field_equal(biz.data, "status", "cancelled")
    @allure.title("取消不存在的订单")
    def test_cancel_nonexistent_order(self, order_api):
        """取消不存在的订单"""
        # 不依赖 logged_in：ID=99999 从未存在，接口应拒绝而不是误报成功
        biz = order_api.cancel(99999)
        assert not biz.success


@pytest.mark.p2
@pytest.mark.p1
@allure.epic("API自动化测试")
@allure.feature("订单模块")
@allure.story("库存扣减验证")
class TestOrderStockDeduction:
    """库存扣减验证

    P2 = 旁路正确性。下单不只生成订单，
    还必须同步扣减商品库存（接口层 + 数据库层双重验证）。
    """

    def test_stock_deducted_after_order(self, logged_in, product_api, order_api):
        """下单后库存正确减少"""
        biz = product_api.create("库存测试商品", 10.0, stock=50)
        pid = biz.data["id"]
        initial_stock = biz.data["stock"]   # → 50，记下初始库存做差值基准

        # 下单买 10 件
        order_api.create([{"product_id": pid, "quantity": 10}])

        # 查询商品，库存应减少 10
        # "50 - 10" → 40；接口层返回的库存必须等于初始值减购买量
        biz = product_api.get_detail(pid)
        A.field_equal(biz.data, "stock", initial_stock - 10)

        # 数据库一致性校验：库存扣减真正落库
        # 接口显示对了还不够，必须确认 DB 里的 stock 也是 40，
        # 排除"接口返回内存值、DB 实际没扣"的假一致
        product_row = db.execute_query_one(
            "SELECT id, stock FROM products WHERE id = %s",
            (pid,),
        )
        A.db_consistency({"id": pid, "stock": initial_stock - 10}, product_row)
