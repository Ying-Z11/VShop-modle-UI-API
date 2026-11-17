"""用户 API 封装：列表、更新、删除

本文件封装 Mock 服务的用户管理接口（UserApi），
对应服务端路由前缀 /api/user 下的：

    GET    /api/user/list      用户列表（需登录）
    PUT    /api/user/{id}      更新用户信息（需登录）
    DELETE /api/user/{id}      删除用户（需登录）

依赖关系：
- 继承 apis/base_api.py 的 BaseApi，获得 self.client（HttpClient 实例）；
- 除 get_list 外均为「需要认证」的接口，调用前必须先完成 Token 注入
  （通常由 AuthApi.login_and_set_token() 完成）；
- 返回值统一为 common/http_client.py 定义的 BizResponse。

使用示例：
    user = UserApi()
    biz = user.update(user_id=1, email="new@x.com")   # 更新邮箱
    assert biz.success                                 # 更新成功 → code == 0
"""

from apis.base_api import BaseApi
from common.http_client import BizResponse


class UserApi(BaseApi):
    """用户管理接口"""

    PREFIX = "/api/user"

    def get_list(self) -> BizResponse:
        """
        获取用户列表（需登录）

        对应接口: GET /api/user/list

        Returns:
            BizResponse, data 为用户列表

        Example:
            biz = UserApi().get_list()
            assert biz.success                    # 查询成功 → code == 0
            users = biz.data                      # [...] → 用户信息字典的列表
        """
        return self.client.get(f"{self.PREFIX}/list")

    def update(self, user_id: int, email: str = "", phone: str = "") -> BizResponse:
        """
        更新用户信息

        对应接口: PUT /api/user/{user_id}

        语义说明：email/phone 默认为空字符串，表示「不修改该字段」；
        服务端按空串跳过对应字段的更新。

        Args:
            user_id: 用户 ID
            email:   新邮箱（空字符串表示不修改）
            phone:   新手机号（空字符串表示不修改）

        Returns:
            BizResponse, data 为更新后的用户信息

        Example:
            biz = UserApi().update(user_id=1, email="new@x.com")
            # 实际请求体: {"email": "new@x.com", "phone": ""} → 只改邮箱
        """
        # 两个可选项都以空串为默认值随请求体一起发送，由服务端决定是否更新
        return self.client.put(f"{self.PREFIX}/{user_id}", json={
            "email": email,
            "phone": phone,
        })

    def delete(self, user_id: int) -> BizResponse:
        """
        删除用户

        对应接口: DELETE /api/user/{user_id}

        Args:
            user_id: 用户 ID

        Returns:
            BizResponse

        Example:
            biz = UserApi().delete(user_id=99)   # 删除后该 ID 不再出现在用户列表中
        """
        # user_id 直接拼进 URL 路径，无需请求体
        return self.client.delete(f"{self.PREFIX}/{user_id}")
