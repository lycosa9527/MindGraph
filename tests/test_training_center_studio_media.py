"""Local studio media tests. All COS operations use a per-test, in-memory bucket."""

import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from services.features.training_center import hls_publish, studio_media
from services.features.training_center.course_cover import cover_object_key, cover_type
from services.features.training_center.course_storage import lesson_key
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.hls_access import hls_prefix, parse_hls_playlist
from services.features.training_center.validate import MAX_DURATION_MS
from services.features.training_center.zgq_outline import COURSE_ID

_KEY = lesson_key(COURSE_ID, "studio.mp4")
_PREFIX = hls_prefix(_KEY)
_PLAYLIST = b'#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="key"\n#EXTINF:1,\nseg00000.ts\n#EXT-X-ENDLIST\n'


@pytest.fixture(name="bucket", autouse=True)
def _bucket(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    objects: dict[str, bytes] = {}

    def put(raw: bytes, key: str, *, content_type: str, **_kwargs: object) -> bool:
        assert content_type == "image/webp"
        objects[key] = raw
        return True

    def upload(path: Path, key: str, **_kwargs: object) -> bool:
        objects[key] = path.read_bytes()
        return True

    def head(key: str) -> dict[str, str] | None:
        return {"ContentLength": str(len(objects[key]))} if key in objects else None

    monkeypatch.setattr(studio_media, "upload_bytes", put)
    monkeypatch.setattr(hls_publish, "upload_file", upload)
    monkeypatch.setattr(hls_publish, "get_object_bytes", lambda key, **_kwargs: objects.get(key))
    monkeypatch.setattr(hls_publish, "head_object", head)
    return objects


@pytest.fixture(name="ffmpeg")
def _ffmpeg() -> Path:
    binary = hls_publish.ffmpeg_bin()
    if not binary:
        pytest.skip("Requires FFmpeg or imageio-ffmpeg")
    return binary


def _sample(ffmpeg: Path, source: Path, *, video: bool = True, audio: bool = True) -> None:
    command = [str(ffmpeg), "-nostdin", "-v", "error"]
    if video:
        command.extend(["-f", "lavfi", "-i", "color=c=blue:size=160x90:rate=10"])
    if audio:
        command.extend(["-f", "lavfi", "-i", "sine=frequency=440"])
    command.extend(["-t", "10.4", "-c:v", "mpeg4", "-c:a", "aac", str(source)])
    subprocess.run(command, check=True, timeout=30)


def _transport(encrypted: bytes, key: bytes, sequence: int) -> bytes:
    decryptor = Cipher(algorithms.AES(key), modes.CBC(sequence.to_bytes(16, "big"))).decryptor()
    unpadder = padding.PKCS7(128).unpadder()
    data = unpadder.update(decryptor.update(encrypted) + decryptor.finalize()) + unpadder.finalize()
    assert data.startswith(b"\x47") and len(data) % 188 == 0
    return data


def _elementary_stream(transport: bytes, stream_id: int) -> bytes:
    """Extract the encoder's PES payloads; imageio's Linux FFmpeg 7.0.2 crashes demuxing even its own TS."""
    data = bytearray()
    target = None
    for start in range(0, len(transport), 188):
        packet = transport[start : start + 188]
        assert packet[0] == 0x47
        if not packet[3] & 0x10:
            continue
        pid = int.from_bytes(packet[1:3], "big") & 0x1FFF
        offset = 5 + packet[4] if packet[3] & 0x20 else 4
        payload = packet[offset:]
        if packet[1] & 0x40:
            if not payload.startswith(b"\x00\x00\x01" + bytes([stream_id])):
                continue
            target = pid
            payload = payload[9 + payload[8] :]
        if pid == target:
            data.extend(payload)
    assert data
    return bytes(data)


def test_studio_video_end_to_end(ffmpeg: Path, tmp_path: Path, bucket: dict[str, bytes]) -> None:
    """A non-H.264 source produces H.264/AAC, sequence-encrypted segments and a private WebP."""
    source = tmp_path / "original.mp4"
    _sample(ffmpeg, source)
    duration_ms, thumbnail = studio_media.prepare_media(source, _KEY)
    assert duration_ms == 10_400
    assert cover_type(bucket[thumbnail]) == "image/webp"
    assert cover_object_key(COURSE_ID, bucket[thumbnail]) == thumbnail
    assert source.is_file() and _KEY not in bucket
    assert list(bucket)[-1] == f"{_PREFIX}index.m3u8"
    playlist = parse_hls_playlist(bucket[f"{_PREFIX}index.m3u8"].decode())
    assert playlist and playlist.starts == {"seg00000.ts": 0, "seg00001.ts": 10_000}
    key = bucket[f"{_PREFIX}enc.key"]
    stream = b"".join(_transport(bucket[_PREFIX + name], key, i) for i, name in enumerate(playlist.starts))
    for stream_id, codec in ((0xE0, "h264"), (0xC0, "aac")):
        subprocess.run(
            [str(ffmpeg), "-nostdin", "-v", "error", "-xerror", "-f", codec, "-i", "pipe:0", "-f", "null", "-"],
            input=_elementary_stream(stream, stream_id),
            check=True,
            timeout=30,
        )


@pytest.mark.parametrize("missing", ["audio", "video", "duration_match"])
def test_rejects_incomplete_media(ffmpeg: Path, tmp_path: Path, bucket: dict[str, bytes], missing: str) -> None:
    """A movie header alone is insufficient; the actual audio, video and timeline must exist."""
    source = tmp_path / "invalid.mp4"
    _sample(ffmpeg, source, video=missing != "video", audio=missing != "audio")
    if missing == "duration_match":
        data = bytearray(source.read_bytes())
        offset = data.index(b"mvhd") + 20
        data[offset : offset + 4] = (1000).to_bytes(4, "big")
        source.write_bytes(data)
    with pytest.raises(TrainingCenterError, match="media_failed"):
        studio_media.prepare_media(source, _KEY)
    assert not bucket


def _movie(duration: int) -> bytes:
    header = b"\x01" + bytes(19) + (1000).to_bytes(4, "big") + duration.to_bytes(8, "big")
    return (48).to_bytes(4, "big") + b"moov" + (40).to_bytes(4, "big") + b"mvhd" + header


def test_rejects_invalid_sources_before_decoding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Malformed boxes, overlong movies and unscoped COS paths never reach FFmpeg."""
    source = tmp_path / "sample.mp4"
    decoder = Mock()
    monkeypatch.setattr(studio_media, "ffmpeg_bin", decoder)
    for data in (
        b"#EXTM3U\nhttps://example.org",
        b"\0\0\0\0mdat" + _movie(500),
        _movie(0),
        _movie(MAX_DURATION_MS + 1),
    ):
        source.write_bytes(data)
        with pytest.raises(TrainingCenterError, match="media_failed"):
            studio_media.prepare_media(source, _KEY)
    source.write_bytes(_movie(MAX_DURATION_MS))
    assert studio_media.video_duration_ms(source) == MAX_DURATION_MS
    with pytest.raises(TrainingCenterError, match="media_failed"):
        studio_media.prepare_media(source, "shared/training-center/lessons/not-scoped.mp4")
    decoder.assert_not_called()


def test_verify_reads_live_learner_assets(bucket: dict[str, bytes]) -> None:
    """Never accept invalid keys, truncated playlists, missing segments or stale verification results."""
    assert not studio_media.verify_hls("unscoped.mp4")
    assert not studio_media.verify_hls(_KEY)
    bucket[f"{_PREFIX}index.m3u8"] = _PLAYLIST
    bucket[f"{_PREFIX}enc.key"] = bytes(16)
    assert not studio_media.verify_hls(_KEY)
    bucket[f"{_PREFIX}seg00000.ts"] = bytes(32)
    assert studio_media.verify_hls(_KEY)
    bucket[f"{_PREFIX}enc.key"] = bytes(15)
    assert not studio_media.verify_hls(_KEY)
    bucket[f"{_PREFIX}enc.key"] = bytes(16)
    bucket[f"{_PREFIX}index.m3u8"] = _PLAYLIST + b"\xff"
    assert not studio_media.verify_hls(_KEY)


def test_failed_segment_upload_withholds_playlist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not publish the playback entry point if a COS upload failed."""
    (tmp_path / "enc.key").write_bytes(bytes(16))
    (tmp_path / "seg00000.ts").write_bytes(bytes(32))
    (tmp_path / "index.m3u8").write_bytes(_PLAYLIST)
    upload = Mock(side_effect=[True, False])
    monkeypatch.setattr(hls_publish, "upload_file", upload)
    assert not hls_publish.upload_hls(tmp_path, _KEY)
    assert [call.args[1] for call in upload.call_args_list] == [f"{_PREFIX}enc.key", f"{_PREFIX}seg00000.ts"]
