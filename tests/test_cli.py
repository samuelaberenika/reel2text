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
    video_cmd,
)
from reel2text.inbox import canonical_key, find_urls

IG = "https://www.instagram.com/reel/DMm0wR1Nyff/"
TT = "https://www.tiktok.com/@someone/video/7123456789012345678"
XX = "https://x.com/someone/status/1800000000000000000"
XS = "https://twitter.com/i/status/1800000000000000001"


def test_platform_from_extractor():
    assert platform_of({"extractor_key": "Instagram"}, "") == "instagram"
    assert platform_of({"extractor_key": "TikTok"}, "") == "tiktok"
    assert platform_of({"extractor_key": "Twitter"}, "") == "x"
    assert platform_of({"extractor_key": "Youtube"}, "") == "video"


def test_platform_from_host_when_extractor_missing():
    assert platform_of({}, IG) == "instagram"
    assert platform_of({}, TT) == "tiktok"
    assert platform_of({}, XX) == "x"
    assert platform_of({}, XS) == "x"


def test_slug_carries_the_platform_prefix():
    assert slug({"id": "DMm0wR1Nyff"}, IG) == "instagram-DMm0wR1Nyff"
    assert slug({"id": "7123456789012345678"}, TT) == "tiktok-7123456789012345678"
    assert slug({"id": "1800000000000000000"}, XX) == "x-1800000000000000000"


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
        "for ext in ('mp4', 'mp3'):\n"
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


def test_download_media_audio_only(tmp_path, stub_ytdlp):
    files = download_media(TT, tmp_path / "out", "tiktok-1", stub_ytdlp, None,
                           want_video=False, want_audio=True)
    assert list(files) == ["audio"]


def test_inbox_accepts_x_links():
    assert find_urls(f"look at this {XX} cool") == [XX]
    assert find_urls(XS) == [XS]
    assert canonical_key(XX) == "x:1800000000000000000"
    assert canonical_key(XS) == "x:1800000000000000001"
