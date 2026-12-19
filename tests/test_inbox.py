"""Unit tests for the inbox helpers. No network, no credentials."""

import hashlib
import hmac

from reel2text.inbox import (
    _load_ledger,
    chunk_text,
    delete_user_data,
    find_urls,
    is_deletion_request,
    record_use,
    verify_signature,
)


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


# --- deletion, which the published data-deletion page promises ---------------

def test_deletion_phrases_are_recognised():
    for t in ["delete my data", "Delete My Data", "please remove my data now",
              "can you forget me", "DELETE MY INFO"]:
        assert is_deletion_request(t) is True


def test_deletion_does_not_fire_on_a_normal_message():
    for t in ["https://www.instagram.com/reel/ABC/", "hey what's up", "", None,
              "delete this reel from my saved?"]:
        assert is_deletion_request(t) is False


def test_ledger_records_and_deletes(tmp_path):
    out = str(tmp_path)
    for stem in ("instagram-AAA", "instagram-BBB"):
        (tmp_path / f"{stem}.txt").write_text("transcript")
        (tmp_path / f"{stem}.json").write_text("{}")

    record_use(out, "IGSID_1", ["instagram-AAA", "instagram-BBB"])
    record_use(out, "IGSID_2", ["instagram-CCC"])   # never written to disk

    assert (tmp_path / "instagram-AAA.txt").exists()
    removed = delete_user_data(out, "IGSID_1")

    assert removed == 4                            # two stems x two files
    assert not (tmp_path / "instagram-AAA.txt").exists()
    assert not (tmp_path / "instagram-BBB.json").exists()
    assert "IGSID_1" not in _load_ledger(out)
    assert "IGSID_2" in _load_ledger(out)          # only the asker is touched


def test_delete_is_idempotent_and_safe_for_unknown_users(tmp_path):
    out = str(tmp_path)
    assert delete_user_data(out, "NEVER_SEEN") == 0
    record_use(out, "X", ["instagram-ZZZ"])
    assert delete_user_data(out, "X") == 0         # no files existed
    assert delete_user_data(out, "X") == 0
