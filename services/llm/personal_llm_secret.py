"""Encrypt a member LLM key at rest. Callers still need the plaintext to send a request."""

from __future__ import annotations

import base64
import logging
import os
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from services.utils.error_types import CRYPTO_DECRYPT_ERRORS
from utils.auth.jwt_secret import get_jwt_secret, get_jwt_secret_previous

logger = logging.getLogger(__name__)

_PREFIX = "mgllm1."
_SALT_LEN = 16
_NONCE_LEN = 12
_INFO = b"mindgraph.personal-llm.api-key"
PERSONAL_LLM_KEY_PLACEHOLDER = "••••••••"


def _aes_key(secret: str, salt: bytes) -> bytes:
    """32-byte AES key. The salt is stored with the ciphertext, not reused."""
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        info=_INFO,
    ).derive(secret.encode("utf-8"))


def seal_personal_llm_api_key(raw: str) -> str:
    """Return salted AES-GCM ciphertext. The same key seals to a new blob each time."""
    salt = os.urandom(_SALT_LEN)
    nonce = os.urandom(_NONCE_LEN)
    packed = (
        salt
        + nonce
        + AESGCM(_aes_key(get_jwt_secret(), salt)).encrypt(
            nonce,
            raw.encode("utf-8"),
            _INFO,
        )
    )
    return _PREFIX + base64.urlsafe_b64encode(packed).decode("ascii")


def _open_with_secret(packed: bytes, secret: str) -> str | None:
    """Try one JWT secret. Return None when the tag does not match."""
    if len(packed) <= _SALT_LEN + _NONCE_LEN:
        return None
    salt = packed[:_SALT_LEN]
    nonce = packed[_SALT_LEN : _SALT_LEN + _NONCE_LEN]
    body = packed[_SALT_LEN + _NONCE_LEN :]
    try:
        return AESGCM(_aes_key(secret, salt)).decrypt(nonce, body, _INFO).decode("utf-8")
    except CRYPTO_DECRYPT_ERRORS:
        return None


def read_personal_llm_api_key(stored: Any) -> str:
    """Plaintext for a request. A legacy row that is not sealed is returned as stored."""
    text = str(stored).strip() if stored is not None else ""
    if not text or not text.startswith(_PREFIX):
        return text
    try:
        packed = base64.urlsafe_b64decode(text[len(_PREFIX) :].encode("ascii"))
    except CRYPTO_DECRYPT_ERRORS:
        logger.warning("Personal LLM key could not be decoded")
        return ""
    secrets = [get_jwt_secret()]
    previous = get_jwt_secret_previous()
    if previous and previous not in secrets:
        secrets.append(previous)
    for secret in secrets:
        plain = _open_with_secret(packed, secret)
        if plain is not None:
            return plain
    logger.warning("Personal LLM key could not be decrypted")
    return ""
