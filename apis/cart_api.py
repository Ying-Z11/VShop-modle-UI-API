"""购物车 API 封装（占位）

本文件目前是占位模块：Mock 服务尚未实现 /api/cart 路由，
因此 CartApi 类整体处于注释状态，避免导入时报接口 404。

启用方式：等 Mock 服务支持购物车接口后，取消下方注释即可，
无需改动其他模块（BaseApi 的基类能力可直接复用）。

计划封装的接口（对应服务端路由前缀 /api/cart）：
    POST /api/cart/add        加入购物车
    GET  /api/cart/list       查看购物车
    PUT  /api/cart/{id}       修改数量
    DELETE /api/cart/{id}     移除商品
"""

# 暂时不注册 CartApi，等 Mock 服务支持后再启用
# from apis.base_api import BaseApi
# class CartApi(BaseApi):
#     PREFIX = "/api/cart"
#     ...
