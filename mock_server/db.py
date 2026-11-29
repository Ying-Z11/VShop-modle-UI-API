"""Mock 服务的数据库访问层：SQLite / MySQL 双驱动

为什么要单独一层：
- 连接方式、SQL 方言（占位符 / 自增主键 / 建表语法 / 重置自增）在两个库之间不同，
  统一收在本模块；models.py 只留业务 CRUD 与 JWT/MD5 工具函数。
- 测试框架的 common/db_utils.py 读同一份 config/<env>.yaml 的 database.*，
  两边指向同一个库，db_consistency 校验的才是"被测系统真正写进去的数据"。

驱动选择（database.driver）：
- sqlite：零安装，文件路径取 database.file（默认 mock_server/vshop_mock.db），
  库文件与表不存在时自动创建；
- mysql：PyMySQL，首次连接自动 CREATE DATABASE IF NOT EXISTS，再建表。

占位符约定（两边风格相反，各自在适配函数里收敛）：
- 本层（Mock 服务）：SQL 统一写 SQLite 风格 `?`，driver=mysql 时换成 `%s`；
- 测试框架（common/db_utils.py）：SQL 统一写 MySQL 风格 `%s`，driver=sqlite 时换成 `?`。
  所以模型层和用例层的 SQL 都不需要为了换库改写。

线程安全：每次操作新建短连接、用完即关。sqlite3 与 pymysql 的连接都不能跨线程
复用，而 FastAPI 会用线程池并发处理请求，短连接天然规避了这个问题。
"""
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import yaml

# 项目根目录：mock_server/db.py → parent.parent
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# SQLite 默认落盘位置（database.file 未配置时使用）
DEFAULT_SQLITE_FILE = Path(__file__).resolve().parent / "vshop_mock.db"

# 三张业务表，reset_tables() 与建表都按这个顺序处理
TABLES = ("users", "products", "orders")


# ================================================================
# 1. 读取配置（与 config/settings.py 同源：TEST_ENV → config/<env>.yaml）
# ================================================================

