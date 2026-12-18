"""Unit tests for security guardrails, SSRF protection, AST script validator, and visual diff."""

import tempfile
from pathlib import Path
import pytest

from app.automation.playwright_engine import compute_screenshot_diff, write_solid_png
from app.automation.script_validator import validate_playwright_script
from app.core.scheduler import compute_next_run
from app.core.security import create_token, decode_token, hash_password, sanitize_filename, verify_password
from app.core.url_validator import UnsafeTargetURLError, validate_target_url


def test_password_hashing_and_jwt():
    hashed = hash_password("StrongPass@2026")
    assert hashed != "StrongPass@2026"
    assert verify_password("StrongPass@2026", hashed)
    assert not verify_password("WrongPass", hashed)

    token = create_token(42, "access", {"role": "admin"})
    payload = decode_token(token)
    assert payload["sub"] == "42"
    assert payload["role"] == "admin"
    assert payload["type"] == "access"


def test_ssrf_url_validator_blocks_metadata_and_private_ips():
    with pytest.raises(UnsafeTargetURLError):
        validate_target_url("http://169.254.169.254/latest/meta-data/", allow_localhost=False)

    with pytest.raises(UnsafeTargetURLError):
        validate_target_url("http://metadata.google.internal/computeMetadata/v1/", allow_localhost=False)

    with pytest.raises(UnsafeTargetURLError):
        validate_target_url("http://10.0.0.5/admin", allow_localhost=False)

    with pytest.raises(UnsafeTargetURLError):
        validate_target_url("http://localhost:8000", allow_localhost=False)

    with pytest.raises(UnsafeTargetURLError):
        validate_target_url("file:///etc/passwd", allow_localhost=False)

    assert validate_target_url("https://example.com", allow_localhost=False) == "https://example.com"
    assert validate_target_url("http://127.0.0.1:9999", allow_localhost=True) == "http://127.0.0.1:9999"


def test_playwright_script_validator():
    safe_code = """
from playwright.sync_api import Page, expect
def test_ok(page: Page):
    page.goto("https://example.com")
    expect(page.locator("h1")).to_be_visible()
"""
    ok, _ = validate_playwright_script(safe_code)
    assert ok

    unsafe_os = "import os\nos.system('whoami')"
    ok_os, reason_os = validate_playwright_script(unsafe_os)
    assert not ok_os
    assert "os" in reason_os

    unsafe_eval = "eval('1+1')"
    ok_eval, _ = validate_playwright_script(unsafe_eval)
    assert not ok_eval


def test_screenshot_diff_and_filename_sanitization():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    with tempfile.TemporaryDirectory() as tmp:
        p1 = str(Path(tmp) / "a.png")
        p2 = str(Path(tmp) / "b.png")
        write_solid_png(p1, 64, 64, (10, 20, 30))
        write_solid_png(p2, 64, 64, (10, 20, 30))
        assert compute_screenshot_diff(p1, p2) == 0.0

        write_solid_png(p2, 64, 64, (255, 255, 255))
        assert compute_screenshot_diff(p1, p2) > 5.0


def test_cron_next_run_computation():
    from datetime import datetime, timezone

    base = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)
    next_15m = compute_next_run("*/15 * * * *", base)
    assert int((next_15m - base).total_seconds()) == 900

    next_daily = compute_next_run("0 2 * * *", base)
    assert next_daily.hour == 2
    assert next_daily > base
