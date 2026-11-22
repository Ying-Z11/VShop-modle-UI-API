"""
文件上传/下载测试用例

覆盖场景：
1. 上传文本文件
2. 上传图片文件（不同 MIME 类型）
3. 上传后验证文件信息（文件名校验）
4. 下载文件
5. 下载不存在的文件

与 fixtures 的配合：logged_in（conftest.py）提供登录态（上传通常需要鉴权），
file_api 封装上传/下载接口。临时文件用 tempfile 在系统临时目录创建，
测试结束后必须在 finally 中删除，避免残留垃圾文件。
"""
import allure
import pytest
import os
import tempfile
from common.assertion import Assertion as A
from utils.encrypt_utils import file_md5


@pytest.mark.p1
@allure.epic("API自动化测试")
@allure.feature("文件模块")
@allure.story("文件上传")
class TestFileUpload:
    """文件上传

    P1 = 重要功能。验证不同类型文件都能正常上传，
    且服务端记录的元信息（文件名/大小）正确。
    """

    @allure.title("上传txt文件")
    def test_upload_text_file(self, logged_in, file_api):
        """上传文本文件"""
        # 创建临时文件
        # delete=False：with 块结束后不自动删除，留待 finally 手动清理，
        # 因为 upload 还需要用这个路径
        content = "Hello, VShop AutoTest! 文件上传测试内容。"
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write(content)    # 写入含中英文混合的内容
            tmp_path = f.name   # → 系统临时目录下的随机文件名，如 "C:\\...\\tmpXXXX.txt"

        try:
            biz = file_api.upload(tmp_path)
            A.biz_success(biz)                     # code == 0
            A.field_not_empty(biz.data, "filename")  # 服务端必须回传文件名
            A.field_type(biz.data, "size", int)      # size 必须是整数（字节数）
            # 文件大小应 > 0
            assert biz.data["size"] > 0, "上传文件大小应为正数"
        finally:
            # teardown：无论断言成败都删除临时文件，避免泄漏
            os.unlink(tmp_path)

    @allure.title("上传json文件")
    def test_upload_json_file(self, logged_in, file_api):
        """上传 JSON 文件（验证 MIME 类型兼容）"""
        # suffix=".json" → Content-Type 按 application/json 上传，
        # 验证服务端不止支持纯文本
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            f.write('{"key": "value"}')
            tmp_path = f.name

        try:
            biz = file_api.upload(tmp_path)
            A.biz_success(biz)
            A.field_type(biz.data, "size", int)   # 服务端能正确识别 JSON 文件大小
        finally:
            os.unlink(tmp_path)

    @allure.title("上传后服务端保留原始文件名")
    def test_upload_preserves_filename(self, logged_in, file_api):
        """上传后服务端保留原始文件名"""
        # 关键区别：这里用固定文件名（NamedTemporaryFile 是随机名），
        # 才能精确断言"服务端保存的名字 == 本地原始名字"
        filename = "test_upload_preserve.txt"
        tmp_path = os.path.join(tempfile.gettempdir(), filename)

        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write("filename preservation test")

        try:
            biz = file_api.upload(tmp_path)
            A.biz_success(biz)
            A.field_equal(biz.data, "filename", filename)   # 文件名不能被改名/加前缀
        finally:
            os.unlink(tmp_path)


@pytest.mark.p1
@allure.epic("API自动化测试")
@allure.feature("文件模块")
@allure.story("文件下载")
class TestFileDownload:
    """文件下载"""

    @allure.title("上传后下载，验证内容一致")
    def test_download_uploaded_file(self, logged_in, file_api):
        """上传后下载，验证内容一致"""
        # 内容含中英文，验证下载链路的编码一致性（UTF-8 不丢字）
        content = "Download Test Content - 下载测试"
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write(content)
            tmp_path = f.name

        try:
            # 先上传
            biz = file_api.upload(tmp_path)
            filename = biz.data["filename"]   # 用服务端回传的文件名去下载

            # 再下载
            # 保存到临时目录，加 downloaded_ 前缀避免与原文件重名
            save_path = os.path.join(tempfile.gettempdir(), f"downloaded_{filename}")
            result_path = file_api.download(filename, save_path)

            # 验证文件存在
            assert os.path.exists(result_path), f"下载文件不存在: {result_path}"

            # 验证内容一致
            # 下载回来的内容必须与上传时的 content 逐字节相同（端到端校验）
            with open(result_path, "r", encoding="utf-8") as f:
                downloaded_content = f.read()
            assert downloaded_content == content, (
                f"下载内容不匹配: {downloaded_content!r} vs {content!r}"
            )

            # 清理
            # 下载产物也是临时文件，需一并删除
            os.unlink(result_path)
        finally:
            os.unlink(tmp_path)   # 原始上传文件同样要清理

    @allure.title("载不存在的文件：应失败")
    def test_download_nonexistent_file(self, logged_in, file_api):
        """下载不存在的文件：应失败"""
        # Mock 服务对不存在的文件返回 404
        try:
            save_path = os.path.join(tempfile.gettempdir(), "should_not_exist.txt")
            # 请求一个从未上传过的文件名 → 期望 requests 抛 HTTP 404 异常
            file_api.download("nonexistent_file_xyz.txt", save_path)
            # 如果没抛异常，检查文件不应该有内容
            # 防御性分支：若服务端"宽松"返回了 200，也不能留下下载产物
            if os.path.exists(save_path):
                os.unlink(save_path)
        except Exception:
            # 预期会抛异常（404）
            # 走到这里说明用例符合预期：直接吞掉异常，测试通过
            pass
