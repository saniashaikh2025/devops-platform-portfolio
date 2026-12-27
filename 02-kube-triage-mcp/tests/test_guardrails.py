import pytest

from triage.guardrails import MASK, MAX_LOG_CHARS, redact, safe_log


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("DB_PASSWORD=hunter2 retrying", "hunter2"),
        ('{"api_key": "abc 123", "user": "sam"}', "abc 123"),
        ("connecting to postgres://app:s3cr3t@db:5432/shop", "s3cr3t"),
        ("Authorization: Bearer abcdef123456", "abcdef123456"),
        ("using AKIAIOSFODNN7EXAMPLE", "AKIAIOSFODNN7EXAMPLE"),
        ("got eyJhbGciOiJI.eyJzdWIiOiIx.sig", "eyJzdWIiOiIx"),
        ("-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----", "MIIabc"),
        ("-----BEGIN PRIVATE KEY-----\nMIIabc", "MIIabc"),
    ],
)
def test_secrets_are_masked(text, secret):
    assert secret not in redact(text)
    assert MASK in redact(text)


def test_useful_text_survives():
    line = "postgres://db:5432/shop refused the connection after 3 retries"
    assert redact(line) == line
    assert "sam" in redact('{"api_key": "abc", "user": "sam"}')


def test_a_cut_never_exposes_half_a_secret():
    secret = "x" * 50
    log = f"password={secret}\n" + "a" * (MAX_LOG_CHARS - 20)
    assert "x" not in safe_log(log)


def test_long_logs_keep_the_newest_part():
    log = safe_log("old\n" + "a" * MAX_LOG_CHARS + "\nnewest")
    assert log.endswith("newest") and "old\n" not in log
