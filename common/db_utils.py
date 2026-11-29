"""数据库工具：MySQL / SQLite 连接与查询封装

本模块提供统一的数据层访问，主要用于：
- 测试后做数据校验（接口返回 vs 数据库记录一致性比对）；
- 测试前/后准备和清理数据（INSERT/UPDATE/DELETE）。

支持两种驱动，由 config 的 database.driver 切换：
- sqlite（默认）：Python 内置，零安装，配合 Mock 服务开箱即用；
- mysql（PyMySQL）：面向企业测试/生产环境。

依赖关系：
- 依赖 config/settings.py 读取 database.* 配置节；
- 依赖 common/logger.py 的 log 记录 SQL 与结果；
- 被 common/assertion.py 的 db_consistency 间接消费其查询结果，
  也被测试用例/fixture 直接 import 使用。
"""

import pymysql
import pymysql.cursors
import os
import sqlite3
from typing import Optional, Any
from contextlib import contextmanager, closing
from pathlib import Path

from config.settings import settings
from common.logger import log


# 项目根目录（用于解析相对路径的 SQLite 文件）
# __file__ 是 common/db_utils.py，parent.parent → 项目根；
# SQLite 连接不接受相对路径的模糊语义（取决于 CWD），统一转为绝对路径更稳
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class DatabasePool:
    """
    数据库连接管理器 —— 单例

    Usage:
        db = DatabasePool()

        # 查询
        users = db.execute_query("SELECT * FROM users WHERE id = %s", (1,))
        # → [{"id": 1, "username": "test", ...}]

        # 增删改
        rows = db.execute_update("UPDATE users SET email = %s WHERE id = %s", ("a@b.com", 1))
        # → 1 (影响行数)

        # 事务
        with db.cursor() as cursor:
            cursor.execute("INSERT INTO ...")
            cursor.execute("UPDATE ...")
            # 自动 commit（成功）或 rollback（异常）

    名为 "Pool" 但实际只维护一条长连接（测试场景并发低，够用且省资源），
    单例保证所有用例共享同一个连接配置和连接对象。
    """

    _instance = None  # 单例实例缓存

    def __new__(cls, *args, **kwargs):
        # 单例：多次 DatabasePool() 只创建一个对象
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        # 用实例属性 _initialized 防止单例的 __init__ 被重复执行
        # （不同于 settings.py 用 _data 判空，这里没有天然的"已加载"标志，需显式打标）
        if hasattr(self, "_initialized"):
            return
        self._initialized = True

        # 从配置读取数据库参数（缺失时给各驱动的合理默认值）
        self._config = {
            "driver": settings.get("database.driver", "mysql"),
            "file": settings.get("database.file", "mock_server/vshop_mock.db"),   # 仅 sqlite 用
            "host": settings.get("database.host", "127.0.0.1"),
            "port": settings.get("database.port", 3306),                          # 如 3306
            "user": settings.get("database.user", "root"),
            "password": settings.get("database.password", "root"),
            "database": settings.get("database.database", "vshop_dev"),
            "charset": settings.get("database.charset", "utf8mb4"),               # 支持表情符号等 4 字节字符
        }
        self._connection = None  # 懒连接：此刻不连接，首次真正用到时才建立

    # ---- 连接管理 ----

    def _get_connection(self):
        """
        获取数据库连接（懒初始化 + 自动重连）

        支持两种驱动（config 的 database.driver 切换）：
        - sqlite：Python 内置，Mock 服务开箱即用（默认）
        - mysql：PyMySQL，企业测试/生产环境
        """
        # 已有连接时先做健康检查
        if self._connection is not None:
            if self._config["driver"] == "mysql" and not self._connection.open:
                # MySQL 连接对象有 open 属性；已断开（超时/服务重启）→ 置空走重建逻辑
                self._connection = None
            else:
                return self._connection  # 连接可用，直接复用长连接

        # ---- SQLite（默认）----
        if self._config["driver"] == "sqlite":
            db_file = self._config["file"]
            if not os.path.isabs(db_file):
                db_file = str(PROJECT_ROOT / db_file)  # 相对路径 → 相对项目根的绝对路径
            self._connection = sqlite3.connect(db_file, timeout=30)
            # ↑ timeout=30：写锁冲突时最多等 30 秒再抛 "database is locked"
            self._connection.row_factory = sqlite3.Row
            # ↑ 让每行变成类似 dict 的 Row 对象（可 r["列名"] 访问），查询层据此转纯 dict

            # 建表由 Mock 服务负责（mock_server/db.py 首次连接时执行 DDL），测试侧只读。
            # 文件是空的（0 字节）或没有 users 表时，用例会报 "no such table: users"，
            # 根因通常是 Mock 仍连着切换前的库（改完 database.driver 没重启 Mock），
            # 这里提前打一条可操作的告警，省去翻代码猜。
            has_users = self._connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'users'"
            ).fetchone()
            if not has_users:
                log.warning(
                    "SQLite 库 {} 中暂无 users 表：Mock 服务首次连接该文件时会自动建表。"
                    "若 Mock 已在运行仍报 no such table，说明它仍连着切换前的库"
                    "（改完 database.driver 必须重启 Mock 服务，且两边 TEST_ENV 一致）",
                    db_file,
                )

            log.info("数据库连接成功 | sqlite: {}", db_file)
            return self._connection

        # ---- MySQL（PyMySQL）----
        try:
            self._connection = pymysql.connect(
                host=self._config["host"],
                port=self._config["port"],
                user=self._config["user"],
                password=self._config["password"],
                database=self._config["database"],
                charset=self._config["charset"],
                cursorclass=pymysql.cursors.DictCursor,  # 返回 dict 而非 tuple
                # ↑ DictCursor 让 fetchall 直接得到 [{"列名": 值}, ...]，
                #   与 SQLite 分支统一成 list[dict] 的返回形态
                autocommit=False,  # 关闭自动提交，由 cursor() 上下文/execute_update 显式 commit
            )
            log.info("数据库连接成功 | {}:{} / {}",
                     self._config["host"], self._config["port"], self._config["database"])
            return self._connection
        except pymysql.err.OperationalError as e:
            # 连接失败是环境问题（服务没起/库没建/权限不足），把排查步骤写进异常信息，
            # 让用例失败原因一目了然，而不用翻原始 pymysql 报错猜
            log.error("数据库连接失败 | {}:{} | {}",
                      self._config["host"], self._config["port"], e)
            raise ConnectionError(
                f"无法连接到 MySQL ({self._config['host']}:{self._config['port']}/{self._config['database']})。\n"
                f"请确认：\n"
                f"  1. MySQL 服务已启动\n"
                f"  2. 数据库 '{self._config['database']}' 已创建\n"
                f"  3. 用户 '{self._config['user']}' 有访问权限\n"
                f"  4. config/dev.yaml（或当前环境）中数据库配置正确\n"
                f"原始错误: {e}"
            ) from e  # from e 保留异常链，traceback 中能看到底层原因

    @staticmethod
    def _adapt_sql(sql: str) -> str:
        """统一占位符：MySQL 用 %s，SQLite 用 ?，自动转换"""
        # 用例统一按 MySQL 风格写 %s 占位符，sqlite3 驱动只认 ?，
        # 这里做透明转换，调用方无需关心底层是哪种数据库
        if DatabasePool._instance._config["driver"] == "sqlite":
            return sql.replace("%s", "?")  # "WHERE id = %s" → "WHERE id = ?"
        return sql  # MySQL 驱动原样返回

    @contextmanager
    def cursor(self):
        """
        获取游标的上下文管理器（自动 commit/rollback）

        注意：SQLite 驱动下 SQL 占位符使用 ?（MySQL 为 %s）

        Usage:
            with db.cursor() as cursor:
                cursor.execute("INSERT INTO users VALUES (%s, %s)", (1, "test"))
                # 成功 → 自动 commit
                # 异常 → 自动 rollback

        @contextmanager 把一个生成器函数变成 with 语句可用的上下文管理器：
        yield 之前是"进入时"逻辑，之后是"退出时"逻辑——这正是把
        commit/rollback/close 的模板代码收敛在一处的关键机制。
        """
        conn = self._get_connection()
        cursor = conn.cursor()
        try:
            yield cursor          # 把游标交给 with 块里的代码使用
            conn.commit()         # with 块正常结束 → 提交事务
        except Exception:
            conn.rollback()       # with 块内抛异常 → 回滚，保证不留半截数据
            raise                 # 回滚后继续抛出，让上层感知失败
        finally:
            cursor.close()        # 无论成败都关闭游标，释放语句句柄

    # ---- 查询方法 ----

    def execute_query(self, sql: str, params: tuple = None) -> list[dict]:
        """
        执行 SELECT 查询

        Args:
            sql:    SQL 语句（使用 %s 占位符）
            params: 参数元组

        Returns:
            查询结果列表，每行为 dict

        Example:
            db.execute_query(
                "SELECT id, username FROM users WHERE id = %s",
                (1,)
            )
            → [{"id": 1, "username": "test"}]

        只读查询不 commit，用 closing() 保证游标用完即关。
        """
        conn = self._get_connection()
        with closing(conn.cursor()) as cursor:  # closing 确保退出时 cursor.close() 被调用
            sql = self._adapt_sql(sql)          # 两种驱动占位符自动转换
            log.debug("SQL QUERY | {} | params={}", sql.strip()[:120], params)
            # ↑ SQL 截断到 120 字符，防止超长语句刷屏日志
            cursor.execute(sql, params or ())   # 参数化执行；params=None 时传空元组防 TypeError
            rows = cursor.fetchall()            # 一次性取回全部行
            if self._config["driver"] == "mysql":
                # 结束只读事务，释放 MVCC 快照。
                # MySQL 默认隔离级别是 REPEATABLE READ：本类是长连接单例，
                # 若查询后不提交/回滚，这条连接会一直停留在第一次 SELECT 时的
                # 快照上，看不到 Mock 服务（另一个连接）之后新插入的行，
                # 表现为 db_consistency 查不到刚创建的商品/订单。
                # 只读查询 commit 不改变数据，仅释放快照，代价可忽略。
                conn.commit()
            log.debug("SQL RESULT | {} rows", len(rows))
            # sqlite3.Row 统一转 dict，保证返回 list[dict]
            # （MySQL 的 DictCursor 已是 dict，无需转换）
            return [dict(r) for r in rows] if self._config["driver"] == "sqlite" else rows

    def execute_query_one(self, sql: str, params: tuple = None) -> Optional[dict]:
        """
        执行 SELECT 查询，返回单行

        Returns:
            单行 dict，无结果返回 None

        Example:
            user = db.execute_query_one(
                "SELECT * FROM users WHERE id = %s", (1,)
            )
            → {"id": 1, "username": "test", ...} 或 None

        复用 execute_query 后取首行，避免重复实现占位符转换和日志。
        """
        rows = self.execute_query(sql, params)
        return rows[0] if rows else None  # 空结果 → None，调用方可用 if user is not None 判定

    # ---- 增删改方法 ----

    def execute_update(self, sql: str, params: tuple = None) -> int:
        """
        执行 INSERT / UPDATE / DELETE

        Args:
            sql:    SQL 语句
            params: 参数元组

        Returns:
            影响的行数

        Example:
            affected = db.execute_update(
                "UPDATE users SET email = %s WHERE id = %s",
                ("new@example.com", 1)
            )
            → 1

        与 execute_query 的区别：写操作必须显式 commit 才会持久化。
        """
        conn = self._get_connection()
        with closing(conn.cursor()) as cursor:
            sql = self._adapt_sql(sql)
            log.debug("SQL UPDATE | {} | params={}", sql.strip()[:120], params)
            affected = cursor.execute(sql, params or ())  # 返回值即影响行数
            conn.commit()  # 写操作立即提交，避免测试数据"看不到自己刚写的东西"
            log.debug("SQL UPDATE | {} rows affected", affected)
            return affected

    # ---- 便捷方法 ----

    def table_exists(self, table_name: str) -> bool:
        """
        检查表是否存在

        Example:
            db.table_exists("users") → True

        实现思路：不查询元数据表（各驱动语法不同），而是试查一行，
        靠捕获"表不存在"的驱动异常来判定——一行 SQL 通吃两种数据库。
        """
        try:
            self.execute_query(f"SELECT 1 FROM {table_name} LIMIT 1")  # LIMIT 1 最小代价探活
            return True
        except (pymysql.err.ProgrammingError, sqlite3.OperationalError):
            # MySQL 表不存在 → ProgrammingError(1146)；SQLite → OperationalError("no such table")
            return False

    def count(self, table_name: str, where: str = "1=1", params: tuple = None) -> int:
        """
        统计表行数

        Example:
            db.count("users") → 42
            db.count("orders", "status = %s", ("pending",)) → 5

        where 默认 "1=1"（恒真条件）实现"可选过滤"：不传 where 就是全表 COUNT。
        注意 where 是直接拼进 SQL 的，仅限测试代码内部使用，不要透传外部输入。
        """
        row = self.execute_query_one(
            f"SELECT COUNT(*) AS cnt FROM {table_name} WHERE {where}",
            params,
        )
        # 用 AS cnt 起别名后按名取值，避免不同驱动对 COUNT(*) 列名不一致的问题
        return row["cnt"] if row else 0

    def close(self):
        """关闭数据库连接"""
        if self._connection is not None:
            try:
                self._connection.close()
            except Exception:
                pass  # 关闭失败的异常（连接已死等）不影响收尾流程
            self._connection = None  # 置空后下次 _get_connection 会自动重建
            log.info("数据库连接已关闭")


# ===== 全局单例实例 =====
# 所有模块 from common.db_utils import db 拿到的是同一个连接管理器
db = DatabasePool()
