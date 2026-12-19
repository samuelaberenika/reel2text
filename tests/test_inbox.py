"""Unit tests for the inbox helpers. No network, no credentials."""

import hashlib
import hmac

from reel2text.inbox import (
    MAX_CHARS,
    SUMMARY_OFFER,
    _load_ledger,
    canonical_key,
    chunk_text,
    compose_replies,
    delete_user_data,
    find_urls,
    find_urls_in_message,
    is_deletion_request,
    is_summary_request,
    last_transcript,
    record_use,
    to_paragraphs,
    verify_signature,
)


def test_transcript_is_one_message_and_offer_follows():
    """The real bug: a 959-character transcript arrived as two messages."""
    body = ("This is a sentence. " * 48).strip()
    msgs = compose_replies([{"quality": "ok", "text": body}])
    assert msgs[-1] == SUMMARY_OFFER, "the offer must be its own final message"
    transcript = msgs[:-1]
    assert len(transcript) == 1, f"expected one transcript message, got {len(transcript)}"
    assert "\n\n" in transcript[0], "long text should break into paragraphs, not messages"
    assert all(len(m) <= MAX_CHARS for m in msgs)


def test_nothing_sent_exceeds_the_api_cap():
    for body in ("a" * 962, "Sentence. " * 200, "a" * 4000):
        for msg in compose_replies([{"quality": "ok", "text": body}]):
            assert len(msg) <= MAX_CHARS


def test_long_transcript_splits_but_offer_stays_its_own_message():
    msgs = compose_replies([{"quality": "ok", "text": "Sentence. " * 200}])
    assert len(msgs) >= 3, "several transcript chunks, then the offer"
    assert msgs[-1] == SUMMARY_OFFER
    assert all(len(m) <= MAX_CHARS for m in msgs)


def test_no_offer_when_nothing_was_transcribed():
    msgs = compose_replies([{"quality": "no_speech"}])
    assert len(msgs) == 1
    assert "summary" not in msgs[0].lower()


def test_polished_body_is_preferred_over_raw():
    msgs = compose_replies([{"quality": "ok", "text": "raw words", "polished": "Clean words."}])
    assert msgs[0].startswith("Clean words.")


def test_same_reel_under_two_urls_counts_once():
    """The duplicate: text carries /reel/X, the attachment carries /share/reel/X."""
    msg = {
        "text": "look https://www.instagram.com/reel/ABC123/",
        "attachments": [
            {"type": "share", "payload": {"url": "https://www.instagram.com/share/reel/ABC123/"}}
        ],
    }
    assert find_urls_in_message(msg) == ["https://www.instagram.com/reel/ABC123"]


def test_two_genuinely_different_reels_are_both_kept():
    msg = {"text": "https://www.instagram.com/reel/AAA/ and https://www.instagram.com/reel/BBB/"}
    assert len(find_urls_in_message(msg)) == 2


def test_canonical_key_sees_through_url_form():
    assert canonical_key("https://www.instagram.com/reel/ABC/") == canonical_key(
        "https://www.instagram.com/share/reel/ABC/"
    )
    assert canonical_key("https://www.instagram.com/p/XYZ/") == "ig:xyz"
    assert canonical_key("https://www.tiktok.com/@u/video/7568") == "tt:7568"
    assert canonical_key("https://vm.tiktok.com/ZSabc/") == "tt:zsabc"


def test_to_paragraphs_groups_sentences():
    out = to_paragraphs("One. Two. Three. Four. Five. Six. Seven.")
    assert out.startswith("One. Two. Three.")
    assert out.count("\n\n") == 2


def test_to_paragraphs_leaves_existing_breaks_alone():
    already = "First para.\n\nSecond para."
    assert to_paragraphs(already) == already


def test_summary_request_detection():
    assert is_summary_request("summary")
    assert is_summary_request("Summarise please")
    assert is_summary_request("  TL;DR  ")
    assert not is_summary_request("")
    assert not is_summary_request(None)
    assert not is_summary_request("https://www.instagram.com/reel/ABC/")
    # A long message that merely mentions the word is not a request.
    assert not is_summary_request("here is a summary of what I think " + "x" * 60)


def test_last_transcript_reads_the_ledger(tmp_path):
    (tmp_path / "tiktok-123.md").write_text("hello there")
    record_use(str(tmp_path), "USER1", ["tiktok-123"])
    assert last_transcript(str(tmp_path), "USER1") == ("tiktok-123", "hello there")


def test_last_transcript_prefers_cleaned_markdown(tmp_path):
    (tmp_path / "instagram-9.md").write_text("cleaned")
    (tmp_path / "instagram-9.txt").write_text("raw")
    record_use(str(tmp_path), "USER2", ["instagram-9"])
    assert last_transcript(str(tmp_path), "USER2") == ("instagram-9", "cleaned")


def test_last_transcript_is_none_without_history(tmp_path):
    assert last_transcript(str(tmp_path), "NOBODY") is None


def test_shared_reel_attachment_is_found():
    """Sharing a Reel sends an attachment with no text — the common case."""
    msg = {
        "text": "",
        "attachments": [
            {"type": "share", "payload": {"url": "https://www.instagram.com/reel/ABC123/"}}
        ],
    }
    assert find_urls_in_message(msg) == ["https://www.instagram.com/reel/ABC123"]


def test_attachment_and_text_do_not_produce_duplicates():
    msg = {
        "text": "check this https://www.instagram.com/reel/ABC123/",
        "attachments": [
            {"type": "share", "payload": {"url": "https://www.instagram.com/reel/ABC123/"}}
        ],
    }
    assert find_urls_in_message(msg) == ["https://www.instagram.com/reel/ABC123"]


def test_tiktok_short_links_are_found():
    """vt. is what TikTok's share button actually produces."""
    msg = {"text": "https://vt.tiktok.com/ZSABCdef/"}
    assert find_urls_in_message(msg) == ["https://vt.tiktok.com/ZSABCdef"]


def test_instagram_share_sheet_link_is_found():
    msg = {"text": "https://www.instagram.com/share/reel/BAFxyz123/"}
    assert find_urls_in_message(msg) == ["https://www.instagram.com/share/reel/BAFxyz123"]


def test_message_with_no_links_anywhere():
    assert find_urls_in_message({"text": "hey", "attachments": []}) == []
    assert find_urls_in_message({"text": "", "attachments": [{"type": "like"}]}) == []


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
