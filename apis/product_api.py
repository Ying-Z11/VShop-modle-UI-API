"""商品 API 封装：增删改查与搜索

本文件封装 Mock 服务的商品管理接口（ProductApi），
对应服务端路由前缀 /api/product 下的：

    GET    /api/product/list            商品列表（需登录）
    GET    /api/product/search          按关键词搜索
    POST   /api/product/create          创建商品（需登录）
    GET    /api/product/{id}            商品详情
    PUT    /api/product/{id}            更新商品（全量替换，需登录）
    DELETE /api/product/{id}            删除商品（需登录）

依赖关系：
- 继承 apis/base_api.py 的 BaseApi，获得 self.client（HttpClient 实例）；
- 返回值统一为 common/http_client.py 定义的 BizResponse；
- 商品数据是订单（OrderApi）的前置依赖：创建订单时需要先有商品 ID。

使用示例：
    product = ProductApi()
    biz = product.create(name="键盘", price=199.0, stock=10)  # 新建商品
    pid = biz.data["id"]                                       # 拿到商品 ID 供后续用例使用
"""

from apis.base_api import BaseApi
from common.http_client import BizResponse


class ProductApi(BaseApi):
    """商品管理接口"""

    PREFIX = "/api/product"

    def get_list(self) -> BizResponse:
        """
        获取商品列表（需登录）

        对应接口: GET /api/product/list

        Returns:
            BizResponse, data 为商品列表

        Example:
            biz = ProductApi().get_list()
            assert biz.success          # 查询成功 → code == 0
            products = biz.data         # [...] → 商品信息字典的列表
        """
        return self.client.get(f"{self.PREFIX}/list")

    def search(self, keyword: str) -> BizResponse:
        """
        搜索商品

        对应接口: GET /api/product/search?keyword={keyword}

        Args:
            keyword: 搜索关键词（匹配 name 和 description）

        Returns:
            BizResponse, data 为匹配的商品列表

        Example:
            biz = ProductApi().search("键盘")
            # 实际请求: GET /api/product/search?keyword=键盘 → data 为所有含"键盘"的商品
        """
        # 关键词通过 URL 查询参数传递，由 requests 自动完成 URL 编码
        return self.client.get(f"{self.PREFIX}/search", params={"keyword": keyword})

    def create(self, name: str, price: float,
               stock: int = 0, description: str = "") -> BizResponse:
        """
        创建商品

        对应接口: POST /api/product/create

        Args:
            name:        商品名称（必填）
            price:       价格（必填）
            stock:       库存（默认 0）
            description: 描述（默认空）

        Returns:
            BizResponse, data 包含 id, name, price, stock, description, created_at

        Example:
            biz = ProductApi().create("鼠标", 89.9, stock=5)
            # 实际请求体: {"name": "鼠标", "price": 89.9, "stock": 5, "description": ""}
            pid = biz.data["id"]        # 服务端生成的新商品 ID
        """
        # 四个字段全部随 JSON 请求体提交；stock/description 未显式传入时
        # 以默认值 0 / "" 发送，保证服务端拿到的字段是完整的
        return self.client.post(f"{self.PREFIX}/create", json={
            "name": name,
            "price": price,
            "stock": stock,
            "description": description,
        })

    def get_detail(self, product_id: int) -> BizResponse:
        """
        获取商品详情

        对应接口: GET /api/product/{product_id}

        Args:
            product_id: 商品 ID

        Returns:
            BizResponse, data 为商品完整信息

        Example:
            biz = ProductApi().get_detail(1)
            # 实际请求: GET /api/product/1 → data 为该商品的完整字段
        """
        # product_id 直接拼进 URL 路径
        return self.client.get(f"{self.PREFIX}/{product_id}")

    def update(self, product_id: int, name: str, price: float,
               stock: int = 0, description: str = "") -> BizResponse:
        """
        更新商品信息（全量替换）

        对应接口: PUT /api/product/{product_id}

        注意：这是「全量替换」语义——name 和 price 必传，
        stock/description 未传时会被重置为默认值 0 / ""，
        而不是保留旧值。如只想改部分字段，需先 get_detail 取旧值再回填。

        Args:
            product_id:  商品 ID
            name:        新名称
            price:       新价格
            stock:       新库存
            description: 新描述

        Returns:
            BizResponse, data 为更新后的商品信息

        Example:
            biz = ProductApi().update(1, "机械键盘", 299.0, stock=20)
            # 实际请求体: {"name": "机械键盘", "price": 299.0, "stock": 20, "description": ""}
        """
        # PUT 请求体携带商品的完整字段（全量替换），而非增量字段
        return self.client.put(f"{self.PREFIX}/{product_id}", json={
            "name": name,
            "price": price,
            "stock": stock,
            "description": description,
        })

    def delete(self, product_id: int) -> BizResponse:
        """
        删除商品

        对应接口: DELETE /api/product/{product_id}

        Args:
            product_id: 商品 ID

        Returns:
            BizResponse

        Example:
            biz = ProductApi().delete(99)   # 删除后该商品不再出现在商品列表中
        """
        # product_id 直接拼进 URL 路径，无需请求体
        return self.client.delete(f"{self.PREFIX}/{product_id}")
