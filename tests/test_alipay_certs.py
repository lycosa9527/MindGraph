"""Unit tests for Alipay certificate-mode key loading."""

from __future__ import annotations

import warnings
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.utils import CryptographyDeprecationWarning
from cryptography.x509.oid import NameOID

from services.markets.alipay_certs import (
    cert_bundle_present,
    certificate_der_for_cryptography,
    load_cert_material,
    load_pem_certificates,
    load_rsa_private_key,
    pkcs1_one_line,
    public_key_one_line,
)
from services.markets.alipay_settings import (
    DEFAULT_ALIPAY_CERT_DIR,
    alipay_config_problems,
    alipay_gateway_problems,
    load_alipay_config,
    resolve_alipay_cert_dir,
)


def _self_signed(key: rsa.RSAPrivateKey, common_name: str, *, expired: bool = False) -> x509.Certificate:
    """Build a short-lived self-signed RSA cert for tests."""
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    now = datetime.now(UTC) - timedelta(days=2 if expired else 0)
    return (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(123456789)
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .sign(key, hashes.SHA256())
    )


def _pem_cert(cert: x509.Certificate) -> str:
    return cert.public_bytes(serialization.Encoding.PEM).decode("ascii")


def test_pkcs8_oneline_converts_for_official_sdk() -> None:
    """Test pkcs8 oneline converts for official sdk."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pkcs8 = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    oneline = "".join(line.strip() for line in pkcs8.splitlines() if "BEGIN" not in line and "END" not in line)
    loaded = load_rsa_private_key(oneline)
    pkcs1 = pkcs1_one_line(loaded)
    assert "BEGIN" not in pkcs1
    assert pkcs1.startswith("MII")


def test_pkcs1_oneline_loads_for_python_key_tool() -> None:
    """Alipay's non-Java key is a one-line PKCS#1 private key."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pkcs1 = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    oneline = "".join(line.strip() for line in pkcs1.splitlines() if "BEGIN" not in line and "END" not in line)
    loaded = load_rsa_private_key(oneline)
    assert pkcs1_one_line(loaded) == oneline


def test_load_cert_material_rejects_mismatched_private_key() -> None:
    """Test load cert material rejects mismatched private key."""
    app_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    alipay_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app_cert = _self_signed(app_key, "app")
    alipay_cert = _self_signed(alipay_key, "alipay")
    with pytest.raises(ValueError, match="does not match"):
        load_cert_material(
            private_key_text=other_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            ).decode("ascii"),
            app_cert_text=_pem_cert(app_cert),
            alipay_cert_text=_pem_cert(alipay_cert),
            root_cert_text=_pem_cert(alipay_cert),
        )


def test_load_cert_material_round_trip() -> None:
    """Test load cert material round trip."""
    app_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    alipay_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app_cert = _self_signed(app_key, "2088000000000001")
    alipay_cert = _self_signed(alipay_key, "alipay")
    material = load_cert_material(
        private_key_text=app_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode("ascii"),
        app_cert_text=_pem_cert(app_cert),
        alipay_cert_text=_pem_cert(alipay_cert),
        root_cert_text=_pem_cert(alipay_cert),
    )
    assert material.app_cert_sn
    assert material.alipay_root_cert_sn
    assert material.alipay_public_key.startswith("MII")
    assert material.app_private_key_pkcs1.startswith("MII")
    assert material.seller_id == "2088000000000001"


# ECDSA-with-SHA256 certificate whose signature AlgorithmIdentifier includes
# the NULL parameter Java 11 writes. cryptography warns on these bytes.
_JAVA_ECDSA_NULL_PEM = """-----BEGIN CERTIFICATE-----
MIIBHjCBw6ADAgECAgEqMAwGCCqGSM49BAMCBQAwFzEVMBMGA1UEAwwMYWxpcGF5
LWVjZHNhMB4XDTI2MTIxMDEzMzcxMVoXDTI3MDExMDEzMzcxMVowFzEVMBMGA1UE
AwwMYWxpcGF5LWVjZHNhMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEmZT9ufoa
rOrk1GCmPLJZAxo/YL9nTmr45GUn1DRgXEAHxJtc3qAdJu2wg71bzrwVyDi0TU56
tbmFqZU320mjRTAMBggqhkjOPQQDAgUAA0gAMEUCIQCxaiWNMNATzhW6j70BJyai
RwYqU0i/NhqqDx3fXRWuQwIgZzuWtabeKzoMGfjJkLlNc0Om+kVePV8q4mrdr9hw
SKk=
-----END CERTIFICATE-----
"""


def test_java_ecdsa_null_parameter_loads_without_a_warning() -> None:
    """The Alipay root bundle can contain this Java encoding. It must still load."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", CryptographyDeprecationWarning)
        loaded = load_pem_certificates(_JAVA_ECDSA_NULL_PEM)
    assert not any("NULL parameter" in str(item.message) for item in caught)
    assert len(loaded) == 1
    assert loaded[0].serial_number == 42
    assert loaded[0].signature_algorithm_oid.dotted_string == "1.2.840.10045.4.3.2"


def test_rsa_signature_keeps_its_required_null() -> None:
    """sha256WithRSAEncryption must keep the NULL parameter RFC 4055 requires."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    der = _self_signed(key, "2088000000000001").public_bytes(serialization.Encoding.DER)
    assert certificate_der_for_cryptography(der) == der


