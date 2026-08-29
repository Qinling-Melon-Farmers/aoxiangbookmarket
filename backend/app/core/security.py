"""密码哈希（argon2）与 JWT 签发/校验。"""

from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")

TokenType = Literal["access", "refresh", "verification"]


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def _encode(payload: dict, secret_key: str) -> str:
    return jwt.encode(payload, secret_key, algorithm="HS256")


def create_token(
    *,
    user_id: int,
    token_type: TokenType,
    secret_key: str,
    expires_delta: timedelta,
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    return _encode(payload, secret_key)


def create_access_token(user_id: int, secret_key: str, expire_minutes: int) -> str:
    return create_token(
        user_id=user_id,
        token_type="access",
        secret_key=secret_key,
        expires_delta=timedelta(minutes=expire_minutes),
    )


def create_refresh_token(user_id: int, secret_key: str, expire_days: int) -> str:
    return create_token(
        user_id=user_id,
        token_type="refresh",
        secret_key=secret_key,
        expires_delta=timedelta(days=expire_days),
    )


def create_verification_token(user_id: int, secret_key: str, expire_days: int = 30) -> str:
    return create_token(
        user_id=user_id,
        token_type="verification",
        secret_key=secret_key,
        expires_delta=timedelta(days=expire_days),
    )


def decode_token(token: str, secret_key: str, expected_type: TokenType) -> int:
    """校验并解析 token，返回 user_id。

    失败（过期/签名错/类型不符）抛 jwt.PyJWTError 或 ValueError。
    """
    payload = jwt.decode(token, secret_key, algorithms=["HS256"])
    if payload.get("type") != expected_type:
        raise ValueError("token type mismatch")
    return int(payload["sub"])


def hash_code(code: str, secret_key: str) -> str:
    """验证码使用服务端密钥计算 HMAC，不保存可离线穷举的裸摘要。"""
    import hashlib
    import hmac

    return hmac.new(secret_key.encode(), code.encode(), hashlib.sha256).hexdigest()
