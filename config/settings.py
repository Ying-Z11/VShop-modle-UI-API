"""配置加载器：读取 YAML 配置，支持多环境切换

本模块是整个项目的配置中枢：
- 根据 TEST_ENV 环境变量加载 config/ 目录下对应的 YAML 文件（dev.yaml / test.yaml / prod.yaml）；
- 以"单例 + 懒加载"方式暴露全局 settings 对象，任何模块按需 import 即可读到同一份配置；
- 提供 get(path) 点号路径访问，调用方无需关心 YAML 的嵌套结构。

依赖关系：
- 不依赖项目内其他模块（纯基础设施），只依赖 os/yaml；
- 被 common/logger.py（间接，通过 conftest 注入）、common/http_client.py、
  common/db_utils.py、conftest.py 等几乎所有模块引用。
"""

import os
import yaml
from pathlib import Path
from typing import Any

from common.logger import log

class Config:
    """
    全局配置单例

    用法:
        from config.settings import settings
        base_url = settings.get("api.base_url")
        timeout = settings.get("api.timeout", default=30)
    """

    _instance = None   # 类属性：持有唯一实例；None 表示尚未创建
    _data: dict = {}   # 类属性：缓存的 YAML 配置字典；空 dict 表示尚未加载

    def __new__(cls, *args, **kwargs):  #cls 表示类
        """单例模式：整个进程只有一个 Config 实例

        覆写 __new__（实例创建的第一步）而非 __init__，保证即使多次调用
        Config() 也只会真正 new 出一个对象，所有引用共享同一份 _data。
        """
        if cls._instance is None:          # 第一次调用 → 还没有实例  cls._instance类本身的属性
            cls._instance = super().__new__(cls)  # 走 object 的标准创建流程
        return cls._instance               # 之后每次都返回同一个实例

    def __init__(self):
        """初始化时自动加载对应环境的 YAML 配置

        Python 实例化时会同时调用 __new__ 和 __init__，因此单例对象每次被
        Config() 触碰都会重跑 __init__；这里用 `if self._data` 做懒加载守卫，
        保证配置只从磁盘读一次。
        """
        if self._data:
            return  # 已经加载过，跳过（单例 + 懒加载）

        env = os.getenv("TEST_ENV", "dev").lower()       # 没设环境变量 → 默认 "dev"
        config_dir = Path(__file__).resolve().parent     # 本文件所在目录 → config/
        config_file = config_dir / f"{env}.yaml"        # → config\dev.yaml

        # 环境对应的 YAML 不存在时立刻报错并给出修复提示，
        # 避免"配置静默为空、用例跑到一半才发现全是 None"的隐蔽问题
        if not config_file.exists():
            raise FileNotFoundError(
                f"配置文件不存在: {config_file}\n"
                f"请确认环境变量 TEST_ENV 的值 ({env}) 对应的 YAML 文件存在。\n"
                f"可用环境: dev / test / prod"
            )

        with open(config_file, "r", encoding="utf-8") as f:
            # safe_load 只解析基础类型（dict/list/str/num/bool），防止 YAML 中
            # 埋入任意对象执行；文件为空时 safe_load 返回 None，用 or {} 兜底成空字典
            self._data = yaml.safe_load(f) or {}

        # 用 print 而非 log：本模块可能先于日志系统初始化，print 保证总能看到加载结果
        print(f"[Config] 已加载环境: {env} ← {config_file}")

        # log.info(f"[Config] 已加载环境: {env} ← {config_file}")

    # ---- 公共 API ----
    #读取yaml文件键值
    def get(self, path: str, default: Any = None) -> Any:
        """
        通过点号路径获取配置值

        Args:
            path:  点号分隔的路径，如 "api.timeout"
            default: 路径不存在时的默认值

        Returns:
            配置值或默认值

        Example:
            settings.get("api.base_url")          → "http://127.0.0.1:8000"
            settings.get("api.timeout", 30)       → 30
            settings.get("nonexistent.key", "N/A") → "N/A"
        """
        keys = path.split(".")  # "web.headless" → ["web", "headless"]
        node = self._data       # _data 就是从 YAML 读进来的字典
        for key in keys:
            if isinstance(node, dict):
                node = node.get(key)   # 逐层下钻；键不存在时 .get 返回 None
                if node is None:
                    return default     # ← 键不存在，才返回 False
            else:
                return default         # 中途节点不是字典（比如撞上了字符串/数值）→ 路径非法
        return node                    # ← 键存在，返回 YAML 里的真实值

    def get_all(self) -> dict:
        """返回全部配置的浅拷贝（慎用，仅在需要完整导出时调用）

        浅拷贝意味着嵌套的内层字典仍与原配置共享引用——修改拷贝的内层
        会污染全局配置，因此调用方只应读、不应写。
        """
        return self._data.copy()

    def reload(self):
        """强制重新加载配置（切换环境后调用）

        实现方式：清空 _data 让懒加载守卫失效，再手动触发一次 __init__
        重新读盘。注意 env 取的是当时的 TEST_ENV，因此"切换环境"需先
        改环境变量再调用本方法。
        """
        self._data = {}
        self.__init__()  # _data 已空，__init__ 会真正重新加载


# ===== 全局单例实例 =====
# 所有模块 from config.settings import settings 拿到的是同一个对象
#无法使用settings["env"],因为settings是个实例化的类！get()是类内置的方法
settings = Config()

admin_user = settings.get("admin.username", "Test")
