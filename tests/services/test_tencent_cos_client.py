"""Tests for Tencent COS client helpers."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from services.utils import tencent_cos_client


def test_cos_object_key_normalizes_prefix() -> None:
    """Relative keys sit under the configured prefix."""
    with patch.object(tencent_cos_client, "COS_KEY_PREFIX", "backups/test"):
        key = tencent_cos_client.cos_object_key("sync/crowdsec/blocklist.txt")
        assert key == "backups/test/sync/crowdsec/blocklist.txt"


def test_sha256_hex() -> None:
    """SHA-256 hex digest is 64 characters."""
    digest = tencent_cos_client.sha256_hex(b"hello")
    assert len(digest) == 64


def test_cos_bucket_configured_rejects_env_example_placeholder() -> None:
    """Placeholder bucket names from env.example count as unset."""
    assert tencent_cos_client.cos_bucket_configured("mindgraph-1356113246") is True
    assert tencent_cos_client.cos_bucket_configured("your-bucket-name-appid") is False
    assert tencent_cos_client.cos_bucket_configured("") is False


def test_cos_custom_domain_normalizes_hostname() -> None:
    """A URL-shaped COS_DOMAIN becomes a hostname. Junk is ignored."""
    with patch.object(tencent_cos_client, "COS_DOMAIN", "https://cosbucket.mindspringedu.com/"):
        assert tencent_cos_client.cos_custom_domain() == "cosbucket.mindspringedu.com"
    with patch.object(tencent_cos_client, "COS_DOMAIN", "not a host"):
        assert tencent_cos_client.cos_custom_domain() == ""
    with patch.object(tencent_cos_client, "COS_DOMAIN", ""):
        assert tencent_cos_client.cos_custom_domain() == ""


def test_cos_public_object_url_prefers_custom_domain_and_keeps_legacy_host() -> None:
    """Public links use the custom domain. The old virtual host still counts as ours."""
    with (
        patch.object(tencent_cos_client, "COS_BUCKET", "mindgraph-1356113246"),
        patch.object(tencent_cos_client, "COS_REGION", "ap-beijing"),
        patch.object(tencent_cos_client, "COS_DOMAIN", "cosbucket.mindspringedu.com"),
    ):
        url = tencent_cos_client.cos_public_object_url("dev/avatars/users/7.png")
        assert url == "https://cosbucket.mindspringedu.com/dev/avatars/users/7.png"
        legacy = "mindgraph-1356113246.cos.ap-beijing.myqcloud.com"
        assert tencent_cos_client.cos_public_host_matches("cosbucket.mindspringedu.com") is True
        assert tencent_cos_client.cos_public_host_matches(legacy) is True
        assert tencent_cos_client.cos_public_host_matches("evil.example") is False


def test_build_cos_config_sets_custom_domain() -> None:
    """CosConfig receives the custom domain so presigned URLs use that host."""
    seen: dict[str, object] = {}

    def _capture(**kwargs: object) -> dict[str, object]:
        seen.update(kwargs)
        return kwargs

    with (
        patch.object(tencent_cos_client, "COS_SECRET_ID", "AKID"),
        patch.object(tencent_cos_client, "COS_SECRET_KEY", "secret"),
        patch.object(tencent_cos_client, "COS_REGION", "ap-beijing"),
        patch.object(tencent_cos_client, "COS_BUCKET", "mindgraph-1356113246"),
        patch.object(tencent_cos_client, "COS_DOMAIN", "cosbucket.mindspringedu.com"),
        patch.object(tencent_cos_client, "CosConfig", side_effect=_capture),
    ):
        config = tencent_cos_client.build_cos_config()
    assert config is not None
    assert seen["Domain"] == "cosbucket.mindspringedu.com"
    assert seen["Scheme"] == "https"


def test_cos_credentials_configured_ignores_placeholder_bucket() -> None:
    """A placeholder bucket does not count as configured credentials."""
    with (
        patch.object(tencent_cos_client, "COS_SECRET_ID", "AKID"),
        patch.object(tencent_cos_client, "COS_SECRET_KEY", "secret"),
        patch.object(tencent_cos_client, "COS_REGION", "ap-beijing"),
        patch.object(tencent_cos_client, "COS_BUCKET", "your-bucket-name-appid"),
    ):
        assert tencent_cos_client.cos_credentials_configured() is False


def test_upload_file_delegates_to_client(tmp_path: Path) -> None:
    """upload_file hands the local path to the COS client."""
    local = tmp_path / "sample.dump"
    local.write_bytes(b"data")
    mock_client = MagicMock()
    mock_client.upload_file.return_value = {"ETag": "abc"}
    with patch.object(tencent_cos_client, "get_cos_client", return_value=mock_client):
        with patch.object(tencent_cos_client, "cos_credentials_configured", return_value=True):
            with patch.object(tencent_cos_client, "COS_BUCKET", "bucket"):
                ok = tencent_cos_client.upload_file(local, "backups/test/sample.dump")
    assert ok is True
    mock_client.upload_file.assert_called_once()


def test_private_clip_artifacts(tmp_path: Path) -> None:
    """Generated audio and JSON must not inherit an overly broad bucket ACL."""
    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"audio")
    client = MagicMock()
    with patch.object(tencent_cos_client, "get_cos_client", return_value=client):
        assert tencent_cos_client.upload_file(audio, "audio.mp3", acl="private")
        assert tencent_cos_client.put_json("captions.json", {"cues": []}, acl="private")
    assert client.upload_file.call_args.kwargs["ACL"] == "private"
    assert client.put_object.call_args.kwargs["ACL"] == "private"
    assert client.put_object.call_args.kwargs["ContentType"] == "application/json"
