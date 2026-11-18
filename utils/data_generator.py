"""测试数据生成器：随机用户名、邮箱、手机号等

本模块为接口测试提供各类随机测试数据的生成函数：
- 手机号 / 邮箱 / 用户名 / 中文姓名 / 密码；
- 随机整数、浮点数（金额）、布尔值，以及从给定列表随机取值。

在项目中的角色：
- 被测试用例和数据工厂（data factory）引用，用于"每次运行生成不同数据"，
  避免用例因复用固定账号而相互污染（如重复注册报"手机号已存在"）；
- 生成的数据贴近真实形态（合法手机号段、常见邮箱后缀、真实常见姓名），
  能顺带覆盖服务端的数据格式校验逻辑。

设计约定：所有生成函数都是"无副作用的纯函数"，只依赖 random 模块，
不访问数据库；唯一性通过附加随机串保证（如邮箱的 4 位随机后缀），
不做全局查重——测试环境通常允许小概率碰撞后重试。
"""

import random
import string
import time
from datetime import datetime, timedelta


# 常见邮箱后缀
# 只放主流服务商的域名，生成的邮箱更"像真的"；不含假域名，避免被服务端
# 邮箱后缀黑名单拦截
EMAIL_DOMAINS = [
    "gmail.com", "163.com", "qq.com", "126.com",
    "outlook.com", "hotmail.com", "foxmail.com",
]

# 常见姓氏
# 取自真实人口分布中的高频姓氏，生成的姓名通过服务端"中文姓名"校验的概率更高
SURNAMES = [
    "张", "李", "王", "刘", "陈", "杨", "黄", "赵", "周", "吴",
    "徐", "孙", "马", "朱", "胡", "郭", "林", "何", "高", "罗",
]


def random_mobile() -> str:
    """
    生成随机中国大陆手机号

    规则：1 + [3-9] + 9 位随机数字

    Example:
        random_mobile() → "13812345678"
    """
    # 现网手机号第二位取值 3-9，对应号段 13x/14x/.../19x；
    # prefix 是两位字符串，prefix[1] 取出第二位拼到 "1" 后面
    prefix = random.choice(["13", "14", "15", "16", "17", "18", "19"])
    # 再补 9 位随机数字，凑满 1 + 1 + 9 = 11 位的标准手机号长度
    suffix = "".join(random.choices(string.digits, k=9))
    return f"1{prefix[1]}{suffix}"   # "13" → "13" 的第二位 "3" → "13812345678"


def random_email(prefix: str = "test") -> str:
    """
    生成随机邮箱地址

    Args:
        prefix: 前缀（默认 "test"），会添加时间戳保证唯一

    Example:
        random_email() → "test_a1b2@qq.com"
    """
    # 4 位 [a-z0-9] 随机串做后缀，降低与历史测试数据碰撞的概率
    # （62^4 ≈ 1485 万种组合，对测试场景足够）
    rand_str = "".join(random.choices(string.ascii_lowercase + string.digits, k=4))
    domain = random.choice(EMAIL_DOMAINS)   # 随机挑一个常见邮箱后缀
    return f"{prefix}_{rand_str}@{domain}"  # → "test_a1b2@qq.com"


def random_username(prefix: str = "") -> str:
    """
    生成随机用户名（总长度 ≤ 20，满足大多数系统的限制）

    Args:
        prefix: 前缀（默认 "user"），会添加随机串保证唯一

    Example:
        random_username() → "user_a1b2c3"
    """
    # 6 位 [A-Za-z0-9] 随机组合；前缀 "user_" 占 5 位，
    # 加 6 位随机串共 11 位，即使调用方传入较长前缀也易控制在 20 字符内
    ex_l=20-len(prefix)-1
    #最小长度为6(不传时），最大生成ex_l，range取不到ex_l，最大ex_l-1

    l=random.choice(range(6,ex_l-1))
    rand_str = "".join(random.choices(string.ascii_uppercase+string.ascii_lowercase + string.digits, k=l))
    return f"{prefix}_{rand_str}"

def radom_username_len(len:int ) -> str:
    """生成指定长度用户名"""
    rand_str = "".join(random.choices(string.ascii_uppercase+string.ascii_lowercase + string.digits, k=len))
    return f"{rand_str}"

def random_chinese_name() -> str:
    """
    生成随机中文姓名

    Example:
        random_chinese_name() → "张伟"
        random_chinese_name() → "李娜"
    """
    surname = random.choice(SURNAMES)   # 从高频姓氏中随机选一个
    # 名字 1-2 个常用字
    given_chars = [
        "伟", "芳", "娜", "敏", "静", "丽", "强", "磊", "洋", "勇",
        "军", "杰", "涛", "明", "超", "秀", "霞", "平", "刚", "华",
        "文", "辉", "玲", "桂", "春", "建", "飞", "斌", "宇", "浩",
    ]
    # 名字长度随机为 1 或 2 个字（k=random.choice([1, 2])），
    # 覆盖"单名"和"双名"两种真实姓名形态
    given = "".join(random.choices(given_chars, k=random.choice([1, 2])))
    return surname + given   # "张" + "伟" → "张伟"（2-3 个字，符合中文姓名规则）


def random_password(min_len: int = 8, max_len: int = 16) -> str:
    """
    生成随机密码（含大小写字母 + 数字）

    Example:
        random_password() → "aB3xK9mQ"
    """
    # 先在 [min_len, max_len] 区间内随机定一个长度，再逐位随机取字符
    length = random.randint(min_len, max_len)
    # ascii_letters = "abc...xyzABC...XYZ"，digits = "0123456789"；
    # 不含特殊字符，可安全用于 URL/JSON 而无需转义
    chars = string.ascii_letters + string.digits
    return "".join(random.choices(chars, k=length))
    # 注意：不含特殊字符，所以能通过"至少含字母+数字"的强度校验，
    # 但不能通过"必须含符号"的校验，此类用例需另行处理

def random_password_len(len:int) -> str:
    chars = string.ascii_letters + string.digits
    return "".join(random.choices(chars, k=len))

def random_int(min_val: int = 0, max_val: int = 10000) -> int:
    """生成随机整数"""
    # randint 是闭区间随机：两端点 min_val/max_val 都可能被取到
    return random.randint(min_val, max_val)


def random_float(min_val: float = 0.01, max_val: float = 9999.99) -> float:
    """生成随机浮点数（保留 2 位小数）"""
    # uniform 生成闭区间内均匀分布的小数；round 到 2 位模拟"金额"格式，
    # 避免出现 12.3456789 这类服务端会拒绝的多位小数
    return round(random.uniform(min_val, max_val), 2)


def random_bool() -> bool:
    """生成随机布尔值"""
    # 从 [True, False] 中等概率二选一；比 random.random() < 0.5 的写法更直白
    return random.choice([True, False])


def random_from_list(items: list):
    """
    从列表中随机选取一个元素

    Example:
        random_from_list(["GET", "POST", "PUT"]) → "POST"
    """
    # 空列表时返回 None 而不是抛 IndexError，调用方可据此走默认值逻辑
    return random.choice(items) if items else None
