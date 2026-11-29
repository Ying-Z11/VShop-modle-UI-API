"""订单管理路由：订单CRUD

本模块对接测试框架的订单用例，所有接口都需携带有效 Token：
- POST /api/order/create            创建订单（下单，扣减商品库存）
- GET  /api/order/list              当前用户的订单列表
- GET  /api/order/{order_id}        单个订单详情
- PUT  /api/order/{order_id}/cancel 取消订单
下单逻辑是本服务的核心业务流：校验商品存在 → 校验库存 → 扣库存（写库）→ 生成订单（写库）。
库存扣减直接落库（SQLite / MySQL，见 mock_server/db.py），测试框架的 db_consistency 用例可查库核对库存与订单的一致性。
"""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from mock_server.routers.auth import get_current_user
# get_product/update_product 是商品表操作（下单时查/扣库存）；其余重命名避免与本文件路由函数同名
from mock_server.models import (
    get_product, update_product, insert_order,
    get_order as get_order_record, list_orders_by_user,
    cancel_order as cancel_order_record,
)

router = APIRouter(prefix="/api/order", tags=["订单"])


class OrderItem(BaseModel):
    """订单行：商品 ID + 购买数量"""
    product_id: int
    quantity: int


class CreateOrderRequest(BaseModel):
    """下单请求体：items 是订单行数组，支持一次买多个商品"""
    items: list[OrderItem]


@router.post("/create")
def create_order(req: CreateOrderRequest, user: dict = Depends(get_current_user)):
    """创建订单
    POST /api/order/create → 200 {"code":0, "message":"下单成功", "data":{订单记录}}
    某个商品不存在 → 404；库存不足 → 400；Token 无效 → 401

    注意：本函数逐项处理 req.items，一旦中途校验失败就直接抛 40x，
    前面已成功扣减的库存不会回滚（mock 服务未包整单事务，测试用例可据此观察行为）。
    """
    total_price = 0.0     # 累计总价，最后四舍五入到 2 位小数
    order_items = []      # 落库的订单行：把请求里的 product_id 展开成商品名/单价快照
    for item in req.items:
        product = get_product(item.product_id)
        if product is None:
            raise HTTPException(status_code=404, detail=f"商品{item.product_id}不存在")
        if product["stock"] < item.quantity:
            raise HTTPException(status_code=400, detail=f"商品{product['name']}库存不足")
        # 扣减库存（持久化到 SQLite，供 db_consistency 校验）
        # 全量 UPDATE：新库存 = 旧库存 - 购买数量
        update_product(
            product["id"], product["name"], product["price"],
            product["stock"] - item.quantity, product["description"],
        )
        order_items.append({
            "product_id": item.product_id,
            "product_name": product["name"],   # 记录下单时的商品名快照，商品改名/删除不影响历史订单
            "price": product["price"],         # 下单时单价快照
            "quantity": item.quantity,
        })
        total_price += product["price"] * item.quantity   # 单价 × 数量，逐行累加

    # items 列表会被 models.insert_order 序列化为 JSON 文本落库
    order = insert_order(user["id"], order_items, round(total_price, 2))
    return {"code": 0, "message": "下单成功", "data": order}


@router.get("/list")
def order_list(user: dict = Depends(get_current_user)):
    """获取当前用户订单列表
    GET /api/order/list → 200 {"code":0, "data":[{...}, ...]}
    只返回 Token 中 user_id 对应的订单（数据隔离）；Token 无效 → 401
    """
    return {"code": 0, "data": list_orders_by_user(user["id"])}


@router.get("/{order_id}")
def get_order(order_id: int, user: dict = Depends(get_current_user)):
    """获取单个订单详情
    GET /api/order/{order_id} → 200 {"code":0, "data":{订单记录, items 已还原为列表}}
    订单不存在 → 404；Token 无效 → 401
    """
    order = get_order_record(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="订单不存在")
    return {"code": 0, "data": order}


@router.put("/{order_id}/cancel")
def cancel_order(order_id: int, user: dict = Depends(get_current_user)):
    """取消订单
    PUT /api/order/{order_id}/cancel → 200 {"code":0, "message":"订单已取消"}
    订单不存在 → 404；Token 无效 → 401
    取消只是把 status 置为 "cancelled"，已扣减的库存不会回补（mock 简化处理）。
    """
    if get_order_record(order_id) is None:   # 先查库确认目标订单存在
        raise HTTPException(status_code=404, detail="订单不存在")
    cancel_order_record(order_id)
    return {"code": 0, "message": "订单已取消"}
