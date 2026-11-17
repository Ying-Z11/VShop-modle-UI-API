"""认证相关路由：登录、注册、Token管理

本模块对接测试框架的认证测试用例：
- POST /api/auth/register：注册新用户并直接签发 Token（免再登录）；
- POST /api/auth/login：用户名+密码登录，签发 JWT Token；
- GET  /api/auth/me：携带 Token 查询当前登录用户信息；
- GET  /api/auth/expired_token：专门签发"已过期"的 Token，供测试异常场景。
所有接口的响应统一为 {"code": 0, "message": ..., "data": ...} 结构。
"""
from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from mock_server.models import (
    insert_user, find_user_by_username, get_user,
    hash_password, create_token, verify_token, get_expired_token,
)

# prefix 决定了本组路由的统一前缀；tags 用于在 Swagger 文档里分组展示
router = APIRouter(prefix="/api/auth", tags=["认证"])
# HTTPBearer 解析 "Authorization: Bearer <token>" 请求头，把 <token> 部分交给依赖函数
security = HTTPBearer()


class RegisterRequest(BaseModel):
    """注册请求体（Pydantic 自动做类型校验和长度校验）

    Field(..., min_length=3, max_length=20)：... 表示必填；
    用户名长度不在 [3,20] 或密码不在 [6,30] 时，FastAPI 自动返回 422 错误。
    """
    username: str = Field(..., min_length=3, max_length=20)
    password: str = Field(..., min_length=6, max_length=30)
    email: str = ""     # 选填，默认空串
    phone: str = ""


class LoginRequest(BaseModel):
    """登录请求体：用户名 + 明文密码（哈希在服务端做）"""
    username: str
    password: str


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """解析Token获取当前用户（作为FastAPI依赖注入）

    这是所有"需要登录"接口的公共依赖：任何路由参数写 user: dict = Depends(get_current_user)
    时，FastAPI 会先从 Authorization: Bearer <token> 头中取出 Token，
    验签解出 user_id，再查库拿到完整用户记录后注入路由函数。

    常见失败路径（测试用例覆盖点）：
    - Token 过期/伪造/格式错 → jwt.decode 抛异常 → 401 "Token无效: ...";
    - Token 合法但用户已被删除 → 401 "用户不存在"。
    """
    try:
        payload = verify_token(credentials.credentials)   # credentials.credentials 就是 Bearer 后面的 Token 串
        user_id = payload.get("user_id")
        user = get_user(user_id)
        if user is None:
            raise HTTPException(status_code=401, detail="用户不存在")
        return user
    except Exception as e:
        # 统一兜底为 401：验签失败、过期、缺头等一切认证异常都走这里
        raise HTTPException(status_code=401, detail=f"Token无效: {str(e)}")


@router.post("/register")
def register(req: RegisterRequest):
    """用户注册
    POST /api/auth/register → 200 {"code":0, "data":{"token":..., "user_id":...}}
    用户名重复 → 400 "用户名已存在"；字段长度非法 → 422
    """
    if find_user_by_username(req.username):
        raise HTTPException(status_code=400, detail="用户名已存在")
    # 密码不落明文，先做 MD5 哈希再入库
    user = insert_user(req.username, hash_password(req.password), req.email, req.phone)
    token = create_token(user["id"], user["username"])   # 注册成功直接发 Token，后续请求免再登录
    return {"code": 0, "message": "注册成功", "data": {"token": token, "user_id": user["id"]}}


@router.post("/login")
def login(req: LoginRequest):
    """用户登录
    POST /api/auth/login → 200 {"code":0, "data":{"token":..., "user_id":...}}
    用户名不存在 → 404 "用户不存在"；密码不匹配 → 400 "密码错误"
    """
    user = find_user_by_username(req.username)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    # 用同样的 MD5 算法比对库里存的哈希，而不是比对明文
    if user["password"] != hash_password(req.password):
        raise HTTPException(status_code=400, detail="密码错误")
    token = create_token(user["id"], user["username"])
    return {"code": 0, "message": "登录成功", "data": {"token": token, "user_id": user["id"]}}


@router.get("/me")
def get_me(user: dict = Depends(get_current_user)):
    """获取当前登录用户信息
    GET /api/auth/me（Header 携带 Bearer Token）→ 200 {"code":0, "data":{用户记录}}
    Token 无效/过期 → 401
    user 参数由依赖 get_current_user 注入，路由函数本身无需再解析 Token
    """
    return {"code": 0, "data": user}


@router.get("/expired_token")
def get_expired_token_api(username: str):
    """获取一个已过期的Token（测试用）
    GET /api/auth/expired_token?username=xxx → 200 {"code":0, "data":{"token":"已过期的JWT"}}
    这是为"过期 Token 应返回 401"这类异常用例准备的特殊接口：
    正常流程拿不到过期 Token，只能由 mock 服务主动签发。用户名不存在 → 404
    """
    user = find_user_by_username(username)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    token = get_expired_token(user["id"], user["username"])
    return {"code": 0, "data": {"token": token}}
