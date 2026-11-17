"""文件 API 封装：上传与下载

本文件封装 Mock 服务的文件管理接口（FileApi），
对应服务端路由前缀 /api/file 下的：

    POST /api/file/upload               文件上传（multipart/form-data）
    GET  /api/file/download/{filename}  文件下载（流式响应）

依赖关系：
- 继承 apis/base_api.py 的 BaseApi，获得 self.client（HttpClient 实例）；
- 上传/下载的具体 HTTP 细节（multipart 组装、Content-Type 处理、
  流式写入本地文件）都由 common/http_client.py 的
  HttpClient.upload() / HttpClient.download() 完成，本层只负责拼路径；
- 上传依赖 utils/file_utils.build_upload_file() 构造 multipart 表单。

使用示例：
    fapi = FileApi()
    biz = fapi.upload("data/avatar.png")             # 上传
    path = fapi.download("avatar.png", "downloads/") # 下载回本地
"""

from apis.base_api import BaseApi
from common.http_client import BizResponse


class FileApi(BaseApi):
    """文件管理接口"""

    PREFIX = "/api/file"

    def upload(self, file_path: str, field_name: str = "file") -> BizResponse:
        """
        上传文件

        对应接口: POST /api/file/upload（multipart/form-data 表单）

        实现说明：本方法不自己处理 multipart 细节，而是委托给
        client.upload()——后者通过 utils/file_utils.build_upload_file()
        构造文件表单，并临时摘掉默认的 Content-Type: application/json 头，
        让 requests 自动生成带 boundary 的 multipart 头，否则服务端无法解析。

        Args:
            file_path:  本地文件路径
            field_name: 表单字段名（默认 "file"，须与服务端约定的字段名一致）

        Returns:
            BizResponse, data 包含 filename, size, path

        Example:
            biz = FileApi().upload("data/avatar.png")
            # 实际表单字段: file=avatar.png 的二进制内容
            server_name = biz.data["filename"]   # 服务端保存后的文件名，供下载用
        """
        # file_path 透传给 HttpClient.upload()；field_name 控制表单字段名
        return self.client.upload(f"{self.PREFIX}/upload", file_path,
                                  field_name=field_name)

    def download(self, filename: str, save_path: str) -> str:
        """
        下载文件

        对应接口: GET /api/file/download/{filename}（流式响应）

        实现说明：委托给 client.download()——以 stream=True 逐块读取响应
        并写入本地文件（保存目录不存在时会自动创建），
        不会把整个文件一次性读进内存，适合大文件。

        注意返回值是本地文件路径（字符串）而不是 BizResponse，
        因为下载接口走的是流式写入，没有统一的 JSON 业务响应。

        Args:
            filename:  服务端文件名
            save_path: 本地保存路径

        Returns:
            保存后的文件绝对路径

        Example:
            path = FileApi().download("avatar.png", "downloads/")
            # 实际请求: GET /api/file/download/avatar.png → 保存到 downloads/
            assert Path(path).exists()           # 下载完成后本地文件应存在
        """
        # filename 直接拼进 URL 路径: /api/file/download/avatar.png
        return self.client.download(f"{self.PREFIX}/download/{filename}", save_path)
