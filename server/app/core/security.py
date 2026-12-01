"""
安全工具模块：负责密码哈希（Argon2）、JWT 登录令牌签发/校验，
以及敏感配置（如 OpenAI API Key）的对称加密与脱敏展示。
"""

import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

# 使用 OWASP 推荐的 Argon2id 哈希算法保护用户密码
_password_hasher = PasswordHasher()
_JWT_ALGORITHM = "HS256"


def hash_password(plain_password: str) -> str:
    """将明文密码做单向安全哈希，绝不存明文。"""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """校验明文密码与数据库哈希是否一致。"""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def generate_temp_password(length: int = 12) -> str:
    """生成易读的随机临时密码（用于管理员帮亲友重置忘记的密码）。"""
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def create_access_token(
    *,
    user_id: int,
    role: str,
    token_version: int,
    device_id: str,
) -> str:
    """签发 JWT 登录令牌，包含 token_version 以便随时踢出旧会话。"""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "ver": token_version,
        "did": device_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.jwt_expire_days)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=_JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any] | None:
    """解析并校验 JWT 令牌；过期或签名无效时返回 None。"""
    settings = get_settings()
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[_JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


def _get_fernet() -> Fernet:
    """派生 32 字节 Fernet 加密器，用于加密数据库中的第三方 API Key。"""
    settings = get_settings()
    raw_secret = settings.api_key_encryption_key or settings.jwt_secret
    digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plain_text: str) -> str:
    """加密敏感文本（如 OpenAI API Key）。"""
    if not plain_text:
        return ""
    return _get_fernet().encrypt(plain_text.encode("utf-8")).decode("utf-8")


def decrypt_secret(cipher_text: str) -> str:
    """解密敏感文本；若密钥变更导致无法解密则返回空字符串。"""
    if not cipher_text:
        return ""
    try:
        return _get_fernet().decrypt(cipher_text.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""


def mask_secret(plain_text: str) -> str:
    """对敏感密钥做脱敏显示（如 sk-****abcd），防止界面明文泄漏。"""
    if not plain_text:
        return ""
    if len(plain_text) <= 8:
        return "****"
    return f"{plain_text[:4]}****{plain_text[-4:]}"
