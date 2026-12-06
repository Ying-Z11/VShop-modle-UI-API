"""
通知工厂 — 统一通知入口

根据配置自动选择通知渠道（钉钉/飞书），支持多渠道并行通知。

CI 场景：Webhook 属于敏感信息，不写进仓库配置文件。
优先读环境变量（DINGTALK_WEBHOOK / DINGTALK_SECRET / FEISHU_WEBHOOK，
由 GitHub Secrets 注入），没有再用 config/<env>.yaml 里的值。
"""

import os
from typing import Optional, List
from config.settings import settings
from common.logger import log
from notifications.dingtalk_notifier import DingTalkNotifier
from notifications.feishu_notifier import FeishuNotifier


class NotifierFactory:
    """通知器工厂 — 创建并管理通知渠道。"""

    @staticmethod
    def create_dingtalk() -> Optional[DingTalkNotifier]:
        """创建钉钉通知器（环境变量优先，便于 CI 用 Secrets 注入）。"""
        webhook = os.getenv("DINGTALK_WEBHOOK") or settings.get("notification.dingtalk.webhook", "")
        secret = os.getenv("DINGTALK_SECRET") or settings.get("notification.dingtalk.secret", "")
        if not webhook:
            log.warning("钉钉 Webhook 未配置")
            return None
        return DingTalkNotifier(webhook, secret)

    @staticmethod
    def create_feishu() -> Optional[FeishuNotifier]:
        """创建飞书通知器（环境变量优先，便于 CI 用 Secrets 注入）。"""
        webhook = os.getenv("FEISHU_WEBHOOK") or settings.get("notification.feishu.webhook", "")
        if not webhook:
            log.warning("飞书 Webhook 未配置")
            return None
        return FeishuNotifier(webhook)

    @staticmethod
    def notify_all(results: dict) -> List[str]:
        """向所有已配置的渠道发送通知。

        Args:
            results: 测试结果字典

        Returns:
            发送成功的渠道列表
        """
        if not settings.get("notification.enabled", False):
            log.info("通知未启用，跳过发送")
            return []

        # 注入环境信息
        results["env"] = settings.get("env")

        sent_channels = []

        # 钉钉
        dingtalk = NotifierFactory.create_dingtalk()
        if dingtalk and dingtalk.send_test_report(results):
            sent_channels.append("dingtalk")

        # 飞书
        feishu = NotifierFactory.create_feishu()
        if feishu and feishu.send_test_report(results):
            sent_channels.append("feishu")

        if sent_channels:
            log.info(f"通知已发送到: {', '.join(sent_channels)}")
        else:
            log.warning("无通知渠道发送成功")

        return sent_channels
