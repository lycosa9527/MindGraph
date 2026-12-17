"""
Load Alipay certificate-mode material (app cert + Alipay cert + root cert).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey, RSAPublicKey
from cryptography.x509.oid import NameOID


@dataclass(frozen=True)
class AlipayCertMaterial:
    """Converted keys and certificate serials for the official Python SDK."""

    app_private_key_pkcs1: str = field(repr=False)
    alipay_public_key: str
    app_cert_sn: str
    alipay_root_cert_sn: str
    seller_id: str


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


# RFC 5758: these signature AlgorithmIdentifiers must omit parameters.
# Java 11 wrote an explicit NULL. cryptography warns, and a later release rejects it.
_BARE_SIGNATURE_OIDS = frozenset(
    {
        bytes.fromhex("2a8648ce3d040301"),  # ecdsa-with-SHA224
        bytes.fromhex("2a8648ce3d040302"),  # ecdsa-with-SHA256
        bytes.fromhex("2a8648ce3d040303"),  # ecdsa-with-SHA384
        bytes.fromhex("2a8648ce3d040304"),  # ecdsa-with-SHA512
        bytes.fromhex("608648016503040301"),  # dsa-with-SHA224
        bytes.fromhex("608648016503040302"),  # dsa-with-SHA256
        bytes.fromhex("608648016503040303"),  # dsa-with-SHA384
        bytes.fromhex("608648016503040304"),  # dsa-with-SHA512
    }
)
_SEQUENCE_TAG = 0x30
_OID_TAG = 0x06
_NULL_TAG = 0x05


class _DerNode:
    """One DER element. Constructed nodes keep children; primitive nodes keep bytes."""

    def __init__(self, tag: int, children: list["_DerNode"] | None, value: bytes) -> None:
        self.tag = tag
        self.children = children
        self.value = value


def _read_der_length(data: bytes, index: int) -> tuple[int, int]:
    """Return the length value and the index of the first content byte."""
    if index >= len(data):
        raise ValueError("DER truncated")
    first = data[index]
    if first < 0x80:
        return first, index + 1
    count = first & 0x7F
    if count == 0 or count > 3:
        raise ValueError("DER length")
    end = index + 1 + count
    if end > len(data):
        raise ValueError("DER length")
    return int.from_bytes(data[index + 1 : end], "big"), end


def _encode_der_length(length: int) -> bytes:
    """Minimal definite-length encoding."""
    if length < 0x80:
        return bytes((length,))
    raw = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes((0x80 | len(raw),)) + raw


def _parse_der(data: bytes, start: int) -> tuple[_DerNode, int]:
    """Parse one DER element. Returns the node and the index after it."""
    if start >= len(data):
        raise ValueError("DER truncated")
    tag = data[start]
    if tag & 0x1F == 0x1F:
        raise ValueError("DER long tag")
    length, content = _read_der_length(data, start + 1)
    end = content + length
    if end > len(data):
        raise ValueError("DER truncated")
    body = data[content:end]
    if tag & 0x20:
        children: list[_DerNode] = []
        cursor = 0
        while cursor < len(body):
            child, cursor = _parse_der(body, cursor)
            children.append(child)
        return _DerNode(tag, children, b""), end
    return _DerNode(tag, None, body), end


def _encode_der(node: _DerNode) -> bytes:
    """Write a node with minimal definite lengths."""
    if node.children is None:
        body = node.value
    else:
        body = b"".join(_encode_der(child) for child in node.children)
    return bytes((node.tag,)) + _encode_der_length(len(body)) + body


def _drop_java_signature_nulls(node: _DerNode) -> bool:
    """Remove a NULL parameter from ECDSA/DSA signature algorithms. Return whether any changed."""
    if node.children is None:
        return False
    changed = False
    for child in node.children:
        changed = _drop_java_signature_nulls(child) or changed
    if node.tag != _SEQUENCE_TAG or len(node.children) != 2:
        return changed
    oid, params = node.children
    if oid.tag != _OID_TAG or oid.value not in _BARE_SIGNATURE_OIDS:
        return changed
    if params.tag != _NULL_TAG or params.value:
        return changed
    node.children = [oid]
    return True


def certificate_der_for_cryptography(der: bytes) -> bytes:
    """Return DER that cryptography can load after Java's illegal NULL is removed.

    Only that NULL parameter is dropped. Issuer, serial, and the public key stay
    the same, so Alipay's certificate serial number does not change. An RSA
    signature keeps its required NULL and is returned unchanged.
    """
    try:
        node, end = _parse_der(der, 0)
    except ValueError:
        return der
    if end != len(der) or not _drop_java_signature_nulls(node):
        return der
    return _encode_der(node)


def _pem_certificate_der(pem: str) -> bytes:
    """DER bytes between the certificate markers."""
    lines = [line.strip() for line in pem.splitlines() if line.strip() and "-----" not in line]
    try:
        return base64.b64decode("".join(lines))
    except binascii.Error as exc:
        raise ValueError("Alipay certificate PEM is empty or invalid") from exc


def load_pem_certificates(pem_text: str) -> list[x509.Certificate]:
    """Parse one or more PEM certificates from a file body."""
    certs: list[x509.Certificate] = []
    for chunk in pem_text.split("-----END CERTIFICATE-----"):
        body = chunk.strip()
        if "BEGIN CERTIFICATE" not in body:
            continue
        pem = f"{body}\n-----END CERTIFICATE-----\n"
        der = certificate_der_for_cryptography(_pem_certificate_der(pem))
        certs.append(x509.load_der_x509_certificate(der))
    return certs


def is_merchant_pid(value: str) -> bool:
    """PC payment seller IDs are 16 ASCII digits starting with 2088."""
    return re.fullmatch(r"2088[0-9]{12}", value) is not None


def merchant_pid_from_cert(cert: x509.Certificate) -> str:
    """Only treat the common name as a PID when it has the seller ID format."""
    attributes = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    if not attributes:
        return ""
    value = attributes[0].value
    if isinstance(value, str) and is_merchant_pid(value):
        return value
    return ""


def certificate_sn(cert: x509.Certificate) -> str:
    """Alipay app/public cert SN: MD5(issuer RFC4514 + serial)."""
    payload = f"{cert.issuer.rfc4514_string()}{cert.serial_number}"
    return hashlib.md5(payload.encode("utf-8")).hexdigest()


def root_certificate_sn(certs: list[x509.Certificate]) -> str:
    """Join RSA-signed cert SNs in the Alipay root bundle with ``_``."""
    serials: list[str] = []
    for cert in certs:
        oid = cert.signature_algorithm_oid.dotted_string
        if oid.startswith("1.2.840.113549.1.1."):
            serials.append(certificate_sn(cert))
    return "_".join(serials)


@lru_cache(maxsize=1)
def load_rsa_private_key(raw: str) -> RSAPrivateKey:
    """Parse PKCS#8 or PKCS#1; avoid repeating RSA validation on every poll."""
    text = raw.strip().replace("\\n", "\n")
    if text.startswith("-----BEGIN "):
        loaded = serialization.load_pem_private_key(text.encode("utf-8"), password=None)
    else:
        der = base64.b64decode("".join(text.split()), validate=True)
        loaded = serialization.load_der_private_key(der, password=None)
    if not isinstance(loaded, RSAPrivateKey):
        raise ValueError("Alipay app private key is not RSA")
    return loaded


