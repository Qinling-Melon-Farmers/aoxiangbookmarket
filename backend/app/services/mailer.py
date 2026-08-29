"""SMTP 邮件发送。配置见 .env（SMTP_*），三档发件方案见 AGENTS.md §5.2。"""

import logging
from email.message import EmailMessage

import aiosmtplib

from app.core.config import Settings

logger = logging.getLogger(__name__)


async def send_code_email(settings: Settings, to_email: str, code: str) -> None:
    minutes = max(1, settings.code_expire_seconds // 60)
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to_email
    msg["Subject"] = "[翱翔书库] 注册验证码"
    msg.set_content(
        f"您好！\n\n您的翱翔书库注册验证码是：{code}\n"
        f"{minutes} 分钟内有效，请勿泄露给他人。\n\n"
        "若非本人操作，请忽略本邮件。"
    )
    await aiosmtplib.send(
        msg,
        hostname=settings.smtp_host,
        port=settings.smtp_port,
        use_tls=settings.smtp_implicit_tls,
        start_tls=not settings.smtp_implicit_tls,
        username=settings.smtp_user,
        password=settings.smtp_pass,
        timeout=15,
    )


async def send_code_email_safe(settings: Settings, to_email: str, code: str) -> None:
    """后台任务用：发送失败只记日志，不影响主流程。"""
    try:
        await send_code_email(settings, to_email, code)
    except Exception as exc:
        logger.error("验证码邮件发送失败 error_type=%s", type(exc).__name__)
