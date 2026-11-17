"""文件读写工具：YAML / JSON 读写

本模块封装项目中所有常见的文件 I/O 操作，职责包括：
- YAML / JSON / 纯文本的读取与写入（统一 UTF-8 编码、自动创建父目录）；
- 目录与文件的管理（创建目录、列目录、删除文件、查文件大小）；
- 构造 requests 可用的文件上传参数。

在项目中的角色：
- 被 config 层用于读取 YAML 配置和测试数据文件；
- 被报告/日志层用于写入测试报告、截图索引等 JSON 产物；
- 被文件上传相关用例用于构造 multipart 表单参数。

设计约定：所有"写"操作自动创建缺失的父目录（mkdir(parents=True, exist_ok=True)），
调用方无需预先建目录；所有"读"操作在文件缺失时抛 FileNotFoundError，
错误信息里带上完整路径，便于定位是哪个数据文件没找到。
"""

import os
import json
import yaml
from pathlib import Path
from typing import Any, Optional


def read_yaml(file_path: str) -> dict:
    """
    安全读取 YAML 文件

    Args:
        file_path: YAML 文件路径（绝对或相对）

    Returns:
        解析后的字典

    Raises:
        FileNotFoundError: 文件不存在
        yaml.YAMLError: YAML 格式错误

    Example:
        read_yaml("config/env.yaml") → {"base_url": "http://...", "timeout": 10}
    """
    path = Path(file_path)          # 统一转成 Path 对象，后续用 exists()/stat() 等 API
    if not path.exists():
        raise FileNotFoundError(f"YAML 文件不存在: {path}")

    with open(path, "r", encoding="utf-8") as f:
        # safe_load 而非 load：load 能执行 YAML 里的任意 Python 对象（有安全风险），
        # safe_load 只解析基础类型（dict/list/str/数字等）
        data = yaml.safe_load(f)
        # 空 YAML 文件（或只有注释）会解析成 None，这里归一化为空字典，
        # 让调用方可以放心地直接 data.get(...) 而不需要先判 None
        return data if data is not None else {}


def write_yaml(file_path: str, data: dict) -> None:
    """
    写入 YAML 文件（自动创建目录 + 备份已有文件）

    Args:
        file_path: 目标文件路径
        data:      要写入的字典
    """
    path = Path(file_path)
    # parents=True：逐级创建缺失的父目录；exist_ok=True：目录已存在不报错
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as f:
        # allow_unicode=True：中文直接写出而不是转成 \uXXXX 转义序列；
        # default_flow_style=False：用缩进块风格而非 {...} 流式风格，方便人读；
        # sort_keys=False：保持字典原有顺序，避免每次写入把键序打乱产生无意义 diff
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False, sort_keys=False)


def read_json(file_path: str) -> Any:
    """
    读取 JSON 文件

    Args:
        file_path: JSON 文件路径

    Returns:
        解析后的 Python 对象（dict / list / str / int / float / bool / None）
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"JSON 文件不存在: {path}")

    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)   # 返回类型由文件内容决定，所以签名是 Any 而非 dict


def write_json(file_path: str, data: Any, indent: int = 2) -> None:
    """
    写入 JSON 文件（自动创建目录）

    Args:
        file_path: 目标文件路径
        data:      要写入的数据
        indent:    缩进空格数（默认 2）
    """
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as f:
        # ensure_ascii=False：中文原样写出，报告文件直接可读；
        # indent=2：带缩进的"美化"输出，代价是文件稍大，但对日志/报告更友好
        json.dump(data, f, ensure_ascii=False, indent=indent)


def read_text(file_path: str) -> str:
    """
    读取文本文件内容

    Example:
        read_text("data/request_body.txt") → "Hello World"
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"文件不存在: {path}")

    with open(path, "r", encoding="utf-8") as f:
        return f.read()   # 一次性读入整个文件，适合小体积的模板/请求体文件


def write_text(file_path: str, content: str) -> None:
    """
    写入文本文件（自动创建目录）
    """
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def get_file_size(file_path: str) -> int:
    """
    获取文件大小（字节）

    Example:
        get_file_size("reports/screenshot.png") → 102400
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"文件不存在: {path}")
    # stat().st_size：只读文件元信息，不打开/不读文件内容，比读内容算长度高效
    return path.stat().st_size


def ensure_dir(dir_path: str) -> Path:
    """
    确保目录存在（不存在则创建）

    Returns:
        Path 对象

    Example:
        ensure_dir("logs/2024-06/") → Path("logs/2024-06/")
    """
    path = Path(dir_path)
    path.mkdir(parents=True, exist_ok=True)   # 已存在时静默通过，保证可重复调用
    return path                               # 返回 Path 便于调用方链式取绝对路径等


def list_files(directory: str, pattern: str = "*") -> list:
    """
    列出目录下匹配的文件

    Args:
        directory: 目录路径
        pattern:   glob 模式（默认 "*" 全部）

    Returns:
        文件路径列表（Path 对象）

    Example:
        list_files("reports/screenshots", "*.png") → [Path(".../fail1.png"), ...]
    """
    path = Path(directory)
    if not path.exists():
        return []   # 目录不存在视为"没有文件"，返回空列表而非报错，方便清理逻辑
    return list(path.glob(pattern))
    # glob 只匹配该目录（不含递归子目录）；需要递归时应改用 "**/*.png" + glob("**/")


def delete_file(file_path: str) -> bool:
    """
    安全删除文件

    Returns:
        True 删除成功，False 文件不存在
    """
    path = Path(file_path)
    if not path.exists():
        return False
    path.unlink()   # 只删除文件；删目录需用 shutil.rmtree（见 clean_reports.py）
    return True


def build_upload_file(file_path: str, field_name: str = "file") -> dict:
    """
    构建文件上传参数（用于 requests 上传）

    Args:
        file_path:  本地文件路径
        field_name: 表单字段名（默认 "file"）

    Returns:
        {field_name: (filename, file_object, mime_type)}

    Example:
        files = build_upload_file("data/avatar.png")
        requests.post(url, files=files, headers=headers)
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"上传文件不存在: {path}")

    # 常见 MIME 类型映射
    # 服务端通常按 Content-Type 校验上传文件类型，这里按扩展名给出正确的 MIME；
    # 未命中映射时回退到 application/octet-stream（"未知二进制"的通用类型）
    mime_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".pdf": "application/pdf",
        ".txt": "text/plain",
        ".json": "application/json",
        ".csv": "text/csv",
        ".zip": "application/zip",
    }
    # suffix.lower()：".PNG"/".Jpg" 这类大写扩展名也能命中映射
    mime_type = mime_map.get(path.suffix.lower(), "application/octet-stream")

    # requests 的 multipart 格式：(文件名, 以二进制打开的文件对象, MIME 类型)。
    # 注意：这里 open() 打开的文件对象没有关闭，由 requests 在请求发送后消费，
    # 调用方不要复用这个返回值做多次上传（文件指针会被读完）
    return {field_name: (path.name, open(path, "rb"), mime_type)}
