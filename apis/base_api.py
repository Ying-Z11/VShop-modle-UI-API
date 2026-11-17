"""接口封装层基类：统一请求与响应解析

本文件是 apis 包中所有业务 API 封装类的公共父类（BaseApi），
位于分层结构中的「接口封装层」：

    tests（测试用例）
      └─ apis/*.py（业务 API 封装：AuthApi / UserApi / ProductApi / OrderApi / FileApi）
           └─ 本文件 BaseApi（基类，只负责持有 client）
                └─ common/http_client.py（真正发 HTTP 请求、解析响应）

职责说明：
- BaseApi 自身不实现任何业务接口，也不直接发请求；
- 它只做一件事：给子类提供一个 HttpClient 实例（self.client），
  子类通过 self.client.get()/post()/put()/delete()/upload()/download()
  组装出具体的业务接口调用；
- 所有子类方法的返回值统一是 BizResponse（见 common/http_client.py），
  因此上层断言风格一致：biz.success / biz.code / biz.data。
"""

from common.http_client import HttpClient, BizResponse


class BaseApi:
    """
    接口封装基类

    所有业务 API 类（AuthApi、UserApi、ProductApi、OrderApi、FileApi）
    都继承本类，从而直接获得 self.client，无需各自再实例化 HTTP 客户端。

    子类用法:
        class AuthApi(BaseApi):
            def login(self, username, password):
                return self.post("/api/auth/login", json={...})
    """

    def __init__(self, client: HttpClient = None):
        """
        Args:
            client: HttpClient 实例（默认使用全局 client）
        """
        if client is None:
            # 延迟导入：在函数内部 import，避免模块加载时的循环依赖
            # （common.http_client 模块底部就创建了全局单例 client）
            from common.http_client import client as _global_client
            self.client = _global_client   # ← 不传 client 时，默认绑定全局共享实例
        else:
            self.client = client           # ← 测试需要隔离（如多用户并发）时，可注入独立 client

    # 子类通过 self.client.get() / self.client.post() 等方法调用 HTTP 客户端
    # 不在此层提供转发方法，避免与子类业务方法（如 ProductApi.delete）
    # 产生命名冲突导致无限递归
