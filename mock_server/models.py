"""Mock被测系统 - 数据库模型
使用 SQLite 持久化存储（开箱即用，无需安装 MySQL）
- 数据落盘：重启 Mock 服务不丢数据，可被测试框架 db_consistency 直接校验
- 与测试框架 common/db_utils.py 共享同一个 DB 文件（driver=sqlite）

本文件是 mock 服务的"数据访问层"：
- 定义 users/products/orders 三张表的建表语句（_SCHEMA）；
- 提供每张表最基础的 CRUD 函数，供 routers/ 层调用；
- 提供 JWT 生成/校验、MD5 密码哈希等认证工具函数。
所有函数都是"一次一连接"的薄封装，接口行为刻意简单直白，便于测试断言。
"""
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

import jwt

# JWT 签名密钥与算法（mock 环境硬编码即可；签出的 Token 用同样的密钥才能验签通过）
JWT_SECRET = "vshop_test_secret_key_2024"
JWT_ALGORITHM = "HS256"          # 对称加密：签发和校验用同一个密钥
TOKEN_EXPIRE_HOURS = 2           # 正常 Token 有效期 2 小时

# SQLite 数据库文件（位于 mock_server/ 目录，与测试框架共享同一路径）
# Path(__file__) → mock_server/models.py，.resolve().parent → mock_server/ 目录
DB_PATH = Path(__file__).resolve().parent / "vshop_mock.db"

# 建表语句：三张核心业务表。CREATE TABLE IF NOT EXISTS 保证幂等——
# 每次 _get_connection() 都会执行一遍，但只有首次才真正建表
_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    username   TEXT UNIQUE NOT NULL,
    password   TEXT NOT NULL,
    email      TEXT NOT NULL DEFAULT '',
    phone      TEXT NOT NULL DEFAULT '',
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    price       REAL NOT NULL,
    stock       INTEGER NOT NULL DEFAULT 0,
    description TEXT NOT NULL DEFAULT '',
    created_at  TEXT
);

CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    items       TEXT NOT NULL,
    total_price REAL NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  TEXT
);
"""


def _get_connection() -> sqlite3.Connection:
    """每次操作独立连接（线程安全），连接时幂等建表

    FastAPI 默认可能用线程池并发处理请求，sqlite3 连接默认不能跨线程复用，
    所以每次查询都新建一个短连接，用完即关，天然规避线程安全问题。
    timeout=30：遇到数据库被其他连接锁定时最多等 30 秒再报错。
    """
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row   # 让查询结果支持下标/键访问，dict(row) 才能转成字典
    conn.executescript(_SCHEMA)      # 幂等建表：文件不存在会自动创建库和表
    return conn


def _query_all(sql: str, params: tuple = ()) -> list:
    """执行 SELECT 并返回字典列表（每行一个 dict，列名即键名）"""
    with closing(_get_connection()) as conn:      # closing 保证连接必定关闭
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def _query_one(sql: str, params: tuple = ()) -> dict:
    """执行 SELECT 并返回首行（无结果返回 None）"""
    rows = _query_all(sql, params)
    return rows[0] if rows else None


def _execute(sql: str, params: tuple = ()) -> int:
    """执行写操作并返回自增主键 lastrowid

    with conn: 是 sqlite3 的事务上下文管理器——块内代码成功则自动 commit，
    抛异常则自动 rollback，保证写操作要么完整生效要么完全回滚。
    """
    with closing(_get_connection()) as conn:
        with conn:  # 成功自动 commit，异常自动 rollback
            return conn.execute(sql, params).lastrowid


def reset_db() -> None:
    """清空全部数据（测试隔离 / 一键重置 Mock 数据）"""
    with closing(_get_connection()) as conn:
        with conn:
            # 依次清空三张业务表的数据
            conn.execute("DELETE FROM users")
            conn.execute("DELETE FROM products")
            conn.execute("DELETE FROM orders")
            # sqlite_sequence 记录 AUTOINCREMENT 的自增计数器，
            # 一并删除才能让 id 从 1 重新开始，保证重置后的测试数据可预期
            conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('users','products','orders')")


def _order_to_dict(data: dict) -> dict:
    """订单行转 dict，并把 items JSON 反序列化为列表"""
    if data is not None and isinstance(data.get("items"), str):
        # items 落库时是 JSON 字符串，取出后还原成列表
        data["items"] = json.loads(data["items"])   # '[{"product_id":1,...}]' → [{"product_id":1,...}]
    return data


# ================================================================
# 用户表
# ================================================================

def insert_user(username: str, password: str, email: str = "", phone: str = "") -> dict:
    """新增用户，返回完整用户记录"""
    user_id = _execute(
        "INSERT INTO users (username, password, email, phone, created_at) VALUES (?, ?, ?, ?, ?)",
        # created_at 记录插入时刻（ISO 格式字符串），便于测试断言数据的新鲜度
        (username, password, email, phone, datetime.now().isoformat()),
    )
    return get_user(user_id)


def find_user_by_username(username: str) -> dict:
    """按用户名查用户（注册/登录用）"""
    return _query_one("SELECT * FROM users WHERE username = ?", (username,))


def get_user(user_id: int) -> dict:
    """按 ID 查用户"""
    return _query_one("SELECT * FROM users WHERE id = ?", (user_id,))


def list_users() -> list:
    """用户列表"""
    return _query_all("SELECT * FROM users ORDER BY id")


def update_user(user_id: int, email: str = None, phone: str = None) -> dict:
    """部分更新用户信息，返回更新后的记录

    email/phone 传 None 表示"不改这个字段"，保留旧值；实现了 PATCH 式的部分更新语义。
    """
    user = get_user(user_id)          # 先取旧值，用于回填未更新的字段
    if user is None:
        return None
    _execute(
        "UPDATE users SET email = ?, phone = ? WHERE id = ?",
        (
            email if email is not None else user["email"],  # 传 None → 沿用旧值
            phone if phone is not None else user["phone"],
            user_id,
        ),
    )
    return get_user(user_id)          # 重新查库，返回更新后的完整记录


def delete_user(user_id: int) -> None:
    """删除用户"""
    _execute("DELETE FROM users WHERE id = ?", (user_id,))


# ================================================================
# 商品表
# ================================================================

def insert_product(name: str, price: float, stock: int = 0, description: str = "") -> dict:
    """新增商品，返回完整商品记录"""
    product_id = _execute(
        "INSERT INTO products (name, price, stock, description, created_at) VALUES (?, ?, ?, ?, ?)",
        (name, price, stock, description, datetime.now().isoformat()),
    )
    return get_product(product_id)


def get_product(product_id: int) -> dict:
    """按 ID 查商品"""
    return _query_one("SELECT * FROM products WHERE id = ?", (product_id,))


def list_products() -> list:
    """商品列表"""
    return _query_all("SELECT * FROM products ORDER BY id")


def update_product(product_id: int, name: str, price: float, stock: int, description: str) -> dict:
    """全量更新商品，返回更新后的记录

    与 update_user 的部分更新不同，这里四个字段全部覆盖写入（调用方需先查旧值再拼接），
    下单扣库存正是靠"读旧库存 → 全量写新库存"来实现的。
    """
    _execute(
        "UPDATE products SET name = ?, price = ?, stock = ?, description = ? WHERE id = ?",
        (name, price, stock, description, product_id),
    )
    return get_product(product_id)


def delete_product(product_id: int) -> None:
    """删除商品"""
    _execute("DELETE FROM products WHERE id = ?", (product_id,))


# ================================================================
# 订单表
# ================================================================

def insert_order(user_id: int, items: list, total_price: float, status: str = "pending") -> dict:
    """新增订单（items 以 JSON 落库），返回完整订单记录"""
    order_id = _execute(
        "INSERT INTO orders (user_id, items, total_price, status, created_at) VALUES (?, ?, ?, ?, ?)",
        # items 是 Python 列表，SQLite 没有数组类型，故序列化为 JSON 文本存储
        (user_id, json.dumps(items, ensure_ascii=False), total_price, status, datetime.now().isoformat()),
    )
    return get_order(order_id)


def get_order(order_id: int) -> dict:
    """按 ID 查订单（items 反序列化为列表）"""
    return _order_to_dict(_query_one("SELECT * FROM orders WHERE id = ?", (order_id,)))


def list_orders_by_user(user_id: int) -> list:
    """当前用户的订单列表"""
    return [
        _order_to_dict(row)   # 每行都要把 items JSON 还原成列表
        for row in _query_all("SELECT * FROM orders WHERE user_id = ? ORDER BY id", (user_id,))
    ]


def cancel_order(order_id: int) -> None:
    """取消订单（状态置为 cancelled）"""
    _execute("UPDATE orders SET status = ? WHERE id = ?", ("cancelled", order_id))


# ================================================================
# 认证工具（JWT / MD5）
# ================================================================

def hash_password(password: str) -> str:
    """MD5 摘要密码：'123456' → 'e10adc3949ba59abbe56e057f20f883e'

    生产环境应用 bcrypt 等加盐算法，mock 服务只用 MD5 是因为
    测试框架需要能自己算出同样的哈希来构造/校验测试账号的密码。
    """
    return hashlib.md5(password.encode()).hexdigest()


def create_token(user_id: int, username: str) -> str:
    """签发 JWT：把用户身份写进 payload，用 HS256 + 密钥签名，服务端无需存 session

    payload 包含：user_id/username（身份信息）、exp（过期时间，2 小时后）、iat（签发时间）。
    pyjwt 在 encode 时会校验 exp 是否有效，签出的形如 "xxxx.yyyy.zzzz" 三段式字符串。
    """
    payload = {
        "user_id": user_id,
        "username": username,
        "exp": datetime.utcnow() + timedelta(hours=TOKEN_EXPIRE_HOURS),   # 过期时间 = 现在 + 2h
        "iat": datetime.utcnow(),                                         # 签发时间 = 现在
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_token(token: str) -> dict:
    """验证Token，返回payload或抛出异常

    jwt.decode 会同时做两件事：验签（密钥不匹配 → 抛 InvalidSignatureError）
    和查 exp（已过期 → 抛 ExpiredSignatureError），任一失败都说明 Token 无效。
    """
    return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])


def get_expired_token(user_id: int, username: str) -> str:
    """生成已过期的Token（用于测试异常场景）

    exp 设为 1 小时前、iat 设为 3 小时前，签出的 Token 必然验签失败，
    供测试"过期 Token 应返回 401"这类异常分支使用。
    """
    payload = {
        "user_id": user_id,
        "username": username,
        "exp": datetime.utcnow() - timedelta(hours=1),   # 过期时间 = 1 小时前 → 已过期
        "iat": datetime.utcnow() - timedelta(hours=3),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
