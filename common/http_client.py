"""HTTP 客户端：基于 Requests 的统一请求封装

本模块为接口测试提供统一的 HTTP 出入口：
- HttpClient：封装 Session、连接级自动重试、Token 注入、日志埋点，
  并把所有请求的响应统一包装成 BizResponse（业务 code/message/data 三件套）；
- BizResponse：屏蔽"先 resp.json() 再取 code"的样板代码，供断言直接消费。

依赖关系：
- 依赖 config/settings.py 读取 api.base_url / api.timeout / retry.* 默认值；
- 依赖 common/logger.py 的 log 打请求日志；
- 依赖 common/retry.py（导入但用于给调用方做函数级重试的储备）；
- 运行时依赖 utils/file_utils（upload/download 内部延迟 import，避免顶层循环依赖）；
- 模块级实例 client 供大多数用例直接 import 使用（单客户端共享 Cookie/headers）。
"""

import json
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from typing import Optional, Any
from pathlib import Path

import allure
from allure import attachment_type
from config.settings import settings
from common.logger import log


class BizResponse:
    """
    统一业务响应对象

    Mock 服务响应格式：{"code": 0, "message": "...", "data": {...}}

    Usage:
        resp = client.get("/api/product/list")
        biz = BizResponse(resp)
        assert biz.code == 0
        products = biz.data
    """

    def __init__(self, response: requests.Response):
        # 保存原始 Response，便于断言层回查 status_code / request / text 等信息
        self._response = response
        self.status_code = response.status_code  # HTTP 层状态码，如 200
        self._json = None  # 解析后的 JSON 字典；解析失败保持 None

        try:
            self._json = response.json()  # 尝试把响应体解析成 dict
        except ValueError:
            self._json = None  # 非 JSON 响应（如 HTML 错误页）→ 静默置空，不抛异常

        # 业务三字段统一兜底：非 JSON 或缺键时给"中性失败值"，
        # 保证后续断言 biz.code == 0 能稳定失败而不是抛 AttributeError
        self.code = self._json.get("code", -1) if self._json else -1      # 无 JSON → -1
        self.message = self._json.get("message", "") if self._json else ""
        self.data = self._json.get("data",{}) if self._json else None

        #异常 字段
        self.detail = self._json.get("detail","") if self._json else None

    @property
    def success(self) -> bool:
        """业务是否成功（code == 0）"""
        return self.code == 0  # 项目约定：code 为 0 即业务成功

    @property
    def raw(self) -> dict:
        """原始 JSON 字典"""
        return self._json or {}  # 解析失败时返回空字典而非 None，方便调用方继续 .get


    def __repr__(self):
        # 魔法方法：控制 print(biz) / pytest 失败信息中的显示形式，
        # message 用 !r 加引号，一眼能看出是否有前后空格等问题
        return f"BizResponse(code={self.code}, message={self.message!r})"


