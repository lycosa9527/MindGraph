"""Store a school's MindMate avatar on Tencent COS.

The database keeps the stored path. Test and production rewrite a local
``/static/org_mindmate_avatars/`` path to the public object in that
environment's folder. Dev keeps the stored path.
"""

from __future__ import annotations

import os
import re
import time
from urllib.parse import quote, unquote, urlparse

from config.cos_env_prefix import cos_env_root, cos_feature_prefix
from services.utils import tencent_cos_client as cos_client

_FEATURE = "mindmate-avatars"
_RELATIVE_KEY = re.compile(r"^orgs/(?P<org_id>\d+)/avatar\.(?P<ext>png|gif)$")
_STORED_LOCAL = re.compile(r"^/static/org_mindmate_avatars/(?P<org_id>\d+)/avatar\.(?P<ext>png|gif)$")


class MindmateAvatarStoreError(Exception):
    """COS rejected or could not store a school MindMate avatar."""


def mindmate_avatar_prefix() -> str:
    """Folder for school avatars. Production live key is ``mindmate-avatars/mindgraph``."""
    return cos_feature_prefix(_FEATURE, os.getenv("COS_MINDMATE_AVATAR_PREFIX", ""))


def _serves_avatar_from_cos() -> bool:
    """Test and production load the copied objects. Dev stays on local files."""
    return cos_env_root() in {"test", "production"}


def mindmate_avatar_cos_enabled() -> bool:
    """Test and production upload school avatars. Dev keeps writing the local file."""
    return _serves_avatar_from_cos() and cos_client.cos_credentials_configured()


def mindmate_avatar_url_for_client(stored: str | None) -> str | None:
    """Browser URL. Test and production map a stored local path onto COS."""
    if stored is None:
        return None
    stripped = stored.strip()
    if not stripped:
        return None
    if not _serves_avatar_from_cos():
        return stripped
    match = _STORED_LOCAL.fullmatch(stripped.split("?", 1)[0])
    if match is None:
        return stripped
    key = cos_client.cos_object_key(
        f"orgs/{match.group('org_id')}/avatar.{match.group('ext')}",
        prefix=mindmate_avatar_prefix(),
    )
    public = mindmate_avatar_public_url(key)
    if not public:
        return stripped
    query = stripped.split("?", 1)[1] if "?" in stripped else ""
    if re.fullmatch(r"v=\d+", query):
        return f"{public}?{query}"
    return public


def mindmate_avatar_object_key(org_id: int, *, animated: bool) -> str:
    """Stable object key. A new upload of the same format overwrites it."""
    filename = "avatar.gif" if animated else "avatar.png"
    return cos_client.cos_object_key(
        f"orgs/{org_id}/{filename}",
        prefix=mindmate_avatar_prefix(),
    )


def mindmate_avatar_public_url(object_key: str) -> str | None:
    """Virtual-host URL the browser can load without an app proxy."""
    bucket = cos_client.COS_BUCKET.strip()
    region = cos_client.COS_REGION.strip()
    if not bucket or not region:
        return None
    encoded = quote(object_key.lstrip("/"), safe="/")
    return f"https://{bucket}.cos.{region}.myqcloud.com/{encoded}"


def mindmate_avatar_object_key_from_url(value: str | None) -> str | None:
    """Return the COS key when ``value`` is one of our public avatar URLs."""
    if not value:
        return None
    bucket = cos_client.COS_BUCKET.strip()
    region = cos_client.COS_REGION.strip()
    if not bucket or not region:
        return None
    parsed = urlparse(value.strip())
    host = f"{bucket}.cos.{region}.myqcloud.com"
    if parsed.scheme != "https" or parsed.netloc != host:
        return None
    key = unquote(parsed.path.lstrip("/"))
    prefix = mindmate_avatar_prefix().strip("/") + "/"
    if not key.startswith(prefix):
        return None
    relative = key[len(prefix) :]
    if _RELATIVE_KEY.fullmatch(relative) is None:
        return None
    return key


def mindmate_avatar_org_id_from_url(value: str | None) -> int | None:
    """Organization id encoded in a public avatar URL."""
    key = mindmate_avatar_object_key_from_url(value)
    if key is None:
        return None
    prefix = mindmate_avatar_prefix().strip("/") + "/"
    match = _RELATIVE_KEY.fullmatch(key[len(prefix) :])
    if match is None:
        return None
    return int(match.group("org_id"))


def mindmate_avatar_is_animated(value: str | None) -> bool:
    """True when the stored URL names the GIF object."""
    path = (value or "").split("?", 1)[0].lower()
    return path.endswith(".gif")


def publish_mindmate_avatar_bytes(org_id: int, data: bytes, *, animated: bool) -> str:
    """Upload a public-read image and return a cache-busted COS URL."""
    if not data:
        raise MindmateAvatarStoreError("empty")
    key = mindmate_avatar_object_key(org_id, animated=animated)
    content_type = "image/gif" if animated else "image/png"
    uploaded = cos_client.upload_bytes(
        data,
        key,
        content_type=content_type,
        acl="public-read",
        log_prefix="[MindMateAvatar]",
    )
    if not uploaded:
        raise MindmateAvatarStoreError("unavailable")
    base = mindmate_avatar_public_url(key)
    if not base:
        raise MindmateAvatarStoreError("unavailable")
    return f"{base}?v={int(time.time())}"


def delete_mindmate_avatar_object(object_key: str | None) -> None:
    """Delete one avatar object. Missing keys are ignored."""
    if not object_key or not mindmate_avatar_cos_enabled():
        return
    cos_client.delete_object(object_key)


def delete_org_mindmate_avatar_objects(org_id: int) -> None:
    """Delete both the PNG and GIF objects for one school."""
    delete_mindmate_avatar_object(mindmate_avatar_object_key(org_id, animated=False))
    delete_mindmate_avatar_object(mindmate_avatar_object_key(org_id, animated=True))


def release_superseded_mindmate_avatar(
    org_id: int,
    old_avatar_url: str | None,
    new_avatar_url: str,
) -> None:
    """Drop the previous object and the format this upload replaced."""
    new_key = mindmate_avatar_object_key_from_url(new_avatar_url)
    old_key = mindmate_avatar_object_key_from_url(old_avatar_url)
    other = mindmate_avatar_object_key(
        org_id,
        animated=not mindmate_avatar_is_animated(new_avatar_url),
    )
    stale = []
    if old_key and old_key != new_key:
        stale.append(old_key)
    if other != new_key and other not in stale:
        stale.append(other)
    for object_key in stale:
        delete_mindmate_avatar_object(object_key)


def revert_published_mindmate_avatar(old_avatar_url: str | None, new_avatar_url: str) -> None:
    """Delete a COS object written before the database commit failed."""
    new_key = mindmate_avatar_object_key_from_url(new_avatar_url)
    old_key = mindmate_avatar_object_key_from_url(old_avatar_url)
    if new_key and new_key != old_key:
        delete_mindmate_avatar_object(new_key)
