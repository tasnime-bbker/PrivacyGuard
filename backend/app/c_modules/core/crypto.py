"""Envelope Encryption (AES-256-GCM), Hashing, and TOTP MFA utilities (NFR-01, NFR-02)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from typing import Tuple

import pyotp
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.c_modules.core.config import settings


def _master_key_bytes() -> bytes:
    raw = base64.b64decode(settings.master_encryption_key)
    if len(raw) < 32:
        raw = hashlib.sha256(raw).digest()
    return raw[:32]


def generate_user_dek_wrapped() -> str:
    """Generate a random per-user 256-bit DEK and wrap it with the master KEK."""
    dek = AESGCM.generate_key(bit_length=256)
    kek = _master_key_bytes()
    nonce = os.urandom(12)
    ct = AESGCM(kek).encrypt(nonce, dek, b"pg-dek-wrap")
    return base64.b64encode(nonce + ct).decode("ascii")


def unwrap_user_dek(wrapped_dek: str) -> bytes:
    blob = base64.b64decode(wrapped_dek)
    nonce, ct = blob[:12], blob[12:]
    return AESGCM(_master_key_bytes()).decrypt(nonce, ct, b"pg-dek-wrap")


def encrypt_with_dek(plaintext: str, wrapped_dek: str) -> str:
    dek = unwrap_user_dek(wrapped_dek)
    nonce = os.urandom(12)
    ct = AESGCM(dek).encrypt(nonce, plaintext.encode("utf-8"), b"pg-field")
    return base64.b64encode(nonce + ct).decode("ascii")


def decrypt_with_dek(ciphertext_b64: str, wrapped_dek: str) -> str:
    dek = unwrap_user_dek(wrapped_dek)
    blob = base64.b64decode(ciphertext_b64)
    nonce, ct = blob[:12], blob[12:]
    return AESGCM(dek).decrypt(nonce, ct, b"pg-field").decode("utf-8")


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_password(password: str, salt: str | None = None) -> str:
    s = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), s.encode("utf-8"), 120_000)
    return f"{s}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        s, expected = stored.split("$", 1)
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), s.encode("utf-8"), 120_000)
    return hmac.compare_digest(dk.hex(), expected)


def mask_preview(kind: str, value: str) -> str:
    v = value.strip()
    if kind == "email" and "@" in v:
        local, dom = v.split("@", 1)
        return f"{local[:2]}***@{dom}"
    if kind == "phone" and len(v) >= 4:
        return f"***{v[-4:]}"
    if len(v) <= 3:
        return "***"
    return f"{v[:2]}***{v[-1]}"


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def verify_totp_code(secret: str, code: str) -> bool:
    totp = pyotp.TOTP(secret)
    return totp.verify(code.strip(), valid_window=1)
