"""School MindMate avatars publish to COS and the stored URL is that object."""

from __future__ import annotations

import pytest

from services.auth import org_mindmate_avatar_cos as avatar_cos
from services.utils import tencent_cos_client as cos_client


@pytest.fixture(name="cos_bucket")
def cos_bucket_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the avatar URL parser at a fake bucket."""
    monkeypatch.setattr(cos_client, "COS_BUCKET", "mindgraph-1.cos-bucket")
    monkeypatch.setattr(cos_client, "COS_REGION", "ap-beijing")
    monkeypatch.setattr(cos_client, "COS_DOMAIN", "")
    monkeypatch.delenv("COS_MINDMATE_AVATAR_PREFIX", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("COS_ENV_PREFIX", raising=False)


def test_upload_runs_on_test_and_production(
    cos_bucket: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test and production publish when COS credentials exist. Dev stays local."""
    _ = cos_bucket
    monkeypatch.setattr(cos_client, "cos_credentials_configured", lambda: True)
    assert avatar_cos.mindmate_avatar_cos_enabled() is True
    monkeypatch.setenv("ENVIRONMENT", "test")
    assert avatar_cos.mindmate_avatar_cos_enabled() is True
    monkeypatch.setenv("ENVIRONMENT", "development")
    assert avatar_cos.mindmate_avatar_cos_enabled() is False


def test_client_url_on_production_points_at_the_live_object(cos_bucket: None) -> None:
    """Production serves the object copied under mindmate-avatars/mindgraph."""
    _ = cos_bucket
    stored = "/static/org_mindmate_avatars/8/avatar.png?v=3"
    url = avatar_cos.mindmate_avatar_url_for_client(stored)
    assert url == (
        "https://mindgraph-1.cos-bucket.cos.ap-beijing.myqcloud.com/mindmate-avatars/mindgraph/orgs/8/avatar.png?v=3"
    )
    assert avatar_cos.mindmate_avatar_url_for_client("  ") is None


def test_client_url_stays_local_in_development(
    cos_bucket: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dev keeps the path stored in the database."""
    _ = cos_bucket
    monkeypatch.setenv("ENVIRONMENT", "development")
    stored = "/static/org_mindmate_avatars/8/avatar.png?v=3"
    assert avatar_cos.mindmate_avatar_url_for_client(stored) == stored


def test_client_url_on_test_points_at_the_copied_object(
    cos_bucket: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test serves the object uploaded under test/mindmate-avatars."""
    _ = cos_bucket
    monkeypatch.setenv("ENVIRONMENT", "test")
    url = avatar_cos.mindmate_avatar_url_for_client("/static/org_mindmate_avatars/8/avatar.png?v=3")
    assert url == (
        "https://mindgraph-1.cos-bucket.cos.ap-beijing.myqcloud.com/test/mindmate-avatars/orgs/8/avatar.png?v=3"
    )


def test_object_key_from_url_accepts_our_public_avatar(cos_bucket: None) -> None:
    """A cache-busted URL in the school folder maps back to its object key."""
    _ = cos_bucket
    key = avatar_cos.mindmate_avatar_object_key(8, animated=False)
    url = f"{avatar_cos.mindmate_avatar_public_url(key)}?v=1783410294"
    assert avatar_cos.mindmate_avatar_object_key_from_url(url) == key
    assert avatar_cos.mindmate_avatar_org_id_from_url(url) == 8
    assert key == "mindmate-avatars/mindgraph/orgs/8/avatar.png"


def test_custom_domain_url_and_legacy_host_both_map_to_the_object(
    cos_bucket: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """New links use the custom domain. Older myqcloud links still name the same object."""
    _ = cos_bucket
    monkeypatch.setattr(cos_client, "COS_DOMAIN", "cosbucket.mindspringedu.com")
    key = avatar_cos.mindmate_avatar_object_key(8, animated=False)
    url = avatar_cos.mindmate_avatar_public_url(key)
    legacy = f"https://mindgraph-1.cos-bucket.cos.ap-beijing.myqcloud.com/{key}?v=3"
    assert url == f"https://cosbucket.mindspringedu.com/{key}"
    assert avatar_cos.mindmate_avatar_object_key_from_url(url) == key
    assert avatar_cos.mindmate_avatar_object_key_from_url(legacy) == key


def test_object_key_from_url_rejects_other_hosts(cos_bucket: None) -> None:
    """Another bucket, or a local static path, is not one of our objects."""
    _ = cos_bucket
    foreign = "https://evil.example/mindmate-avatars/mindgraph/orgs/8/avatar.png"
    assert avatar_cos.mindmate_avatar_object_key_from_url(foreign) is None
    assert avatar_cos.mindmate_avatar_object_key_from_url("/static/org_mindmate_avatars/8/avatar.png") is None


def test_publish_returns_public_url(cos_bucket: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """A successful put returns the public URL with a cache buster."""
    _ = cos_bucket
    seen: dict[str, object] = {}

    def _upload(data: bytes, object_key: str, **kwargs: object) -> bool:
        seen["data"] = data
        seen["key"] = object_key
        seen["acl"] = kwargs.get("acl")
        seen["content_type"] = kwargs.get("content_type")
        return True

    monkeypatch.setattr(cos_client, "upload_bytes", _upload)
    url = avatar_cos.publish_mindmate_avatar_bytes(11, b"png-bytes", animated=False)
    assert seen["key"] == "mindmate-avatars/mindgraph/orgs/11/avatar.png"
    assert seen["acl"] == "public-read"
    assert seen["content_type"] == "image/png"
    assert url.startswith("https://mindgraph-1.cos-bucket.cos.ap-beijing.myqcloud.com/")
    assert "orgs/11/avatar.png?v=" in url


def test_publish_failure_raises(cos_bucket: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """A refused upload does not invent a URL."""
    _ = cos_bucket
    monkeypatch.setattr(cos_client, "upload_bytes", lambda *_args, **_kwargs: False)
    with pytest.raises(avatar_cos.MindmateAvatarStoreError):
        avatar_cos.publish_mindmate_avatar_bytes(11, b"png-bytes", animated=False)


def test_release_keeps_the_new_object_and_drops_the_other_format(
    cos_bucket: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Replacing a PNG with a GIF deletes the PNG object only."""
    _ = cos_bucket
    deleted: list[str] = []
    monkeypatch.setattr(avatar_cos, "mindmate_avatar_cos_enabled", lambda: True)
    monkeypatch.setattr(cos_client, "delete_object", lambda key: deleted.append(key) or True)
    old_key = avatar_cos.mindmate_avatar_object_key(4, animated=False)
    new_key = avatar_cos.mindmate_avatar_object_key(4, animated=True)
    old_url = f"{avatar_cos.mindmate_avatar_public_url(old_key)}?v=1"
    new_url = f"{avatar_cos.mindmate_avatar_public_url(new_key)}?v=2"
    avatar_cos.release_superseded_mindmate_avatar(4, old_url, new_url)
    assert deleted == [old_key]