class HttpClient:
    """
    统一 HTTP 客户端

    Usage:
        client = HttpClient()
        client.set_token("eyJhbG...")

        # GET
        biz = client.get("/api/product/list")

        # POST
        biz = client.post("/api/auth/login", json={"username": "test", "password": "123"})

        # 上传
        biz = client.upload("/api/file/upload", "data/avatar.png")

        # 下载
        client.download("/api/file/download/test.pdf", "downloads/test.pdf")
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: Optional[int] = None,
        max_retries: Optional[int] = None,
        backoff_factor: Optional[float] = None,
    ):
        """
        初始化 HTTP 客户端

        Args:
            base_url:       API 基础 URL（默认从配置读取）
            timeout:        请求超时秒数（默认从配置读取）
            max_retries:    HTTP 层最大重试次数
            backoff_factor: 重试退避因子

        所有参数均支持"显式传入 > 读配置 > 内置兜底"三级取值，
        便于个别用例用不同配置的客户端而复用同一套逻辑。
        """
        # 从配置读取默认值，允许调用方覆盖
        # base_url or 默认值：显式传入的字符串优先；rstrip("/") 规范化末尾斜杠，
        # 避免和 path 拼接时出现 "http://host//api" 双斜杠
        self.base_url = (base_url or settings.get("api.base_url", "http://127.0.0.1:8000")).rstrip("/")
        self.timeout = timeout or settings.get("api.timeout", 30)          # 如 30 → 30 秒
        self._max_retries = max_retries or settings.get("retry.max_attempts", 3)
        self._backoff = backoff_factor or settings.get("retry.backoff_factor", 0.5)
        self._token: Optional[str] = None  # 当前持有的 Bearer Token；None 表示未登录态

        # ---- 创建 Session ----
        # Session 相比 requests.get() 的优势：底层 TCP 连接复用（keep-alive），
        # 同一 base_url 的多次请求省去反复握手，接口测试量大时提速明显
        self.session = requests.Session()

        # ---- 配置 HTTP 层重试（urllib3 级别）----
        # 这是"传输层"重试：连接被重置、网关 5xx 等瞬态故障自动重发，
        # 与 common/retry.py 的"函数级"重试互相独立、各管一层
        retry_strategy = Retry(
            total=self._max_retries,          # 总重试上限，如 3
            backoff_factor=self._backoff,     # 退避间隔：0.5 → 0.5s/1s/2s 递增
            status_forcelist=[500, 502, 503, 504],  # 只对 5xx 重试
            allowed_methods=["GET", "HEAD", "OPTIONS"],  # 幂等请求才重试
            # ↑ POST/PUT/DELETE 不在列：非幂等请求重试可能造成重复下单等副作用，
            #   这是 HTTP 重试的标准安全实践
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)   # 把带重试策略的适配器挂到 http 前缀
        self.session.mount("https://", adapter)  # https 同样挂载

        # ---- 默认请求头 ----
        # 预设 JSON 请求头；用例无需每个请求手写 Content-Type
        self.session.headers.update({
            "Content-Type": "application/json",
            "Accept": "application/json",
        })

        # 初始化摘要落日志，方便在日志里确认本轮跑的 base_url/超时/重试参数
        log.info("HttpClient 初始化 | base_url={} timeout={}s retries={}",
                 self.base_url, self.timeout, self._max_retries)

    # ---- Token 管理 ----

    def set_token(self, token: str) -> None:
        """
        设置 Bearer Token，后续请求自动携带

        Args:
            token: JWT Token 字符串
        """
        self._token = token
        # 直接写 Session 的公共 headers，之后所有请求都自动带上该 Authorization
        self.session.headers["Authorization"] = f"Bearer {token}"
        log.debug("Token 已设置 (前10字符: {}...)", token[:10])  # 只留前缀，避免日志泄露完整凭证

    def clear_token(self) -> None:
        """清除 Token"""
        self._token = None
        # pop 带默认值 None：headers 里本来就没有 Authorization 时也不报错
        self.session.headers.pop("Authorization", None)
        log.debug("Token 已清除")

    # ------------------------------------------------------------------
    # 核心请求方法
    # ------------------------------------------------------------------

    def _build_url(self, path: str) -> str:
        """拼接完整 URL"""
        path = path.lstrip("/")             # "/api/x" → "api/x"，容忍调用方带不带前导斜杠
        return f"{self.base_url}/{path}"    # "http://127.0.0.1:8000" + "/" + "api/x" → 完整 URL

    # --- 日志记录+并入allure ----
    def _log_and_attach(
        self,
        method: str,
        url: str,
        kwargs: dict,
        response: requests.Response,
        elapsed: float,
    ):
        """记录日志并附加到 Allure。"""
        safe_headers = dict(self.session.headers)
        if "Authorization" in safe_headers:
            safe_headers["Authorization"] = safe_headers["Authorization"][:30] + "..."

        req_str = (
            f"[{method}] {url}\n"
            f"  Headers: {json.dumps(safe_headers, ensure_ascii=False, indent=2)}\n"
            f"  Body: {kwargs.get('json') or kwargs.get('data') or kwargs.get('params') or '(empty)'}"
        )
        resp_str = (
            f"Status: {response.status_code} | Elapsed: {elapsed:.0f}ms\n"
            f"  Body: {response.text[:2000]}"
        )

        log.info(f"API 请求完成: [{method}] {url} -> {response.status_code} ({elapsed:.0f}ms)")
        log.debug(f"请求详情:\n{req_str}")
        log.debug(f"响应详情:\n{resp_str}")

        # Allure 附件
        allure.attach(req_str, name="API Request", attachment_type=attachment_type.TEXT)
        allure.attach(resp_str, name="API Response", attachment_type=attachment_type.TEXT)


    def _request(self, method: str, path: str, **kwargs) -> BizResponse:
        """
        统一请求入口

        Args:
            method: HTTP 方法
            path:   接口路径（如 /api/auth/login）
            kwargs: 透传给 requests.Session.request() 的参数

        Returns:
            BizResponse 统一业务响应对象

        所有 get/post/put/delete 最终都汇聚到这里，集中处理：
        URL 拼接、默认超时、请求/耗时日志、异常分类记录，保证行为一致。
        """
        url = self._build_url(path)

        # 默认超时：调用方 kwargs 里显式给了 timeout 就尊重之，否则用实例默认值；
        # requests 不设 timeout 会无限等待，必须兜底
        if "timeout" not in kwargs:
            kwargs["timeout"] = self.timeout

        try:
            resp = self.session.request(method=method, url=url, **kwargs)
            elapsed = resp.elapsed.total_seconds()*1000  # 本次请求耗时，如 0.13 → 0.13 秒

            self._log_and_attach(method, path, kwargs, resp, elapsed)

            return BizResponse(resp)  # 统一包装成业务响应对象返回
        except requests.exceptions.Timeout:
            log.error("HTTP {} | {} | 超时 (timeout={}s)", method, path, self.timeout)
            raise  # 记录后原样抛出，让上层（pytest）看到真实异常而非被吞掉
        except requests.exceptions.ConnectionError as e:
            log.error("HTTP {} | {} | 连接失败: {}", method, path, e)
            raise  # 服务没起、端口不对等环境问题，日志里重点提示
        except requests.exceptions.RequestException as e:
            log.error("HTTP {} | {} | 请求异常: {}", method, path, e)
            raise  # 兜底捕获 requests 的其他所有异常


    # ---- 公开 API ----

    def get(self, path: str, params: Optional[dict] = None, **kwargs) -> BizResponse:
        """GET 请求"""
        # params 会被 requests 序列化成 ?a=1&b=2 的查询串
        return self._request("GET", path, params=params, **kwargs)

    def post(self, path: str, json: Optional[dict] = None, data: Any = None, **kwargs) -> BizResponse:
        """POST 请求"""
        # json= 自动序列化成 JSON 体；data= 用于表单/原始字符串体
        return self._request("POST", path, json=json, data=data, **kwargs)

    def put(self, path: str, json: Optional[dict] = None, **kwargs) -> BizResponse:
        """PUT 请求"""
        return self._request("PUT", path, json=json, **kwargs)

    def delete(self, path: str, **kwargs) -> BizResponse:
        """DELETE 请求"""
        return self._request("DELETE", path, **kwargs)

    def upload(self, path: str, file_path: str, field_name: str = "file",
               extra_data: Optional[dict] = None, **kwargs) -> BizResponse:
        """
        文件上传

        Args:
            path:       上传接口路径
            file_path:  本地文件路径
            field_name: 表单字段名
            extra_data: 额外的表单数据

        Example:
            biz = client.upload("/api/file/upload", "data/avatar.png")
        """
        # 延迟 import：utils.file_utils 可能反过来 import 本项目其他模块，
        # 顶层导入容易形成循环依赖，放到调用时导入更安全
        from utils.file_utils import build_upload_file

        files = build_upload_file(file_path, field_name)  # 构造 requests 需要的 multipart 元组

        # 上传时不设 Content-Type（让 requests 自动生成 multipart boundary）
        # 若沿用 "application/json"，服务器会把 multipart 体当 JSON 解析而失败；
        # requests 检测到 files= 时会自动生成带随机 boundary 的
        # "multipart/form-data; boundary=..." 头，所以这里必须先摘掉固定头
        temp_headers = self.session.headers.copy()   # 备份完整 headers 用于恢复
        self.session.headers.pop("Content-Type", None)  # 只移除 Content-Type 这一项

        try:
            # extra_data 会作为普通表单字段与文件一起提交
            return self._request("POST", path, files=files, data=extra_data, **kwargs)
        finally:
            # 恢复默认 headers：无论上传成败，客户端状态都要还原，
            # 否则后续 JSON 请求会带上 multipart 头导致接口异常
            self.session.headers = temp_headers

    def download(self, path: str, save_path: str, **kwargs) -> str:
        """
        文件下载

        Args:
            path:      下载接口路径
            save_path: 保存路径

        Returns:
            保存后的文件绝对路径

        Example:
            filepath = client.download("/api/file/download/test.pdf", "downloads/test.pdf")

        注意：本方法不走 BizResponse 包装，直接操作原始响应流，
        因为下载目标是二进制文件而非 JSON 业务数据。
        """
        url = self._build_url(path)
        save_path_obj = Path(save_path)
        save_path_obj.parent.mkdir(parents=True, exist_ok=True)  # 目标目录不存在则多级创建

        if "timeout" not in kwargs:
            kwargs["timeout"] = max(self.timeout, 60)  # 下载超时至少 60s
            # ↑ 大文件传输比普通接口慢得多，默认 30s 容易误报超时，取"实例值与 60s 的较大者"

        log.info("HTTP DOWNLOAD | {} → {}", path, save_path)

        # stream=True：不立即把响应体全部读进内存，改成下面逐块拉取，
        # 对大文件下载可避免内存占用暴涨
        resp = self.session.get(url, stream=True, **kwargs)
        resp.raise_for_status()  # 4xx/5xx 直接抛异常，避免把错误页内容当文件保存

        total_size = int(resp.headers.get("content-length", 0))  # 服务端未返回时记 0
        downloaded = 0  # 已下载字节数（保留用于后续扩展进度条/日志）

        with open(save_path_obj, "wb") as f:  # 二进制写模式
            for chunk in resp.iter_content(chunk_size=8192):  # 每次读 8KB
                f.write(chunk)
                downloaded += len(chunk)

        log.info("HTTP DOWNLOAD | 完成 | {} bytes → {}", downloaded, save_path)
        return str(save_path_obj.resolve())  # resolve() 转成绝对路径返回给调用方


# ===== 全局客户端实例 =====
# 大部分测试用例共用一个 client，调用 set_token() 后即可使用
# 需要不同配置时可自行 HttpClient(base_url=..., timeout=...)
client = HttpClient()
