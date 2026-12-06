' '"""时间工具：格式化、超时计算

本模块提供项目内统一的时间处理函数，职责包括：
- 当前时间的多种表示（ISO 字符串、秒级/毫秒级 Unix 时间戳）；
- ISO 8601 字符串与 datetime 之间的互相解析/转换；
- 时间差计算（用于统计用例耗时、判断 Token 过期时长等）；
- 相对日期（N 天前 / N 天后），常用于测试数据中的日期字段。

在项目中的角色：
- 被核心框架层（如 config 读取、报告生成、Token 有效性判断）广泛引用；
- 所有接口测试中涉及"时间戳入参""日期入参"的测试数据都应通过这里生成，
  避免各处手写 datetime.now() 导致格式不统一。
"""

from datetime import datetime, timedelta, timezone
from typing import Optional
import time as _time  # 起别名 _time，避免与模块内可能出现的同名变量/参数混淆


# 北京时间时区（UTC+8）
# 中国不实行夏令时，固定偏移 +8 小时即可；需要带时区的时间对象时统一用它，
# 例如 datetime.now(CST) 可拿到北京时间（不受运行机器本地时区影响）。
CST = timezone(timedelta(hours=8))


def now_iso() -> str:
    """
    当前时间 ISO 8601 格式

    返回格式为 "T" 分隔、不带时区的 ISO 字符串，可直接传给需要 ISO 时间
    的接口入参，也能被本模块的 parse_iso() 无损还原。

    Example:
        now_iso() → "2024-06-15T14:30:00"
    """
    # %Y-%m-%dT%H:%M:%S 即 ISO 8601 的基本形态；这里刻意不输出微秒，
    # 保证生成的字符串长度固定，便于对比和写入报告。
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def now_timestamp() -> int:
    """
    当前 Unix 时间戳（秒）

    Unix 时间戳 = 从 1970-01-01 00:00:00 UTC 起经过的秒数，与时区无关。

    Example:
        now_timestamp() → 1718438400
    """
    # _time.time() 返回 float（含小数秒），int() 直接截断取整到秒
    return int(_time.time())


def now_timestamp_ms() -> int:
    """
    当前 Unix 时间戳（毫秒）

    Example:
        now_timestamp_ms() → 1718438400123
    """
    # 秒 ×1000 转毫秒后取整，保留毫秒精度；常用于前端/移动端接口的时间字段
    return int(_time.time() * 1000)


def format_datetime(dt: Optional[datetime] = None, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """
    格式化日期时间

    Args:
        dt:  日期时间对象（默认 now）
        fmt: 格式字符串

    Example:
        format_datetime() → "2024-06-15 14:30:00"
        format_datetime(fmt="%Y/%m/%d") → "2024/06/15"
    """
    # dt or datetime.now()：None 时回退到当前时间（注意：datetimes 为假值的情况
    # 极罕见，此处传入 datetime.min 会被误判为 None，但常规使用无影响）
    dt = dt or datetime.now()
    return dt.strftime(fmt)


def parse_iso(iso_str: str) -> datetime:
    """
    解析 ISO 8601 格式字符串

    支持格式：
    - "2024-06-15T14:30:00"
    - "2024-06-15T14:30:00.123456"

    Example:
        parse_iso("2024-06-15T14:30:00") → datetime(2024, 6, 15, 14, 30, 0)
    """
    # 处理带毫秒的情况
    # 末尾的 "Z" 是 UTC 的 ISO 写法；Python 3.10 及以下的 fromisoformat()
    # 不认识 "Z"，必须先替换成 "+00:00" 才能解析
    iso_str = iso_str.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(iso_str)
    except ValueError:
        # 尝试去掉微秒部分
        # 某些服务端返回的微秒位数超过 6 位（如 ".1234567"），fromisoformat()
        # 会报错；截掉 "." 之后的部分只保留到秒，牺牲精度换取解析成功
        if "." in iso_str:
            iso_str = iso_str.split(".")[0]  # "14:30:00.123456" → "14:30:00"
            return datetime.fromisoformat(iso_str)
        raise  # 不是微秒位数问题（格式本来就错），原样抛出让上层感知


def timestamp_to_datetime(ts: int) -> datetime:
    """
    Unix 时间戳转 datetime

    Example:
        timestamp_to_datetime(1718438400) → datetime(2024, 6, 15, 14, 30, 0)
    """
    # fromtimestamp 按运行机器的本地时区换算；同一时间戳在不同时区机器上
    # 得到的小时数不同，但代表的绝对时刻相同
    return datetime.fromtimestamp(ts)


def datetime_to_timestamp(dt: datetime) -> int:
    """datetime 转 Unix 时间戳"""
    # dt.timestamp() 返回 float 秒；int() 截断（等效向下取整，时间戳恒为正）
    return int(dt.timestamp())


def time_since(iso_str: str) -> float:
    """
    计算从某个 ISO 时间到现在的秒数

    Example:
        time_since("2024-06-15T14:00:00") → 1800.5
    """
    then = parse_iso(iso_str)                 # 先把字符串解析成 datetime
    return (datetime.now() - then).total_seconds()
    # total_seconds() 返回 float（含小数秒）；相减的两个时间都不带时区，
    # 默认按本地时间语义计算


def time_diff_seconds(start: str, end: str) -> float:
    """
    计算两个 ISO 时间之间的差值（秒）

    Example:
        time_diff_seconds("2024-06-15T14:00:00", "2024-06-15T14:30:00") → 1800.0
    """
    t1 = parse_iso(start)                     # 起始时间 → datetime
    t2 = parse_iso(end)                       # 结束时间 → datetime
    return (t2 - t1).total_seconds()
    # end - start：结果可能为负（end 早于 start），调用方可据此判断时间倒流


def today_str(fmt: str = "%Y-%m-%d") -> str:
    """
    今天的日期字符串

    Example:
        today_str() → "2024-06-15"
    """
    return datetime.now().strftime(fmt)


def days_ago(n: int, fmt: str = "%Y-%m-%d") -> str:
    """
    N 天前的日期字符串

    Example:
        days_ago(7) → "2024-06-08"
    """
    # timedelta(days=n) 与 now 相减，自动处理跨月/跨年（如 6 月 3 日的 7 天前是 5 月 27 日）
    dt = datetime.now() - timedelta(days=n)
    return dt.strftime(fmt)


def days_later(n: int, fmt: str = "%Y-%m-%d") -> str:
    """
    N 天后的日期字符串

    Example:
        days_later(7) → "2024-06-22"
    """
    # 与 days_ago 相反方向：加 n 天；常用于构造"有效期"类的未来日期入参
    dt = datetime.now() + timedelta(days=n)
    return dt.strftime(fmt)
