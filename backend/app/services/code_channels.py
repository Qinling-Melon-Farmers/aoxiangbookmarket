"""验证码投递通道注册表（AGENTS.md §5.2）。

按注册顺序选择第一个 enabled 的通道：
- smtp：生产主路径（校园邮箱授权码 / 云邮件推送，全部走 .env）
- dev_echo：开发环境回显，无 SMTP 时联调用

扩展新通道（短信、校园通知、人工审核旁路）：新增类并 @code_channels.register。
"""


from fastapi import BackgroundTasks

from app.core.config import Settings
from app.core.errors import MailNotConfigured
from app.core.registry import Registry
from app.services.mailer import send_code_email_safe

code_channels: Registry[str, type] = Registry("code_channel")


@code_channels.register("smtp")
class SmtpChannel:
    name = "smtp"

    @classmethod
    def enabled(cls, settings: Settings) -> bool:
        return settings.smtp_configured

    @classmethod
    def deliver(
        cls, background_tasks: BackgroundTasks, settings: Settings, email: str, code: str
    ) -> str | None:
        background_tasks.add_task(send_code_email_safe, settings, email, code)
        return None


@code_channels.register("dev_echo")
class DevEchoChannel:
    name = "dev_echo"

    @classmethod
    def enabled(cls, settings: Settings) -> bool:
        return settings.is_dev

    @classmethod
    def deliver(
        cls, background_tasks: BackgroundTasks, settings: Settings, email: str, code: str
    ) -> str | None:
        # 直接回显给调用方，便于本地联调；生产环境该通道不可用
        return code


def deliver_code(
    background_tasks: BackgroundTasks, settings: Settings, email: str, code: str
) -> str | None:
    """选择可用通道投递验证码。返回 dev_code（仅 dev_echo 通道非 None）。

    无任何可用通道时抛 503 MailNotConfigured。
    """
    for _name, channel in code_channels.ordered():
        if channel.enabled(settings):
            return channel.deliver(background_tasks, settings, email, code)
    raise MailNotConfigured("邮件服务未配置，请联系管理员或使用人工审核通道")
