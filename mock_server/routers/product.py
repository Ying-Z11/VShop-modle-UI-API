"""商品管理路由：商品的CRUD和搜索

本模块对接测试框架的商品用例，所有接口都需携带有效 Token：
- GET    /api/product/list            商品列表
- GET    /api/product/search?keyword= 关键字搜索
- POST   /api/product/create          创建商品
- GET    /api/product/{product_id}    查询单个商品
- PUT    /api/product/{product_id}    全量更新商品
- DELETE /api/product/{product_id}    删除商品
响应统一为 {"code": 0, "message": ..., "data": ...} 结构。
"""
from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel
from mock_server.routers.auth import get_current_user
# import 时重命名（xxx_record）：避免与本文件里的路由函数同名冲突
from mock_server.models import (
    insert_product,
    get_product as get_product_record,
    list_products,
    update_product as update_product_record,
    delete_product as delete_product_record,
)

router = APIRouter(prefix="/api/product", tags=["商品"])


class ProductRequest(BaseModel):
    """创建/更新商品的请求体（创建和更新共用同一个模型）"""
    name: str          # 商品名，必填
    price: float       # 单价，必填
    stock: int = 0     # 库存，默认 0
    description: str = ""   # 描述，默认空串


@router.get("/list")
def product_list(user: dict = Depends(get_current_user)):
    """获取商品列表（需登录）
    GET /api/product/list → 200 {"code":0, "data":[{...}, ...]}
    Token 无效 → 401
    """
    return {"code": 0, "data": list_products()}


@router.get("/search")
def product_search(keyword: str = Query(...), user: dict = Depends(get_current_user)):
    """商品搜索
    GET /api/product/search?keyword=xxx → 200 {"code":0, "data":[匹配的商品...]}
    keyword 是必填查询参数（Query(...)），缺参 → 422；Token 无效 → 401

    搜索实现：内存过滤——遍历全部商品，按"名称或描述中包含关键字（忽略大小写）"
    做子串匹配。mock 数据量小，不需要 SQL LIKE / 全文索引。
    """
    results = [
        p for p in list_products()
        # keyword.lower() in ... → 子串包含判断，如 "phone" 能命中 "iPhone 15"
        if keyword.lower() in p["name"].lower() or keyword.lower() in p.get("description", "").lower()
    ]
    return {"code": 0, "data": results}


@router.post("/create")
def create_product(req: ProductRequest, user: dict = Depends(get_current_user)):
    """创建商品
    POST /api/product/create → 200 {"code":0, "message":"创建成功", "data":{新商品记录}}
    Token 无效 → 401
    """
    product = insert_product(req.name, req.price, req.stock, req.description)
    return {"code": 0, "message": "创建成功", "data": product}


@router.put("/{product_id}")
def update_product(product_id: int, req: ProductRequest, user: dict = Depends(get_current_user)):
    """更新商品
    PUT /api/product/{product_id} → 200 {"code":0, "message":"更新成功", "data":{更新后的商品}}
    商品不存在 → 404
    """
    if get_product_record(product_id) is None:   # 先查库确认目标商品存在
        raise HTTPException(status_code=404, detail="商品不存在")
    # 全量更新：四个字段全部以请求体为准覆盖写入
    product = update_product_record(product_id, req.name, req.price, req.stock, req.description)
    return {"code": 0, "message": "更新成功", "data": product}


@router.get("/{product_id}")
def get_product(product_id: int, user: dict = Depends(get_current_user)):
    """获取单个商品
    GET /api/product/{product_id} → 200 {"code":0, "data":{商品记录}}
    商品不存在 → 404；Token 无效 → 401
    """
    product = get_product_record(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="商品不存在")
    return {"code": 0, "data": product}


@router.delete("/{product_id}")
def delete_product(product_id: int, user: dict = Depends(get_current_user)):
    """删除商品
    DELETE /api/product/{product_id} → 200 {"code":0, "message":"删除成功"}
    商品不存在 → 404
    """
    if get_product_record(product_id) is None:   # 先查库确认目标商品存在
        raise HTTPException(status_code=404, detail="商品不存在")
    delete_product_record(product_id)
    return {"code": 0, "message": "删除成功"}
