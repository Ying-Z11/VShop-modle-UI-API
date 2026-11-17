"""JWT Token 解析工具

本模块负责解析（必要时验证）JWT Token，并从中提取业务信息：
- 解出 payload（claims）：user_id、username、exp（过期时间）、iat（签发时间）等；
- 判断 Token 是否过期、计算剩余有效期。

在项目中的角色：
- Mock 服务签发的 JWT 与本模块共享同一个密钥/算法（JWT_SECRET / HS256），
  测试用例据此验证登录态：断言 Token 中的用户身份、有效期是否符合预期；
- get_all_claims() 常用于把 Token 内容写入测试报告，方便排查失败用例。

JWT 结构回顾："header.payload.signature" 三段，每段是 URL 安全 Base64 编码的
JSON（header 和 payload）或签名字节（signature）。payload 本身只是编码而非加密，
任何人都能解码看到内容——签名的作用只是防篡改，因此"不验签直接解码"在测试
调试场景是安全且常用的手段。
"""

import base64
import json
import time
from typing import Optional, Any


# Mock 服务使用的密钥（测试专用，生产应从配置读取）
# 密钥必须与 Mock 服务签发 Token 时的密钥完全一致，否则验签必然失败
JWT_SECRET = "vshop_test_secret_key_2024"
JWT_ALGORITHM = "HS256"  # HMAC-SHA256：对称签名，同一个密钥既用于签发也用于验证


def decode_payload(token: str, verify: bool = True, secret: str = JWT_SECRET) -> dict:
    """
    解析 JWT Token 的 payload 部分

    Args:
        token:  JWT 字符串
        verify: 是否验证签名（默认 True）
        secret: 签名密钥

    Returns:
        payload 字典，包含 user_id, username, exp, iat 等字段

    Raises:
        ValueError: Token 格式无效或签名验证失败

    Example:
        decode_payload(token) → {"user_id": 1, "username": "test", ...}
    """
    try:
        import jwt  # PyJWT 库：延迟导入，未安装时才走手动解析的 fallback

        if verify:
            # 验签解码：密钥或签名不匹配会抛 InvalidSignatureError，
            # Token 过期会抛 ExpiredSignatureError（这里不捕获，由上层处理）
            return jwt.decode(token, secret, algorithms=[JWT_ALGORITHM])
        else:
            # 不验证签名，仅解析（调试用）
            # options={"verify_signature": False} 同时也会跳过 exp 过期检查，
            # 因此过期 Token 也能正常解出 payload —— is_expired() 正是靠这一点工作
            return jwt.decode(token, options={"verify_signature": False})
    except ImportError:
        # PyJWT 未安装时的 fallback：手动解析（不验证签名）
        return _manual_decode(token)


def _manual_decode(token: str) -> dict:
    """
    手动解析 JWT payload（不验证签名，纯 Base64 解码）

    仅在 PyJWT 不可用时使用
    """
    # 标准 JWT 固定为 header.payload.signature 三段，以 "." 分隔
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError(f"JWT Token 格式无效：期望 3 段，实际 {len(parts)} 段")

    # 补齐 Base64 padding
    # JWT 规范要求编码时去掉末尾的 "="（URL 安全 Base64），但 Python 的
    # 解码函数要求长度是 4 的倍数，所以要手动补回 padding
    payload_b64 = parts[1]
    padding = 4 - len(payload_b64) % 4   # 例如长度 10 → 4-2=2，需补 2 个 "="
    if padding != 4:                     # 长度恰为 4 的倍数时 padding=4，表示不用补
        payload_b64 += "=" * padding

    try:
        # urlsafe_b64decode：JWT 编码用 "-"/"_" 替代了标准 Base64 的 "+"/"_"，
        # 必须用 URL 安全变体解码，否则遇到含 "-"/"_" 的 payload 会解错
        payload_bytes = base64.urlsafe_b64decode(payload_b64)
        return json.loads(payload_bytes)  # payload 本质是一段 JSON 文本
    except Exception as e:
        raise ValueError(f"JWT payload 解析失败: {e}")


def get_user_id(token: str) -> Optional[int]:
    """从 Token 中提取 user_id"""
    payload = decode_payload(token)
    # get 而非 []：字段缺失时返回 None 而不是抛 KeyError，由调用方决定如何处理
    return payload.get("user_id")


def get_username(token: str) -> Optional[str]:
    """从 Token 中提取 username"""
    payload = decode_payload(token)
    return payload.get("username")


def is_expired(token: str) -> bool:
    """
    判断 Token 是否过期

    使用不安全解码（不验证签名），因为过期 Token 在 verify=True 时会
    直接抛出 ExpiredSignatureError，而非正常返回 payload。

    Returns:
        True 表示已过期（或即将在 5 秒内过期）
    """
    payload = decode_payload(token, verify=False)  # 过期 Token 只能靠跳过验签来解析
    exp = payload.get("exp", 0)
    # exp 是签发时写入的过期 Unix 时间戳（秒）；与当前时间比较即得是否过期。
    # 额外加 5 秒缓冲：把"还剩不到 5 秒"的 Token 也视为已过期，
    # 避免边界时刻判断结果在毫秒间翻转导致用例不稳定
    return exp < (time.time() + 5)


def remaining_seconds(token: str) -> int:
    """
    获取 Token 剩余有效时间（秒）

    同理使用不安全解码，避免过期 Token 被 PyJWT 直接拒绝。

    Returns:
        剩余秒数，已过期返回 0
    """
    payload = decode_payload(token, verify=False)
    exp = payload.get("exp", 0)
    remaining = int(exp - time.time())  # exp 减当前时间：正数=还剩多久，负数=已过期多久
    return max(remaining, 0)
    # max(..., 0)：把负数截断为 0，保证返回值语义是"剩余秒数"而非"超时秒数"


def get_all_claims(token: str) -> dict:
    """
    获取 Token 的所有 claims

    Returns:
        {
            "user_id": 1,
            "username": "test",
            "exp": 1234567890,
            "iat": 1234567890,
            "is_expired": False,
            "remaining_seconds": 3600
        }
    """
    payload = decode_payload(token, verify=False)  # 原始 claims
    return {
        **payload,                        # 展开原始字段，再补两个派生的便捷字段
        "is_expired": is_expired(token),  # 是否过期（含 5 秒缓冲）
        "remaining_seconds": remaining_seconds(token),  # 剩余有效期，已过期为 0
    }
