"""通用重试装饰器

本模块提供函数级的失败重试能力，与 HTTP 客户端里的 urllib3 传输层重试互补：
- 传输层重试（http_client.py）：只管单次 HTTP 请求的网络瞬态故障；
- 本模块重试：包装任意 Python 函数（网络调用、文件读取、外部命令等），
  按"指数退避"策略多次执行，用于对抗不稳定的外部依赖。

依赖关系：纯标准库实现（time/functools/typing），不依赖项目内其他模块，
可被任何模块安全导入（包括 http_client.py 自身）。
"""

import time
import functools
from typing import Type, Tuple, Callable


def retry_on_failure(
    max_attempts: int = 3,
    backoff_factor: float = 0.5,
    exceptions: Tuple[Type[Exception], ...] = (ConnectionError, TimeoutError, OSError),
    on_retry: Callable = None,
):
    """
    重试装饰器

    Args:
        max_attempts:   最大尝试次数（含首次），默认 3
        backoff_factor: 退避因子，等待时间 = factor * (2 ** (attempt-1))
        exceptions:     需要重试的异常类型元组
        on_retry:       每次重试时的回调函数，签名为 on_retry(exception, attempt)

    Example:
        @retry_on_failure(max_attempts=3, backoff_factor=1.0)
        def unstable_network_call():
            return requests.get("http://api.example.com")

        # 执行流程：
        # 第 1 次 → 失败 → 等待 1s
        # 第 2 次 → 失败 → 等待 2s
        # 第 3 次 → 成功/失败（不再重试）

    实现结构是三层嵌套：retry_on_failure(...) 收参数 → decorator 接收被装饰
    函数 → wrapper 真正干重试的活。参数写在最外层，所以支持
    @retry_on_failure(max_attempts=3) 这样带参调用。
    """

    def decorator(func: Callable) -> Callable:
        # functools.wraps 把原函数的 __name__/__doc__ 复制到 wrapper 上，
        # 否则 pytest/日志里看到的函数名全变成 "wrapper"，排查问题困难
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None  # 记录最后一次的异常，全部失败后原样抛出

            # attempt 从 1 起计；range(1, max_attempts+1) 恰好执行 max_attempts 次
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)  # 成功 → 立即返回，不再重试
                except exceptions as e:
                    # 只捕获 exceptions 列表内的异常；其他异常（如断言失败）直接冒泡
                    last_exception = e
                    if attempt == max_attempts:
                        break  # 最后一次也失败了，退出循环

                    # 指数退避：factor=0.5 时等待 0.5s → 1s → 2s ...，
                    # 逐次拉长间隔，给不稳定的依赖喘息恢复的时间
                    wait = backoff_factor * (2 ** (attempt - 1))  # attempt=1 → 0.5*1；attempt=2 → 0.5*2
                    if on_retry:
                        on_retry(e, attempt)  # 重试回调：可用于打日志、计数、告警等
                    time.sleep(wait)  # 阻塞等待后再进入下一轮尝试

            # 所有重试都失败
            raise last_exception  # 抛最后一次的真实异常，保留完整 traceback 供排查

        return wrapper

    return decorator
