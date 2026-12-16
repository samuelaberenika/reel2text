"""Unit tests for the inbox helpers. No network, no credentials."""

import hashlib
import hmac

from reel2text.inbox import chunk_text, find_urls, verify_signature


def test_finds_reel_and_tiktok_links():
    text = "look at https://www.instagram.com/reel/ABC123def/ and https://www.tiktok.com/@user/video/7568143614887382279"
    urls = find_urls(text)
    assert len(urls) == 2
    assert "instagram.com/reel/DDm" not in urls
    assert urls[0].startswith("https://www.instagram.com/reel/")
    assert urls[1].startswith("https://www.tiktok.com/")


def test_ignores_text_without_links():
    assert find_urls("hey what's up") == []
    assert find_urls("") == []
    assert find_urls(None) == []


def test_dedupes_repeated_links():
    url = "https://www.instagram.com/reel/DUPE/"
    # The resolver normalises away the trailing slash.
    assert find_urls(f"{url} and again {url}") == ["https://www.instagram.com/reel/DUPE"]


def test_strips_trailing_punctuation():
    urls = find_urls("watch this https://www.instagram.com/reel/TRAIL/, it's good")
    assert urls == ["https://www.instagram.com/reel/TRAIL"]


def test_short_tiktok_share_links():
    assert find_urls("https://vm.tiktok.com/ZMabc123/") != []


def test_chunk_text_respects_limit():
    body = ("This is a sentence. " * 200).strip()
    chunks = chunk_text(body, 950)
    assert all(len(c) <= 950 for c in chunks)
    assert len(chunks) > 1


def test_chunk_text_short_input_is_single_chunk():
    assert chunk_text("short one.", 950) == ["short one."]


def test_chunk_text_splits_an_unbreakable_run():
    body = "x" * 2500
    chunks = chunk_text(body, 950)
    assert all(len(c) <= 950 for c in chunks)
    assert "".join(chunks) == body


def test_signature_roundtrip():
    secret, body = "s3cret", b'{"hello":"world"}'
    good = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_signature(secret, body, good) is True


def test_signature_rejects_tampering():
    secret, body = "s3cret", b'{"hello":"world"}'
    forged = "sha256=" + hmac.new(b"wrong", body, hashlib.sha256).hexdigest()
    assert verify_signature(secret, body, forged) is False
    assert verify_signature(secret, body, None) is False
    assert verify_signature(secret, body, "md5=abc") is False


def test_signature_open_when_no_secret_configured():
    assert verify_signature("", b"anything", None) is True