def load_rsa_public_key(raw: str) -> RSAPublicKey:
    """Load an Alipay RSA public key in PEM or key-tool one-line format."""
    text = raw.strip().replace("\\n", "\n")
    if text.startswith("-----BEGIN "):
        loaded = serialization.load_pem_public_key(text.encode("utf-8"))
    else:
        der = base64.b64decode("".join(text.split()), validate=True)
        loaded = serialization.load_der_public_key(der)
    if not isinstance(loaded, RSAPublicKey):
        raise ValueError("Alipay public key is not RSA")
    return loaded


def pkcs1_one_line(private_key: RSAPrivateKey) -> str:
    """SDK ``sign_with_rsa2`` requires PKCS#1 without PEM markers."""
    der = private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return base64.b64encode(der).decode("ascii")


def public_key_one_line(public_key: RSAPublicKey) -> str:
    """SubjectPublicKeyInfo body for SDK verify / notify RSA2."""
    der = public_key.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return base64.b64encode(der).decode("ascii")


def _private_key_path(cert_dir: Path) -> Path | None:
    matches = [path for path in cert_dir.glob("应用私钥*.txt") if path.is_file()]
    english = cert_dir / "app_private_key.txt"
    if english.is_file():
        matches.append(english)
    if len(matches) > 1:
        raise ValueError("Multiple Alipay private keys in certificate directory")
    return matches[0] if matches else None


