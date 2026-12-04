"""Course media pack URL collection."""

from services.features.training.courses.media_pack import collect_media_urls


def test_collect_media_urls_puts_the_current_slide_first() -> None:
    """Slides, voice, pictures, and mascots are listed once, current slide first."""
    steps = [
        {
            "asset_url": "/api/training/assets/courses/a/slides/1.png",
            "voice_url": "https://example.test/nope.mp3",
            "overlays": [{"role": "01-look-here"}],
        },
        {
            "type": "video",
            "asset_url": "/api/training/assets/courses/a/videos/2.mp4",
            "music_url": "/api/training/assets/courses/a/music/3.mp3",
            "background": {"image_url": "/api/training/assets/courses/a/media/4.png"},
            "overlays": [
                {"src": "/api/training/assets/courses/a/mascot/5.webp"},
                {"src": "/api/training/assets/courses/a/mascot/5.webp"},
            ],
        },
    ]
    urls = collect_media_urls(steps, first=1)
    assert urls[0] == "/api/training/assets/courses/a/videos/2.mp4"
    assert "/api/training/assets/courses/a/slides/1.png" in urls
    assert "/api/training/assets/roles/01-look-here.webp" in urls
    assert "https://example.test/nope.mp3" not in urls
    assert urls.count("/api/training/assets/courses/a/mascot/5.webp") == 1