def _load_database_config() -> dict:
    """从 config/<TEST_ENV>.yaml 中取出 database 节

    这里刻意不 import config.settings：
    那会把测试框架的日志系统（loguru 文件 sink）一起拉进 Mock 进程，
    导致两个进程同时写 logs/test_run.log。Mock 只需要 database 这一节。
    """
    env = os.getenv("TEST_ENV", "dev").lower()
    config_file = PROJECT_ROOT / "config" / f"{env}.yaml"
    if not config_file.exists():
        # 配置文件缺失时不阻塞 Mock 启动，退化成 SQLite 默认配置
        print(f"[Mock DB] 未找到配置文件 {config_file}，回退为 SQLite 默认配置")
        return {}
    with open(config_file, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data.get("database", {}) or {}


_CONF = _load_database_config()

# 驱动名统一小写比较，避免 YAML 里写成 MySQL / MYSQL 时不生效
DRIVER = str(_CONF.get("driver", "sqlite")).lower()

# SQLite 文件：相对路径按项目根解析（与 db_utils.py 保持一致）
SQLITE_FILE = Path(_CONF.get("file") or DEFAULT_SQLITE_FILE)
if not SQLITE_FILE.is_absolute():
    SQLITE_FILE = PROJECT_ROOT / SQLITE_FILE

MYSQL_CONF = {
    "host": _CONF.get("host", "127.0.0.1"),
    "port": int(_CONF.get("port", 3306)),
    "user": _CONF.get("user", "root"),
    "password": _CONF.get("password", ""),
    "database": _CONF.get("database", "vshop_dev"),
    "charset": _CONF.get("charset", "utf8mb4"),
}


# ================================================================
# 2. 建表语句（两套方言）
# ================================================================

# SQLite：自增靠 AUTOINCREMENT，类型宽松（TEXT/REAL 即可）
_SCHEMA_SQLITE = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        username   TEXT UNIQUE NOT NULL,
        password   TEXT NOT NULL,
        email      TEXT NOT NULL DEFAULT '',
        phone      TEXT NOT NULL DEFAULT '',
        created_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS products (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        name        TEXT NOT NULL,
        price       REAL NOT NULL,
        stock       INTEGER NOT NULL DEFAULT 0,
        description TEXT NOT NULL DEFAULT '',
        created_at  TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS orders (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER NOT NULL,
        items       TEXT NOT NULL,
        total_price REAL NOT NULL,
        status      TEXT NOT NULL DEFAULT 'pending',
        created_at  TEXT
    )
    """,
]


# MySQL：
# - INTEGER PRIMARY KEY AUTOINCREMENT → INT ... AUTO_INCREMENT + PRIMARY KEY
# - TEXT 不能带 DEFAULT ''（8.0.13 前直接报 1101），改用 VARCHAR
# - price/total_price 用 DOUBLE 而不是 DECIMAL：DECIMAL 会被 PyMySQL 返回成
#   Decimal 对象，与接口返回的 float 直接比较永远不相等（db_consistency 会全红）
# - created_at 用 VARCHAR(32) 而不是 DATETIME：保持 datetime.isoformat() 的
#   原样字符串（含微秒），DATETIME 会截断到秒且返回 datetime 对象
_SCHEMA_MYSQL = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id         INT          NOT NULL AUTO_INCREMENT,
        username   VARCHAR(64)  NOT NULL,
        password   VARCHAR(64)  NOT NULL,
        email      VARCHAR(255) NOT NULL DEFAULT '',
        phone      VARCHAR(32)  NOT NULL DEFAULT '',
        created_at VARCHAR(32)  NULL,
        PRIMARY KEY (id),
        UNIQUE KEY uk_users_username (username)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS products (
        id          INT           NOT NULL AUTO_INCREMENT,
        name        VARCHAR(255)  NOT NULL,
        price       DOUBLE        NOT NULL,
        stock       INT           NOT NULL DEFAULT 0,
        description VARCHAR(500)  NOT NULL DEFAULT '',
        created_at  VARCHAR(32)   NULL,
        PRIMARY KEY (id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS orders (
        id          INT          NOT NULL AUTO_INCREMENT,
        user_id     INT          NOT NULL,
        items       TEXT         NOT NULL,
        total_price DOUBLE       NOT NULL,
        status      VARCHAR(16)  NOT NULL DEFAULT 'pending',
        created_at  VARCHAR(32)  NULL,
        PRIMARY KEY (id),
        KEY idx_orders_user_id (user_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
]


# ================================================================
# 3. 连接管理
# ================================================================

# 建库/建表每个进程只需做一次，用模块级标记避免每次请求都执行 DDL
_database_ready = False
_schema_ready = False
_logged_backend = False


def _pymysql():
    """延迟导入 PyMySQL：只用 SQLite 的环境不必安装它"""
    try:
        import pymysql
        import pymysql.cursors  # noqa: F401  （DictCursor 在这个子模块里）
    except ImportError as exc:  # pragma: no cover - 环境问题
        raise RuntimeError(
            "driver=mysql 需要 PyMySQL，请先执行：pip install pymysql"
        ) from exc
    return pymysql


def _adapt(sql: str) -> str:
    """占位符适配：本层统一写 ?，MySQL 驱动只认 %s

    注意：本项目 Mock 的 SQL 里没有字符串字面量含 ?，也没有 LIKE，
    直接替换是安全的。若以后新增含 ? 的字面量，需要改成按参数个数替换。
    """
    return sql.replace("?", "%s") if DRIVER == "mysql" else sql


def _ensure_mysql_database() -> None:
    """库不存在时自动创建（连接时不指定 database，建完再切）"""
    global _database_ready
    if _database_ready:
        return
    pymysql = _pymysql()
    conn = pymysql.connect(
        host=MYSQL_CONF["host"],
        port=MYSQL_CONF["port"],
        user=MYSQL_CONF["user"],
        password=MYSQL_CONF["password"],
        charset=MYSQL_CONF["charset"],
        autocommit=True,
        connect_timeout=5,
    )
    try:
        with conn.cursor() as cur:
            # 库名来自配置文件，用反引号包住防止特殊字符；utf8mb4 保证中文/emoji 正常
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{MYSQL_CONF['database']}` "
                f"DEFAULT CHARACTER SET {MYSQL_CONF['charset']}"
            )
    finally:
        conn.close()
    _database_ready = True


def _ensure_schema(conn) -> None:
    """幂等建表：每个进程执行一次"""
    global _schema_ready
    if _schema_ready:
        return
    if DRIVER == "mysql":
        with conn.cursor() as cur:
            for ddl in _SCHEMA_MYSQL:
                cur.execute(ddl)          # pymysql 没有 executescript，逐条执行
        conn.commit()
    else:
        # executescript 可以一次执行多条 DDL（内部会先提交当前事务）
        conn.executescript(";\n".join(_SCHEMA_SQLITE))
        conn.commit()
    _schema_ready = True


def _connect():
    """新建一条数据库连接（短连接，调用方负责 close）"""
    global _logged_backend
    if DRIVER == "mysql":
        _ensure_mysql_database()
        pymysql = _pymysql()
        conn = pymysql.connect(
            host=MYSQL_CONF["host"],
            port=MYSQL_CONF["port"],
            user=MYSQL_CONF["user"],
            password=MYSQL_CONF["password"],
            database=MYSQL_CONF["database"],
            charset=MYSQL_CONF["charset"],
            # DictCursor：fetchall 直接返回 [{"列名": 值}, ...]，
            # 与 SQLite 分支统一成 list[dict]，models 层无需区分驱动
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,   # 关闭自动提交，由本模块显式 commit/rollback
        )
        backend = f"mysql {MYSQL_CONF['host']}:{MYSQL_CONF['port']}/{MYSQL_CONF['database']}"
    else:
        conn = sqlite3.connect(str(SQLITE_FILE), timeout=30)
        # 让每行支持 r["列名"]，查询层据此转成纯 dict
        conn.row_factory = sqlite3.Row
        backend = f"sqlite {SQLITE_FILE}"

    _ensure_schema(conn)

    if not _logged_backend:
        # 启动时打一行，方便确认 Mock 到底连的是哪个库
        print(f"[Mock DB] 已连接 {backend}")
        _logged_backend = True
    return conn


# ================================================================
# 4. 对外查询 / 写入接口（models.py 使用）
# ================================================================

def query_all(sql: str, params: tuple = ()) -> list:
    """执行 SELECT，返回 list[dict]；无结果返回 []"""
    conn = _connect()
    try:
        if DRIVER == "mysql":
            with closing(conn.cursor()) as cur:
                cur.execute(_adapt(sql), params)
                return [dict(row) for row in cur.fetchall()]
        rows = conn.execute(_adapt(sql), params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def query_one(sql: str, params: tuple = ()) -> dict:
    """执行 SELECT 并返回首行；无结果返回 None"""
    rows = query_all(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: tuple = ()) -> int:
    """执行 INSERT/UPDATE/DELETE，提交事务并返回自增主键 lastrowid

    MySQL 分支必须显式 commit，否则数据只存在于未提交事务里，
    测试框架用另一条连接查不到（db_consistency 会误判"没落库"）。
    """
    conn = _connect()
    try:
        if DRIVER == "mysql":
            with closing(conn.cursor()) as cur:
                cur.execute(_adapt(sql), params)
                new_id = cur.lastrowid
            conn.commit()
            return new_id
        with conn:   # sqlite3 的事务上下文：成功自动 commit，异常自动 rollback
            return conn.execute(_adapt(sql), params).lastrowid
    except Exception:
        if DRIVER == "mysql":
            conn.rollback()
        raise
    finally:
        conn.close()


def reset_tables() -> None:
    """清空全部业务数据并把自增主键归零

    - SQLite：DELETE 三表 + 清 sqlite_sequence 里的自增计数器；
    - MySQL：TRUNCATE TABLE（同时清数据并重置 AUTO_INCREMENT）。
    """
    conn = _connect()
    try:
        if DRIVER == "mysql":
            with closing(conn.cursor()) as cur:
                for table in TABLES:
                    cur.execute(f"TRUNCATE TABLE `{table}`")
            conn.commit()
        else:
            with conn:
                for table in TABLES:
                    conn.execute(f"DELETE FROM `{table}`")
                conn.execute(
                    "DELETE FROM sqlite_sequence "
                    "WHERE name IN ('users','products','orders')"
                )
    finally:
        conn.close()


def backend_name() -> str:
    """当前后端描述，供日志/排查使用"""
    if DRIVER == "mysql":
        return f"mysql://{MYSQL_CONF['host']}:{MYSQL_CONF['port']}/{MYSQL_CONF['database']}"
    return f"sqlite://{SQLITE_FILE}"
