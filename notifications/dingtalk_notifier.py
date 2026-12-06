"""
钉钉机器人通知 — 通过 Webhook 发送测试结果

支持:
    - Markdown 消息格式
    - 签名验证 (加签模式)
    - @指定用户
"""

import time
import hmac
import hashlib
import base64
import urllib.parse
import requests
from typing import Optional, List
from common.logger import log


class DingTalkNotifier:
    """钉钉机器人通知器。"""

    def __init__(self, webhook: str, secret: str = ""):
        self.webhook = webhook
        self.secret = secret

    def _build_signed_url(self) -> str:
        """生成加签后的 Webhook URL。"""
        if not self.secret:
            return self.webhook

        timestamp = str(round(time.time() * 1000))
        string_to_sign = f"{timestamp}\n{self.secret}"
        hmac_code = hmac.new(
            self.secret.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            digestmod=hashlib.sha256,
        ).digest()
        sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
        return f"{self.webhook}&timestamp={timestamp}&sign={sign}"

    def send_markdown(
        self,
        title: str,
        text: str,
        at_mobiles: Optional[List[str]] = None,
    ) -> bool:
        """发送 Markdown 消息。

        Args:
            title: 消息标题
            text: Markdown 正文
            at_mobiles: 被 @ 的手机号列表

        Returns:
            是否发送成功
        """
        url = self._build_signed_url()

        payload = {
            "msgtype": "markdown",
            "markdown": {"title": title, "text": text},
            "at": {
                "atMobiles": at_mobiles or [],
                "isAtAll": False,
            },
        }

        try:
            resp = requests.post(url, json=payload, timeout=10)
            result = resp.json()
            if result.get("errcode") == 0:
                log.info(f"钉钉通知发送成功: {title}")
                return True
            else:
                log.error(f"钉钉通知发送失败: {result}")
                return False
        except Exception as e:
            log.error(f"钉钉通知发送异常: {e}")
            return False

    def send_test_report(self, results: dict) -> bool:
        """发送测试结果报告。

        Args:
            results: 测试结果字典 {total, passed, failed, skipped, errors, duration}
        """
        total = results.get("total", 0)
        passed = results.get("passed", 0)
        failed = results.get("failed", 0)
        skipped = results.get("skipped", 0)
        errors = results.get("errors", 0)
        duration = results.get("duration", 0)

        # 计算通过率
        pass_rate = (passed / total * 100) if total > 0 else 0
        status_emoji = "PASS" if failed == 0 and errors == 0 else "FAIL"

        # 根据结果选择颜色
        color = "green" if failed == 0 and errors == 0 else "red"

        # Allure HTML 地址（CI 的 Pages 地址 / 本地生成的 HTML），没有就不加这一行
        report_url = results.get("report_url")
        report_line = f"**Allure 报告**: [点击查看]({report_url})\n\n" if report_url else ""

        markdown_text = (
            f"### API 自动化测试报告 [{status_emoji}]\n\n"
            f"**环境**: {results.get('env', 'unknown')}\n\n"
            f"**总计**: {total} | "
            f"**通过**: <font color='green'>{passed}</font> | "
            f"**失败**: <font color='red'>{failed}</font> | "
            f"**跳过**: {skipped} | "
            f"**错误**: {errors}\n\n"
            f"**通过率**: {pass_rate:.1f}%\n\n"
            f"**耗时**: {duration:.1f}s\n\n"
            f"**时间**: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n"
            f"{report_line}"
            f"> 由 AutoTest-Framework-Pro 自动发送"
        )

        return self.send_markdown(
            title=f"API测试报告 [{status_emoji}] 通过率 {pass_rate:.0f}%",
            text=markdown_text,
        )
