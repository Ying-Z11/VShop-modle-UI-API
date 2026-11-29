"""
VShop Mock 电商平台 - FastAPI 主入口

这是一个为自动化测试提供后端接口的 FastAPI mock 服务（模拟"VShop 电商平台"）。
本文件是整个 mock 服务的组装入口：
- 汇总注册各业务路由（认证/用户/商品/订单/文件），对外暴露统一前缀为 /api/xxx 的 HTTP 接口；
- 提供三个前端页面（首页/登录页/购物车页），供 UI 自动化测试直接访问真实 HTML 页面。

与测试工程的对接方式：
- 测试框架（requests/httpx 封装层）直接按路径调用本服务的 REST 接口；
- UI 测试通过本服务提供的 HTML 页面驱动浏览器操作；
- 数据存储支持 SQLite / MySQL 双驱动（mock_server/db.py，由 config/<env>.yaml 的
  database.driver 决定）；测试框架的 common/db_utils.py 读同一份配置，
  直接连接同一个库做数据一致性校验。

启动命令: uvicorn mock_server.app:app --host 127.0.0.1 --port 8000 --reload
Swagger文档: http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
import os

# 各业务模块的路由（auth/user/product/order/file 各自定义 APIRouter）
from mock_server.routers import auth, user, product, order, file as file_router

# FastAPI 应用实例，title/version 会展示在 /docs 的 Swagger 页面上
app = FastAPI(title="VShop Mock API", version="1.0.0")

# 注册路由（顺序即挂载顺序，互相不冲突）
app.include_router(auth.router)       # /api/auth/*：注册、登录、Token 管理
app.include_router(user.router)       # /api/user/*：用户 CRUD
app.include_router(product.router)    # /api/product/*：商品 CRUD 与搜索
app.include_router(order.router)      # /api/order/*：下单、订单查询/取消
app.include_router(file_router.router)  # /api/file/*：文件上传下载

# 静态文件
# 前端页面所在目录：mock_server/templates/
TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "templates")


@app.get("/", response_class=HTMLResponse)
def index():
    """首页
    GET / → 200，返回 templates/index.html 的完整 HTML 文本
    （response_class=HTMLResponse 让 Swagger/客户端知道响应体是 HTML 而非 JSON）
    """
    # 每次请求都实时读文件：改了模板无需重启服务，mock 环境下开销可忽略
    with open(os.path.join(TEMPLATE_DIR, "index.html"), encoding="utf-8") as f:
        return f.read()


@app.get("/login.html", response_class=HTMLResponse)
def login_page():
    """登录页
    GET /login.html → 200，返回 templates/login.html（UI 自动化测试的登录入口页面）
    """
    with open(os.path.join(TEMPLATE_DIR, "login.html"), encoding="utf-8") as f:
        return f.read()


@app.get("/cart.html", response_class=HTMLResponse)
def cart_page():
    """购物车页
    GET /cart.html → 200，返回 templates/cart.html（UI 自动化测试的购物车操作页面）
    """
    with open(os.path.join(TEMPLATE_DIR, "cart.html"), encoding="utf-8") as f:
        return f.read()