def test_empty_cert_dir_is_not_ready(tmp_path) -> None:
    """Test empty cert dir is not ready."""
    assert cert_bundle_present(tmp_path, "2021000000000000") is False


def test_default_cert_dir_is_repo_data_folder(monkeypatch) -> None:
    """Test default cert dir is repo data folder."""
    monkeypatch.delenv("ALIPAY_CERT_DIR", raising=False)
    assert DEFAULT_ALIPAY_CERT_DIR == "data/alipay-certs"
    assert resolve_alipay_cert_dir() == Path(DEFAULT_ALIPAY_CERT_DIR)


@pytest.fixture(name="merchant_env")
def _merchant_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[rsa.RSAPrivateKey, rsa.RSAPrivateKey]:
    """Use only generated keys and a temporary deployment directory."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ALIPAY_CERT_DIR", raising=False)
    monkeypatch.delenv("ALIPAY_SELLER_ID", raising=False)
    monkeypatch.setenv("ALIPAY_APP_ID", "2021000000000000")
    monkeypatch.setenv("ALIPAY_SANDBOX", "false")
    monkeypatch.setenv("ALIPAY_NOTIFY_BASE_URL", "https://pay.example.com/")
    app = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    alipay = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = app.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    public = alipay.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    monkeypatch.setenv("ALIPAY_APP_PRIVATE_KEY", private.decode("ascii").replace("\n", "\\n"))
    monkeypatch.setenv("ALIPAY_ALIPAY_PUBLIC_KEY", public.decode("ascii"))
    return app, alipay


def test_live_public_key_mode_normalizes_keys_and_requires_pid(merchant_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """The same loader powers startup validation and runtime feature reloads."""
    app, alipay = merchant_env
    assert "ALIPAY_SELLER_ID" in alipay_config_problems()[0]
    assert load_alipay_config() is None
    monkeypatch.setenv("ALIPAY_SELLER_ID", "2021000000000000")
    assert "ALIPAY_SELLER_ID" in alipay_config_problems()[0]
    monkeypatch.setenv("ALIPAY_SELLER_ID", "2088000000000001")
    cfg = load_alipay_config()
    assert cfg is not None and not cfg.uses_certificate_mode
    assert cfg.seller_id == "2088000000000001"
    assert cfg.app_private_key == pkcs1_one_line(app)
    assert cfg.alipay_public_key == public_key_one_line(alipay.public_key())
    assert cfg.notify_base_url == "https://pay.example.com"
    monkeypatch.setenv("ALIPAY_APP_PRIVATE_KEY", "not a valid key")
    assert load_alipay_config() is None
    assert "ALIPAY_APP_PRIVATE_KEY" in alipay_config_problems()[0]


@pytest.mark.usefixtures("merchant_env")
def test_sandbox_selection_and_invalid_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    """Startup and runtime agree on explicit yes/1 and refuse ambiguous gateway flags."""
    monkeypatch.setenv("ALIPAY_SANDBOX", "typo")
    assert "ALIPAY_SANDBOX" in alipay_config_problems()[0]
    monkeypatch.setenv("ALIPAY_SANDBOX", " YES ")
    monkeypatch.setenv("ALIPAY_APP_ID", "9021000000000000")
    cfg = load_alipay_config()
    assert cfg is not None and cfg.sandbox


def test_live_certificate_mode_checks_pid_and_bundle(merchant_env, monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    """A configured bundle cannot silently fall back to a separate public-key configuration."""
    app, alipay = merchant_env
    monkeypatch.setenv("ALIPAY_CERT_DIR", str(tmp_path))
    monkeypatch.setenv("ALIPAY_SELLER_ID", "2088000000000002")
    assert load_alipay_config() is None
    app_cert = _pem_cert(_self_signed(app, "2088000000000001"))
    public_cert = _pem_cert(_self_signed(alipay, "alipay"))
    (tmp_path / "app_private_key.txt").write_text(pkcs1_one_line(app), encoding="utf-8")
    (tmp_path / "appCertPublicKey_2021000000000000.crt").write_text(app_cert, encoding="utf-8")
    (tmp_path / "alipayCertPublicKey_RSA2.crt").write_text(public_cert, encoding="utf-8")
    (tmp_path / "alipayRootCert.crt").write_text(public_cert, encoding="utf-8")
    assert "ALIPAY_SELLER_ID" in alipay_config_problems()[0]
    monkeypatch.delenv("ALIPAY_SELLER_ID")
    cfg = load_alipay_config()
    assert cfg is not None and cfg.uses_certificate_mode
    assert cfg.seller_id == "2088000000000001"
    (tmp_path / "alipayRootCert.crt").write_text(_JAVA_ECDSA_NULL_PEM, encoding="utf-8")
    assert load_alipay_config() is None
    (tmp_path / "alipayRootCert.crt").write_text(public_cert, encoding="utf-8")
    expired = _pem_cert(_self_signed(alipay, "alipay", expired=True))
    (tmp_path / "alipayCertPublicKey_RSA2.crt").write_text(expired, encoding="utf-8")
    assert load_alipay_config() is None


@pytest.mark.parametrize(
    "base",
    ["", "http://pay.example.com", "https://", "https://localhost", "https://pay.example.com?x=y", "https://a.b:bad"],
)
def test_live_notify_origin_required(base: str) -> None:
    """Reject callback values that cannot serve a public HTTPS notification."""
    assert alipay_gateway_problems("2021000000000000", sandbox=False, notify_base=base)
