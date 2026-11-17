"""加密工具：MD5 / Base64 封装

本模块对 hashlib / base64 标准库做一层薄封装，提供测试中常用的"编码/摘要"
操作。注意：MD5 和 Base64 都不是加密——MD5 是单向哈希（不可逆，用于比对
一致性），Base64 只是编码（可逆，用于传输表示）。

在项目中的角色：
- 登录用例的密码入参经 md5() 处理后发送，与 Mock 服务 models.hash_password
  的实现保持一致，保证两端算出的哈希值相同、断言才能通过；
- basic_auth_header() 用于构造需要 HTTP Basic 认证的接口请求头；
- file_md5() 在文件上传/下载用例中校验文件内容是否完整（比大小更可靠，
  内容一致但传输被截断时文件大小可能碰巧相同，而哈希不会）。
"""

import hashlib
import base64


def md5(text: str) -> str:
    """
    计算字符串的 MD5 哈希值（32 位小写十六进制）

    与 Mock 服务 models.hash_password 保持一致

    Example:
        md5("123456") → "e10adc3949ba59abbe56e057f20f883e"
    """
    # hashlib 只接受字节，所以先按 UTF-8 编码；hexdigest() 输出 32 位小写
    # 十六进制字符串（每个字节 2 个字符 × 16 字节摘要 = 32 字符）
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def md5_upper(text: str) -> str:
    """MD5 大写格式（部分系统使用）"""
    # 复用 md5() 再转大写：不同系统对哈希大小写约定不一，提供两种形态备用
    return md5(text).upper()


def base64_encode(text: str) -> str:
    """
    Base64 编码

    Example:
        base64_encode("admin:123456") → "YWRtaW46MTIzNDU2"
    """
    # 链路：str --UTF-8编码--> bytes --b64encode--> bytes --解码--> str。
    # b64encode 只处理字节，所以两头各有一次编码/解码
    return base64.b64encode(text.encode("utf-8")).decode("utf-8")


def base64_decode(encoded: str) -> str:
    """
    Base64 解码

    Example:
        base64_decode("YWRtaW46MTIzNDU2") → "admin:123456"
    """
    try:
        # 输入若含非法字符（长度非 4 的倍数、混入空白等），b64decode 会抛异常，
        # 统一转成 ValueError 让上层拿到一致的错误类型
        return base64.b64decode(encoded.encode("utf-8")).decode("utf-8")
    except Exception as e:
        raise ValueError(f"Base64 解码失败: {e}")


def basic_auth_header(username: str, password: str) -> str:
    """
    生成 HTTP Basic Auth 头

    Example:
        basic_auth_header("admin", "123456") → "Basic YWRtaW46MTIzNDU2"
    """
    # HTTP Basic 认证规范：把 "用户名:密码"（冒号分隔）做 Base64 编码后
    # 放进 Authorization 头，前缀固定为 "Basic "（含空格）
    credentials = f"{username}:{password}"   # "admin:123456"
    return f"Basic {base64_encode(credentials)}"


def file_md5(file_path: str) -> str:
    """
    计算文件的 MD5 值（用于文件上传/下载校验）

    Args:
        file_path: 文件路径

    Returns:
        32 位十六进制 MD5
    """
    hash_md5 = hashlib.md5()
    with open(file_path, "rb") as f:
        # 分块读取（每次 8KB）而不是一次性读入：文件可能很大，全读会占爆内存。
        # iter(callable, sentinel) 写法：反复调用 lambda 读下一块，读到 b""（EOF）
        # 时停止——这是 Python 分块读文件的标准惯用法
        for chunk in iter(lambda: f.read(8192), b""):
            hash_md5.update(chunk)   # 逐块喂数据，等价于对整个文件内容算 MD5
    return hash_md5.hexdigest()
