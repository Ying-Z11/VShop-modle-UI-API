"""用户管理路由：CRUD操作

本模块对接测试框架的用户管理用例，所有接口都需携带有效 Token：
- GET    /api/user/list        用户列表
- PUT    /api/user/{user_id}   更新用户邮箱/手机号
- DELETE /api/user/{user_id}   删除用户
响应统一为 {"code": 0, "message": ..., "data": ...} 结构。
"""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from mock_server.routers.auth import get_current_user
# import 时重命名（xxx_record）：避免与本文件里的路由函数同名冲突
from mock_server.models import (
    list_users,
    get_user as get_user_record,
    update_user as update_user_record,
    delete_user as delete_user_record,
)

router = APIRouter(prefix="/api/user", tags=["用户"])


class UpdateUserRequest(BaseModel):
    """更新请求体：只允许改 email/phone 两个字段；传空串表示"不改"（见路由函数）"""
    email: str = ""
    phone: str = ""


@router.get("/list")
def user_list(user: dict = Depends(get_current_user)):
    """获取用户列表
    GET /api/user/list → 200 {"code":0, "data":[{...}, ...]}
    需要 Bearer Token，未登录/Token 无效 → 401
    """
    return {"code": 0, "data": list_users()}


@router.put("/{user_id}")
def update_user(user_id: int, req: UpdateUserRequest, user: dict = Depends(get_current_user)):
    """更新用户信息
    PUT /api/user/{user_id} → 200 {"code":0, "message":"更新成功", "data":{更新后的用户}}
    用户不存在 → 404
    """
    if get_user_record(user_id) is None:      # 先查库确认目标用户存在
        raise HTTPException(status_code=404, detail="用户不存在")
    # 空串 falsy → 传 None，让 models.update_user 保留旧字段值（部分更新语义）
    updated = update_user_record(user_id, email=req.email or None, phone=req.phone or None)
    return {"code": 0, "message": "更新成功", "data": updated}


@router.delete("/{user_id}")
def delete_user(user_id: int, user: dict = Depends(get_current_user)):
    """删除用户
    DELETE /api/user/{user_id} → 200 {"code":0, "message":"删除成功"}
    用户不存在 → 404；Token 无效 → 401
    """
    if get_user_record(user_id) is None:      # 先查库确认目标用户存在
        raise HTTPException(status_code=404, detail="用户不存在")
    delete_user_record(user_id)
    return {"code": 0, "message": "删除成功"}
