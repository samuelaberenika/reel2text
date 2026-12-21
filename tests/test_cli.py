"""Unit tests for the CLI helpers: platform detection and the download commands.

No network. The download test uses a stub `yt-dlp` that writes the files yt-dlp would.
"""

from pathlib import Path

import pytest

from reel2text.cli import (
    audio_cmd,
    download_media,
    platform_of,
    slug,
    thumbnail_cmd,
    video_cmd,
)
from reel2text.inbox import canonical_key, find_urls

IG = "https://www.instagram.com/reel/DMm0wR1Nyff/"
TT = "https://www.tiktok.com/@someone/video/7123456789012345678"
XX = "https://x.com/someone/status/1800000000000000000"
XS = "https://twitter.com/i/status/1800000000000000001"
YW = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
YS = "https://www.youtube.com/shorts/dQw4w9WgXcQ"
YL = "https://www.youtube.com/live/dQw4w9WgXcQ"
YB = "https://youtu.be/jNQXAC9IVRw"


def test_platform_from_extractor():
    assert platform_of({"extractor_key": "Instagram"}, "") == "instagram"
    assert platform_of({"extractor_key": "TikTok"}, "") == "tiktok"
    assert platform_of({"extractor_key": "Twitter"}, "") == "x"
    assert platform_of({"extractor_key": "Youtube"}, "") == "youtube"
    assert platform_of({"extractor_key": "YoutubeShorts"}, "") == "youtube"


def test_platform_from_host_when_extractor_missing():
    assert platform_of({}, IG) == "instagram"
    assert platform_of({}, TT) == "tiktok"
    assert platform_of({}, XX) == "x"
    assert platform_of({}, XS) == "x"
    assert platform_of({}, YW) == "youtube"
    assert platform_of({}, YS) == "youtube"
    assert platform_of({}, YB) == "youtube"


def test_slug_carries_the_platform_prefix():
    assert slug({"id": "DMm0wR1Nyff"}, IG) == "instagram-DMm0wR1Nyff"
    assert slug({"id": "7123456789012345678"}, TT) == "tiktok-7123456789012345678"
    assert slug({"id": "1800000000000000000"}, XX) == "x-1800000000000000000"
    assert slug({"id": "jNQXAC9IVRw"}, YW) == "youtube-jNQXAC9IVRw"


def test_video_command_gets_the_best_mp4():
    cmd = video_cmd("yt-dlp", XX, "/out/x-1", None)
    assert cmd[0] == "yt-dlp" and cmd[-1] == XX
    assert "--no-playlist" in cmd
    assert "--merge-output-format" in cmd and "mp4" in cmd
    assert cmd[cmd.index("-o") + 1] == "/out/x-1.%(ext)s"


def test_audio_command_extracts_an_mp3():
    cmd = audio_cmd("yt-dlp", TT, "/out/tiktok-1", None)
    assert "-x" in cmd
    assert cmd[cmd.index("--audio-format") + 1] == "mp3"
    assert "-f" in cmd and cmd[cmd.index("-f") + 1] == "bestaudio/best"


def test_thumbnail_command_only_fetches_the_cover_image():
    cmd = thumbnail_cmd("yt-dlp", YW, "/out/youtube-1", None)
    assert "--skip-download" in cmd
    assert "--write-thumbnail" in cmd
    assert cmd[cmd.index("--convert-thumbnails") + 1] == "jpg"
    assert cmd[-1] == YW


def test_cookies_are_only_added_when_asked_for():
    assert "--cookies-from-browser" not in video_cmd("yt-dlp", XX, "/out/x", None)
    cmd = video_cmd("yt-dlp", XX, "/out/x", "chrome")
    assert cmd[cmd.index("--cookies-from-browser") + 1] == "chrome"


@pytest.fixture
def stub_ytdlp(tmp_path):
    stub = tmp_path / "yt-dlp"
    stub.write_text(
        "#!/usr/bin/env python3\n"
        "import sys, pathlib\n"
        "a = sys.argv[1:]\n"
        "out = a[a.index('-o') + 1]\n"
        "for ext in ('mp4', 'mp3', 'jpg'):\n"
        "    pathlib.Path(out.replace('%(ext)s', ext)).write_bytes(b'x' * 10)\n"
    )
    stub.chmod(0o755)
    return str(stub)


def test_download_media_writes_video_and_audio(tmp_path, stub_ytdlp):
    out = tmp_path / "out"
    files = download_media(XX, out, "x-1", stub_ytdlp, None, want_video=True, want_audio=True)
    assert set(files) == {"video", "audio"}
    assert files["video"].endswith("x-1.mp4") and files["audio"].endswith("x-1.mp3")
    assert all(Path(f).is_file() for f in files.values())


def test_download_media_thumbnail_only(tmp_path, stub_ytdlp):
    files = download_media(YW, tmp_path / "out", "youtube-1", stub_ytdlp, None,
                           want_thumbnail=True)
    assert list(files) == ["thumbnail"]
    assert files["thumbnail"].endswith("youtube-1.jpg")


def test_download_media_audio_only(tmp_path, stub_ytdlp):
    files = download_media(TT, tmp_path / "out", "tiktok-1", stub_ytdlp, None,
                           want_video=False, want_audio=True)
    assert list(files) == ["audio"]


def test_inbox_accepts_youtube_links():
    for url in (YW, YS, YL, YB,
                "https://youtube.com/watch?v=jNQXAC9IVRw&t=12s",
                "https://music.youtube.com/watch?v=jNQXAC9IVRw"):
        assert find_urls(url), f"no url found in {url}"
    # canonical_key lowercases the URL, so the key is lowercase (dedupe only)
    assert canonical_key(YW) == "yt:jnqxac9ivrw"
    assert canonical_key(YS) == "yt:dqw4w9wgxcq"
    assert canonical_key(YB) == "yt:jnqxac9ivrw"
    assert canonical_key(YW) == canonical_key(YB), "same video, two forms, one key"


def test_inbox_accepts_x_links():
    assert find_urls(f"look at this {XX} cool") == [XX]
    assert find_urls(XS) == [XS]
    assert canonical_key(XX) == "x:1800000000000000000"
    assert canonical_key(XS) == "x:1800000000000000001"
