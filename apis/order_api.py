"""订单 API 封装：创建、查询、取消

本文件封装 Mock 服务的订单管理接口（OrderApi），
对应服务端路由前缀 /api/order 下的：

    POST /api/order/create          创建订单（需登录）
    GET  /api/order/list            当前用户订单列表（需登录）
    GET  /api/order/{id}            订单详情（需登录）
    PUT  /api/order/{id}/cancel     取消订单（需登录）

依赖关系：
- 继承 apis/base_api.py 的 BaseApi，获得 self.client（HttpClient 实例）；
- 返回值统一为 common/http_client.py 定义的 BizResponse；
- 所有接口都需要认证：调用前必须先通过 AuthApi.login_and_set_token()
  完成 Token 注入，否则会得到 401 / 业务码非 0；
- 订单依赖商品数据：创建订单前需先由 ProductApi.create() 准备商品，
  且服务端会校验库存是否充足。

使用示例：
    order = OrderApi()
    biz = order.create(items=[{"product_id": 1, "quantity": 2}])  # 下单
    oid = biz.data["id"]                                           # 订单 ID
    order.cancel(oid)                                              # 取消订单
"""

from apis.base_api import BaseApi
from common.http_client import BizResponse


class OrderApi(BaseApi):
    """订单管理接口"""

    PREFIX = "/api/order"

    def create(self, items: list[dict]) -> BizResponse:
        """
        创建订单

        对应接口: POST /api/order/create

        支持一次下单多个商品：items 中每个字典代表一个订单项，
        服务端会逐项校验商品是否存在、库存是否充足，并计算总价。

        Args:
            items: 订单项列表，每项包含 product_id 和 quantity
                   例: [{"product_id": 1, "quantity": 2}]

        Returns:
            BizResponse, data 包含 id, user_id, items, total_price, status, created_at

        Example:
            biz = OrderApi().create([
                {"product_id": 1, "quantity": 2},   # 商品1 × 2
                {"product_id": 3, "quantity": 1},   # 商品3 × 1
            ])
            # 实际请求体: {"items": [{"product_id": 1, "quantity": 2},
            #                       {"product_id": 3, "quantity": 1}]}
            total = biz.data["total_price"]     # 服务端按单价×数量计算的总价
        """
        # 订单项列表包在 {"items": [...]} 这个外层 key 下提交
        return self.client.post(f"{self.PREFIX}/create", json={"items": items})

    def get_list(self) -> BizResponse:
        """
        获取当前用户的订单列表

        对应接口: GET /api/order/list

        数据范围说明：服务端根据请求头中的 Token 识别当前用户，
        只返回该用户自己的订单，不传任何用户 ID 参数。

        Returns:
            BizResponse, data 为订单列表（仅包含当前用户的订单）
        """
        return self.client.get(f"{self.PREFIX}/list")

    def get_detail(self, order_id: int) -> BizResponse:
        """
        获取订单详情

        对应接口: GET /api/order/{order_id}

        Args:
            order_id: 订单 ID

        Returns:
            BizResponse, data 为订单完整信息

        Example:
            biz = OrderApi().get_detail(1)
            # 实际请求: GET /api/order/1 → data 为该订单的完整字段
        """
        # order_id 直接拼进 URL 路径
        return self.client.get(f"{self.PREFIX}/{order_id}")

    def cancel(self, order_id: int) -> BizResponse:
        """
        取消订单

        对应接口: PUT /api/order/{order_id}/cancel

        动作型接口用 PUT 而非 DELETE：语义是「修改订单状态」
        （status → cancelled），而不是删除订单记录；
        请求体为空，订单 ID 由 URL 路径指定。

        Args:
            order_id: 订单 ID

        Returns:
            BizResponse

        Example:
            biz = OrderApi().cancel(1)
            # 实际请求: PUT /api/order/1/cancel → 取消后 status 变为已取消
        """
        return self.client.put(f"{self.PREFIX}/{order_id}/cancel")
