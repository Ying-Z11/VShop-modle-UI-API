"""日志系统：基于 Loguru 的封装

本模块是项目的日志基础设施：
- 导出一个全局 `log` 对象（即 Loguru 的原生 logger），全项目统一用它打日志，
  享有 Loguru 的全部能力：{} 占位符格式化、@log.catch 装饰器、彩色输出等；
- 提供 LoggerManager 单例负责"初始化"——把 Loguru 默认 handler 替换成
  项目需要的控制台 + 文件双输出（带滚动和清理策略）。

依赖关系：
- 刻意不依赖 config/settings.py（见下方注释说明），配置由调用方（conftest.py）
  在 pytest_configure 阶段注入；
- 被几乎所有的 common/*、utils/*、测试用例模块 import，是全项目的日志出口。
"""

import sys
import os
from pathlib import Path
from loguru import logger

# 延迟导入，避免循环依赖（logger.py 是基础设施，settings 在它下层）
# 这里选择不使用 settings，而是由 LoggerManager 初始化时注入配置
# 原因：避免 common/logger.py → config/settings.py 的耦合
#       让日志模块可独立使用（不依赖配置系统）


class LoggerManager:
    """
    日志管理器 —— 单例，全局唯一

    用法:
        from common.logger import log

        log.info("用户登录成功，user_id={}", user_id)
        log.debug("请求参数: {}", params)
        log.error("接口调用失败", exc_info=True)

        # 异常自动捕获
        @log.catch
        def risky_operation():
            1 / 0

    设计要点：Loguru 的全局 logger 是进程级单例，重复 add() 会叠加多个 handler
    导致一条日志输出多遍，所以初始化必须收敛到本管理器内，并用 _initialized
    标志位保证整个进程只配置一次。
    """

    _instance = None      # 单例实例缓存
    _initialized = False  # 是否已配置过 handler；True 后 init_* 方法直接返回

    def __new__(cls, *args, **kwargs):
        # 经典单例写法：首次创建实例并缓存到类属性，之后一律复用
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def init_from_config(self, config: dict) -> "LoggerManager":
        """
        从配置字典初始化日志系统

        Args:
            config: 日志配置字典，包含 level/rotation/retention/format/file

        调用时机：conftest.py 的 pytest_configure 中调用一次
        """
        if self._initialized:  # 幂等保护：已初始化则不再重复 add handler
            return self

        log_config = config.get("log", {})  # 外层取 "log" 节，缺失则整体走默认值
        level = log_config.get("level", "INFO")           # 如 "DEBUG"/"INFO"/"WARNING"
        rotation = log_config.get("rotation", "10 MB")    # 单文件超过该大小滚动切分
        retention = log_config.get("retention", "7 days")  # 超龄的旧日志文件自动删除
        fmt = log_config.get(
            "format",
            # 默认格式：时间 | 左对齐8宽的级别 | 模块:函数:行号 | 消息体
            "{time:YYYY-MM-DD HH:mm:ss} | {level:<8} | {name}:{function}:{line} | {message}",
        )
        log_file = log_config.get("file", "logs/test_run.log")

        # 确保日志目录存在
        # Path("logs/test_run.log").parent → "logs"；目录不存在时 Loguru 写文件会直接报错
        log_dir = Path(log_file).parent
        log_dir.mkdir(parents=True, exist_ok=True)

        # 移除 Loguru 默认 handler
        # Loguru 出厂自带一个 stderr handler；不移除的话默认配置会和下面的
        # 自定义配置叠加，导致同一条日志重复输出、格式混乱
        logger.remove()

        # ---- 控制台输出（带彩色）----
        logger.add(
            sys.stderr,       # 输出到标准错误而非 stdout，避免与打印业务输出混流
            level=level,
            format=fmt,
            colorize=True,    # 按级别着色（INFO 绿 / WARNING 黄 / ERROR 红）
            enqueue=True,     # 多进程安全：写入动作进入内部队列，由独立线程落盘
        )

        # ---- 文件输出（持久化）----
        # log_file 是相对路径（如 logs/test_run.log），Loguru 基于 CWD 写入
        # 上面已确保目录存在，直接传入即可
        logger.add(
            log_file,             # 传路径字符串，Loguru 自动管理文件的打开/关闭
            level=level,
            format=fmt,
            rotation=rotation,    # 到达阈值时自动切出 test_run.2026-11-12_xx.log 之类的新文件
            retention=retention,  # 清理超过保留期的历史日志，防止磁盘被日志撑爆
            encoding="utf-8",     # 显式 UTF-8，避免 Windows 默认 GBK 写中文乱码
            enqueue=True,         # 异步写入同样适用于文件 handler
        )

        self._initialized = True  # 置位标志，后续任何 init_* 调用都变成空操作
        logger.info("日志系统初始化完成 | level={} rotation={}", level, rotation)
        return self  # 返回 self 支持链式调用风格

    def init_default(self) -> "LoggerManager":
        """
        默认初始化（不依赖配置系统时使用）

        使用场景：
        - 单元测试中独立使用 logger
        - 配置系统尚未就绪时的 fallback

        与 init_from_config 的区别：只有 stderr 输出、级别固定 DEBUG、
        不写文件——适合"还不知道配置长什么样"的早期场景。
        """
        if self._initialized:
            return self

        logger.remove()   # 同样先清掉出厂 handler，避免叠加
        logger.add(
            sys.stderr,
            level="DEBUG",  # 默认初始化放开到 DEBUG，方便排查问题
            format="{time:HH:mm:ss} | {level:<8} | {name}:{function}:{line} | {message}",
            colorize=True,
        )
        self._initialized = True
        return self


# ===== 全局日志实例 =====
# 所有模块 from common.logger import log 拿到的是同一个 logger
# 注意：这是 Loguru 的 logger 对象本身，不是自定义类
# 这样可以直接使用 logger.info() / logger.debug() / @logger.catch 等所有 Loguru 特性
log = logger

# LoggerManager 仅用于初始化，日常使用直接用 log
# 模块级就实例化好单例，conftest 里 import 后直接调用 init_from_config 即可
_log_manager = LoggerManager()