def discover_cert_paths(cert_dir: Path, app_id: str) -> tuple[Path, Path, Path, Path]:
    """Resolve the four files the official key tool writes into one folder."""
    private_path = _private_key_path(cert_dir)
    if private_path is None:
        raise FileNotFoundError(f"no 应用私钥*.txt or app_private_key.txt in {cert_dir}")
    app_cert = cert_dir / f"appCertPublicKey_{app_id}.crt"
    alipay_cert = cert_dir / "alipayCertPublicKey_RSA2.crt"
    root_cert = cert_dir / "alipayRootCert.crt"
    if not app_cert.is_file() or not alipay_cert.is_file() or not root_cert.is_file():
        raise FileNotFoundError(f"missing app/alipay/root cert in {cert_dir}")
    return private_path, app_cert, alipay_cert, root_cert


def cert_bundle_present(cert_dir: Path, app_id: str) -> bool:
    """True when the upload folder has the private key and three cert PEMs."""
    if not cert_dir.is_dir():
        return False
    try:
        discover_cert_paths(cert_dir, app_id)
    except FileNotFoundError:
        return False
    return True


def load_cert_material(
    *,
    private_key_text: str,
    app_cert_text: str,
    alipay_cert_text: str,
    root_cert_text: str,
) -> AlipayCertMaterial:
    """Validate the private key against the app cert and return SDK material."""
    private_key = load_rsa_private_key(private_key_text)
    app_certs = load_pem_certificates(app_cert_text)
    alipay_certs = load_pem_certificates(alipay_cert_text)
    root_certs = load_pem_certificates(root_cert_text)
    if not app_certs or not alipay_certs or not root_certs:
        raise ValueError("Alipay certificate PEM is empty or invalid")
    app_cert = app_certs[0]
    alipay_cert = alipay_certs[0]
    now = datetime.now(UTC)
    for cert in (app_cert, alipay_cert):
        if not cert.not_valid_before_utc <= now <= cert.not_valid_after_utc:
            raise ValueError("Alipay certificate is expired or not yet valid")
    root_sn = root_certificate_sn(root_certs)
    if not root_sn:
        raise ValueError("Alipay root bundle is missing an RSA certificate")
    app_pub = app_cert.public_key()
    alipay_pub = alipay_cert.public_key()
    if not isinstance(app_pub, RSAPublicKey) or not isinstance(alipay_pub, RSAPublicKey):
        raise ValueError("Alipay certificates must contain RSA keys")
    if public_key_one_line(private_key.public_key()) != public_key_one_line(app_pub):
        raise ValueError("Alipay private key does not match appCertPublicKey")
    return AlipayCertMaterial(
        app_private_key_pkcs1=pkcs1_one_line(private_key),
        alipay_public_key=public_key_one_line(alipay_pub),
        app_cert_sn=certificate_sn(app_cert),
        alipay_root_cert_sn=root_sn,
        seller_id=merchant_pid_from_cert(app_cert),
    )


def load_cert_material_from_dir(cert_dir: Path, app_id: str) -> AlipayCertMaterial:
    """Load the key-tool output directory for ``app_id``."""
    private_path, app_cert_path, alipay_cert_path, root_cert_path = discover_cert_paths(cert_dir, app_id)
    return load_cert_material(
        private_key_text=_read_text(private_path),
        app_cert_text=_read_text(app_cert_path),
        alipay_cert_text=_read_text(alipay_cert_path),
        root_cert_text=_read_text(root_cert_path),
    )
