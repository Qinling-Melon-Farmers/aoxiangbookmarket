"""SMTP 发信自测工具：读取 backend/.env 的 SMTP_* 配置，发一封测试邮件。

用法（仓库根目录下）：
    conda run -n aoxiang python scripts/test_smtp_send.py                  # 发给 SMTP_USER 自己
    conda run -n aoxiang python scripts/test_smtp_send.py 收件人@example.com  # 发给指定邮箱

退出码 0 = 登录并发信成功；认证失败通常为 535，说明账号未开通客户端发信或密码不对。
"""

import smtplib
import ssl
import sys
from email.header import Header
from email.mime.text import MIMEText
from email.utils import parseaddr
from pathlib import Path


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        env[key.strip()] = value.strip()
    return env


def main() -> int:
    env_path = Path(__file__).resolve().parent.parent / "backend" / ".env"
    env = load_env(env_path)
    host = env.get("SMTP_HOST")
    port = int(env.get("SMTP_PORT", "465"))
    user = env.get("SMTP_USER", "")
    password = env.get("SMTP_PASS", "")
    sender = env.get("SMTP_FROM", "")
    target = sys.argv[1] if len(sys.argv) > 1 else user
    if not (host and user and password and sender):
        print("缺少 SMTP_HOST / SMTP_USER / SMTP_PASS / SMTP_FROM，请先填写 backend/.env")
        return 1
    if port not in {465, 587}:
        print("SMTP_PORT 只允许 465（隐式 TLS）或 587（STARTTLS）")
        return 1

    message = MIMEText("这是翱翔书库 SMTP 配置自测邮件，收到即说明发信通道可用。", "plain", "utf-8")
    message["Subject"] = Header("翱翔书库 SMTP 自测", "utf-8")
    message["From"] = sender
    message["To"] = target

    if port == 465:
        server = smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=15)
    else:
        server = smtplib.SMTP(host, port, timeout=15)
        server.starttls(context=ssl.create_default_context())
    try:
        server.login(user, password)
        server.sendmail(parseaddr(sender)[1], [target], message.as_string())
    except smtplib.SMTPAuthenticationError as e:
        print(f"认证失败（{e.smtp_code} {e.smtp_error.decode(errors='replace')}）："
              "尝试用网页登录密码；若仍失败，说明账号未开通客户端发信权限，请联系网络管理员或改用 QQ 邮箱授权码。")
        return 2
    finally:
        server.quit()

    print(f"发信成功：{sender} -> {target}（经 {host}:{port}），请检查收件箱/垃圾箱")
    return 0


if __name__ == "__main__":
    sys.exit(main())
