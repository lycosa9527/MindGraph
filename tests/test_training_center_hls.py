"""HLS playlist rewrite and the two-minute forward window."""

import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.db.publish_training_qualities import encode_renditions
from services.features.training_center import hls_access
from services.features.training_center.credit import WatchClock
from services.features.training_center.hls_access import (
    parse_hls_playlist,
    segment_allowed,
    segment_name_ok,
    within_forward_window,
)
from services.features.training_center.zgq_outline import SECTIONS

_PLAYLIST = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-KEY:METHOD=AES-128,URI="https://evil.example/key",IV=0x10
#EXTINF:10.0,
seg00000.ts
#EXTINF:9.5,
folder/seg00001.ts
#EXT-X-ENDLIST
"""


def test_playlist_points_the_key_at_this_server_and_times_segments() -> None:
    """A foreign key URL is replaced. Segment start times follow EXTINF."""
    parsed = parse_hls_playlist(_PLAYLIST)
    assert parsed is not None
    assert 'URI="key"' in parsed.text
    assert "evil.example" not in parsed.text
    assert parsed.starts["seg00000.ts"] == 0
    assert parsed.starts["seg00001.ts"] == 10_000
    assert parse_hls_playlist("#EXTM3U\n#EXTINF:10.0,\nhttps://evil.example/a.ts\n") is None
    assert parse_hls_playlist("#EXTM3U\n#EXTINF:10.0,\nseg00000.ts\n") is None
    plain = '#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="key"\n#EXTINF:10.0,\nseg00000.ts\n'
    parsed_plain = parse_hls_playlist(plain)
    assert parsed_plain is not None
    assert 'URI="key"' in parsed_plain.text


def test_forward_window_is_two_minutes_past_the_watched_position() -> None:
    """The segment that starts just inside two minutes is served. The one after is not."""
    assert within_forward_window(120_000, 0)
    assert not within_forward_window(160_000, 0)
    assert within_forward_window(200_000, 80_000)
    assert not segment_name_ok("../enc.key")
    assert not segment_name_ok("index.m3u8")
    assert segment_name_ok("seg00012.ts")


def test_playlist_requires_an_unambiguous_local_timeline() -> None:
    """Each named segment has one duration; only supported media directives are forwarded."""
    assert parse_hls_playlist(_PLAYLIST.replace("seg00001.ts", "seg00000.ts")) is None
    assert parse_hls_playlist(_PLAYLIST.replace("#EXT-X-ENDLIST", "#EXTINF:4,")) is None
    assert parse_hls_playlist(_PLAYLIST.replace("#EXT-X-VERSION:3", "#EXT-X-STREAM-INF:BANDWIDTH=100")) is None
    assert parse_hls_playlist(_PLAYLIST.replace("#EXTINF:10.0,", "#EXTINF:0,")) is None


def test_playlist_cache_is_per_lesson() -> None:
    """Alternating viewers use independent cached indexes without sharing timings."""
    first, second = (hls_access.hls_prefix(item.object_key) for item in SECTIONS[:2])
    responses = [_PLAYLIST.encode(), _PLAYLIST.replace("10.0,", "5.0,").encode()]
    with patch.object(hls_access, "get_object_bytes", side_effect=responses) as read:
        one = hls_access.load_hls_playlist(first)
        two = hls_access.load_hls_playlist(second)
        assert one and two and one.starts["seg00001.ts"] == 10_000 and two.starts["seg00001.ts"] == 5_000
        assert hls_access.load_hls_playlist(first) is one
        assert read.call_count == 2


def test_adaptive_master_and_original_fallback() -> None:
    """Only a published master enables the quality ladder, with strictly local paths."""
    key = SECTIONS[2].object_key
    with (
        patch.object(hls_access, "head_object", side_effect=[None, {"Content-Length": 300}]),
        patch.object(hls_access, "get_object_bytes", return_value=_PLAYLIST.encode()) as read,
    ):
        assert hls_access.playback_playlist("shared/training-center/lessons/quality.mp4") is None
        read.assert_not_called()
        original = hls_access.playback_playlist(key)
        assert original and "#EXTINF" in original
        master = hls_access.playback_playlist(key)
        assert master and master.count("#EXT-X-STREAM-INF") == 3
        for quality in ("480p", "720p", "1080p"):
            assert f"{quality}/index.m3u8" in master
            assert hls_access.playback_playlist(key, quality) == original
            assert read.call_args.args[0] == f"{key[:-4]}/{quality}/index.m3u8"
        with pytest.raises(ValueError):
            hls_access.hls_prefix(key, "other")


def test_offline_rendition_packaging(tmp_path: Path) -> None:
    """Smoke-test aligned encrypted output locally when encoder tooling is installed."""
    ffmpeg = os.environ.get("COURSE_TEST_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg or not shutil.which("openssl"):
        pytest.skip("FFmpeg and OpenSSL required for optional media smoke test")
    source = tmp_path / "sample.mp4"
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=size=1920x1080:rate=25:duration=11",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-shortest",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            str(source),
        ],
        check=True,
        timeout=60,
    )
    encode_renditions(source, tmp_path, Path(ffmpeg))
    for quality in hls_access.RENDITIONS:
        folder = tmp_path / quality
        assert (folder / "enc.key").stat().st_size == 16
        assert (folder / "seg00001.ts").is_file()


def test_coverage_windows_are_local_to_authorized_playback() -> None:
    """Support replay before its seek beat commits, and first-gap resume after ending."""
    ranges = ((0, 300_000), (900_050, 910_000), (1_490_000, 1_500_000))
    clock = WatchClock(319_950, 1_500_000, 1_500_000, None, "", ranges)
    for position in (0, 300_000, 420_000, 900_000, 920_000, 1_490_000):
        assert segment_allowed(position, clock, 1_500_000)
    for position in (-1, 600_000, 1_200_000):
        assert not segment_allowed(position, clock, 1_500_000)
