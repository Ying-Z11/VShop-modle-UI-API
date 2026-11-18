"""登录 / 认证 API 封装：注册、登录、Token 管理

本文件封装 Mock 服务的认证相关接口（AuthApi），
对应服务端路由前缀 /api/auth 下的：

    POST /api/auth/register       注册
    POST /api/auth/login          登录
    GET  /api/auth/me             当前用户信息（需 Token）
    GET  /api/auth/expired_token  获取过期 Token（异常场景专用）

依赖关系：
- 继承 apis/base_api.py 的 BaseApi，获得 self.client（HttpClient 实例）；
- 返回值统一为 common/http_client.py 定义的 BizResponse，
  测试用例通过 biz.success / biz.code / biz.data 进行断言。

典型使用流程（见 login_and_set_token 便捷方法）：
    auth = AuthApi()
    auth.login_and_set_token("test", "123456")   # 登录并把 Token 写入全局 client
    auth.get_me()                                # 之后所有请求自动携带 Authorization 头
"""

from apis.base_api import BaseApi
from common.http_client import BizResponse


class AuthApi(BaseApi):
    """登录认证接口"""

    # 路由前缀
    PREFIX = "/api/auth"

    def register(self, username: str ="", password: str = "",
                 email: str = "", phone: str = "") -> BizResponse:
        """
        用户注册

        对应接口: POST /api/auth/register

        Args:
            username: 用户名（3-20 位）
            password: 密码（6-30 位）
            email:    邮箱（可选）
            phone:    手机号（可选）

        Returns:
            BizResponse, data 包含 token 和 user_id

        Example:
            biz = AuthApi().register("alice", "123456")
            assert biz.success          # 注册成功 → code == 0
        """
        # 组装注册请求体；email/phone 未传时用空字符串占位，保持字段完整
        #self.client--BaseApi初始化引用 client = HttpClient()
        return self.client.post(f"{self.PREFIX}/register", json={
            "username": username,
            "password": password,
            "email": email,
            "phone": phone,
        })
        # 实际请求体: {"username": "alice", "password": "123456",
        #              "email": "", "phone": ""}

    def login(self, username: str, password: str) -> BizResponse:
        """
        用户登录

        对应接口: POST /api/auth/login

        Args:
            username: 用户名
            password: 密码

        Returns:
            BizResponse, data 包含 token 和 user_id

        Example:
            biz = AuthApi().login("alice", "123456")
            token = biz.data["token"]   # "eyJhbGciOiJIUzI1NiIs..." → JWT 字符串
        """
        # 登录凭证（用户名+密码）通过 JSON 请求体提交，服务端校验通过后签发 JWT
        return self.client.post(f"{self.PREFIX}/login", json={
            "username": username,
            "password": password,
        })

    def get_me(self) -> BizResponse:
        """
        获取当前登录用户信息

        对应接口: GET /api/auth/me

        需要在调用前设置 Token: client.set_token(token)
        （本方法不发任何认证参数，完全依赖 client 请求头里已有的
          Authorization: Bearer <token>，因此必须先完成 Token 注入）

        Returns:
            BizResponse, data 包含完整用户信息

        Example:
            auth = AuthApi()
            auth.client.set_token(token)   # 先注入 Token
            biz = auth.get_me()            # 再查询 → data 为当前用户信息
        """
        return self.client.get(f"{self.PREFIX}/me")
#****????  提供了一个专门接口 生成过期token
    def get_expired_token(self, username: str) -> BizResponse:
        """
        获取一个已过期的 Token（测试异常场景用）

        对应接口: GET /api/auth/expired_token

        专供「Token 过期」类负向用例使用：拿到过期 Token 后注入 client，
        再请求受保护接口，应得到 401 / 业务码非 0 的响应。
        正常业务流程不应调用本方法。

        Args:
            username: 用户名

        Returns:
            BizResponse, data.token 为已过期的 JWT
        """
        # 用户名通过 URL 查询参数传递: GET /api/auth/expired_token?username=alice
        return self.client.get(f"{self.PREFIX}/expired_token", params={"username": username})

    # ---- 便捷方法 ----登录并自动设置 Token 到全局 client

    def login_and_set_token(self, username: str, password: str) -> BizResponse:
        """
        登录并自动设置 Token 到全局 client

        这是最常用的方法：一次调用完成登录 + Token 注入，
        后续所有请求自动携带认证信息。

        实现机制：
        1. 先调用 self.login() 走正常登录接口，拿到 JWT；
        2. 仅当 biz.success（即 code == 0，登录成功）时才执行
           client.set_token()，把 Token 写进 HttpClient 的请求头；
           登录失败时故意不注入，避免用过期/无效 Token 污染后续用例。

        对应接口: POST /api/auth/login（复用 login 方法）

        Args:
            username: 用户名
            password: 密码

        Returns:
            BizResponse（登录结果）
        """
        biz = self.login(username, password)         # 先发登录请求
        if biz.success:
            self.client.set_token(biz.data["token"])  # 登录成功 → 把 JWT 注入请求头
        return biz                                    # 无论成败都返回原始登录结果，供调用方断言
