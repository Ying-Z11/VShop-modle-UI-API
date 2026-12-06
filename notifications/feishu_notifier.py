"""
飞书机器人通知 — 通过 Webhook 发送测试结果

支持:
    - 富文本 (post) 消息
    - 交互卡片 (interactive) 消息
"""

import time
import requests
from typing import Optional
from common.logger import log


class FeishuNotifier:
    """飞书机器人通知器。"""

    def __init__(self, webhook: str):
        self.webhook = webhook

    def send_text(self, text: str) -> bool:
        """发送纯文本消息。"""
        payload = {"msg_type": "text", "content": {"text": text}}
        return self._send(payload)

    def send_rich_text(self, title: str, content: list) -> bool:
        """发送富文本消息。

        Args:
            title: 标题
            content: 富文本内容列表 (飞书 post 格式)
        """
        payload = {
            "msg_type": "post",
            "content": {
                "post": {
                    "zh_cn": {
                        "title": title,
                        "content": content,
                    }
                }
            },
        }
        return self._send(payload)

    def send_card(self, title: str, elements: list) -> bool:
        """发送交互卡片消息。"""
        payload = {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {"tag": "plain_text", "content": title},
                    "template": "green" if "PASS" in title else "red",
                },
                "elements": elements,
            },
        }
        return self._send(payload)

    def send_test_report(self, results: dict) -> bool:
        """发送测试结果报告（卡片格式）。"""
        total = results.get("total", 0)
        passed = results.get("passed", 0)
        failed = results.get("failed", 0)
        skipped = results.get("skipped", 0)
        errors = results.get("errors", 0)
        duration = results.get("duration", 0)
        env = results.get("env", "unknown")

        pass_rate = (passed / total * 100) if total > 0 else 0
        status = "PASS" if failed == 0 and errors == 0 else "FAIL"

        # 使用富文本格式
        content = [
            [{"tag": "text", "text": f"环境: {env}\n"}],
            [{"tag": "text", "text": f"总计: {total}  通过: {passed}  失败: {failed}  跳过: {skipped}  错误: {errors}\n"}],
            [{"tag": "text", "text": f"通过率: {pass_rate:.1f}%\n"}],
            [{"tag": "text", "text": f"耗时: {duration:.1f}s\n"}],
            [{"tag": "text", "text": f"时间: {time.strftime('%Y-%m-%d %H:%M:%S')}"}],
        ]

        # 有 Allure HTML 地址时追加一条可点击链接（飞书 post 的 a 标签）
        report_url = results.get("report_url")
        if report_url:
            content.append([{"tag": "a", "text": "查看 Allure 报告", "href": report_url}])

        return self.send_rich_text(
            title=f"API 测试报告 [{status}]",
            content=content,
        )

    def _send(self, payload: dict) -> bool:
        """发送消息到飞书 Webhook。"""
        try:
            resp = requests.post(self.webhook, json=payload, timeout=10)
            result = resp.json()
            if result.get("code") == 0 or result.get("StatusCode") == 0:
                log.info("飞书通知发送成功")
                return True
            else:
                log.error(f"飞书通知发送失败: {result}")
                return False
        except Exception as e:
            log.error(f"飞书通知发送异常: {e}")
            return False
