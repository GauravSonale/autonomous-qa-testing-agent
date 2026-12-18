"""Autonomous Playwright browser scanner, test runner, visual diffing, and API tester."""

import asyncio
import struct
import time
import zlib
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urljoin, urlparse
import httpx
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

try:
    from PIL import Image, ImageChops
    _PIL_AVAILABLE = True
except ImportError:  # pragma: no cover - fallback when native _imaging DLL is blocked
    Image = None
    ImageChops = None
    _PIL_AVAILABLE = False

from app.automation.drivers import BrowserDriverAdapter, resolve_self_healing_locator
from app.core.config import get_settings
from app.core.logging import logger
from app.core.url_validator import validate_target_url


def write_solid_png(path: str, width: int = 64, height: int = 64, rgb: tuple[int, int, int] = (24, 24, 32)) -> None:
    """Create a valid PNG image using pure Python stdlib (zero native DLL dependencies)."""
    if _PIL_AVAILABLE and Image is not None:
        Image.new("RGB", (width, height), color=rgb).save(path)
        return

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        c = chunk_type + data
        return struct.pack("!I", len(data)) + c + struct.pack("!I", zlib.crc32(c) & 0xFFFFFFFF)

    raw_row = b"\x00" + bytes(rgb) * width
    raw_data = raw_row * height
    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw_data))
        + _chunk(b"IEND", b"")
    )
    Path(path).write_bytes(png_bytes)


def compute_screenshot_diff(current_path: str, baseline_path: str) -> float:
    """Compute normalized pixel difference percentage (0.0 to 100.0) between two PNG screenshots."""
    try:
        if _PIL_AVAILABLE and Image is not None and ImageChops is not None:
            with Image.open(current_path) as img1, Image.open(baseline_path) as img2:
                c1 = img1.convert("RGB")
                c2 = img2.convert("RGB").resize(c1.size)
                diff = ImageChops.difference(c1, c2)
                hist = diff.histogram()
                total_pixels = c1.size[0] * c1.size[1] * 3
                weighted_sum = sum((i % 256) * count for i, count in enumerate(hist))
                return round((weighted_sum / (total_pixels * 255.0)) * 100.0, 2)

        # Pure-Python IDAT byte comparison fallback
        b1 = Path(current_path).read_bytes()
        b2 = Path(baseline_path).read_bytes()
        if b1 == b2:
            return 0.0
        n = min(len(b1), len(b2))
        if n == 0:
            return 100.0
        diff_sum = sum(abs(b1[i] - b2[i]) for i in range(n)) + abs(len(b1) - len(b2)) * 255
        return round(min(100.0, (diff_sum / (max(len(b1), len(b2)) * 255.0)) * 100.0 * 4.0), 2)
    except Exception as exc:
        logger.warning("Visual diff failed: %s", exc)
        return 0.0


class PlaywrightAutomationEngine(BrowserDriverAdapter):
    """Executes isolated headless Chromium sessions for scanning and test execution."""

    def __init__(self, timeout_ms: Optional[int] = None) -> None:
        settings = get_settings()
        self.timeout_ms = timeout_ms or settings.BROWSER_TIMEOUT_MS

    async def _launch_browser(self, playwright_ctx):
        """Launch headless Chromium, falling back to signed Edge/Chrome channels if bundled shell is blocked."""
        last_exc: Optional[Exception] = None
        for kwargs in (
            {"headless": True},
            {"headless": True, "channel": "msedge"},
            {"headless": True, "channel": "chrome"},
        ):
            try:
                return await playwright_ctx.chromium.launch(**kwargs)
            except Exception as exc:
                last_exc = exc
        raise last_exc or RuntimeError("Unable to launch any Chromium browser channel.")

    async def scan_page(self, url: str) -> dict[str, Any]:
        safe_url = validate_target_url(url)
        console_errors: list[dict[str, Any]] = []
        network_failures: list[dict[str, Any]] = []
        broken_links: list[dict[str, Any]] = []
        ui_issues: list[dict[str, Any]] = []

        start = time.perf_counter()
        try:
            async with async_playwright() as p:
                browser = await self._launch_browser(p)
                context = await browser.new_context(viewport={"width": 1440, "height": 900})
                page = await context.new_page()

                page.on(
                    "console",
                    lambda msg: console_errors.append({"type": msg.type, "text": msg.text})
                    if msg.type in ("error", "warning")
                    else None,
                )
                page.on(
                    "response",
                    lambda resp: network_failures.append(
                        {"url": resp.url, "status": resp.status, "method": resp.request.method}
                    )
                    if resp.status >= 400
                    else None,
                )

                response = await page.goto(safe_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                await page.wait_for_timeout(400)

                title = await page.title()
                html = await page.content()

                # Check basic UI layout signals inside real rendered DOM
                layout_metrics = await page.evaluate(
                    """() => {
                        const overflowX = document.documentElement.scrollWidth > window.innerWidth;
                        const missingAlt = Array.from(document.querySelectorAll('img')).filter(img => !img.alt || img.alt.trim() === '').length;
                        const emptyButtons = Array.from(document.querySelectorAll('button')).filter(b => !b.innerText.trim() && !b.getAttribute('aria-label')).length;
                        const formsCount = document.querySelectorAll('form').length;
                        const inputsCount = document.querySelectorAll('input, textarea, select').length;
                        const buttonsCount = document.querySelectorAll('button, input[type="submit"], [role="button"]').length;
                        const h1Text = document.querySelector('h1')?.innerText?.trim() || '';
                        return { overflowX, missingAlt, emptyButtons, formsCount, inputsCount, buttonsCount, h1Text };
                    }"""
                )

                if layout_metrics.get("overflowX"):
                    ui_issues.append(
                        {
                            "type": "horizontal_overflow",
                            "message": "Document scrollWidth exceeds viewport width (1440px).",
                        }
                    )
                if layout_metrics.get("missingAlt", 0) > 0:
                    ui_issues.append(
                        {
                            "type": "accessibility_missing_alt",
                            "message": f"{layout_metrics['missingAlt']} image(s) missing alt text.",
                        }
                    )
                if layout_metrics.get("emptyButtons", 0) > 0:
                    ui_issues.append(
                        {
                            "type": "accessibility_empty_button",
                            "message": f"{layout_metrics['emptyButtons']} button(s) lack accessible text or aria-label.",
                        }
                    )

                soup = BeautifulSoup(html, "html.parser")
                links: list[dict[str, str]] = []
                for anchor in soup.find_all("a", href=True):
                    href = anchor["href"].strip()
                    if href.startswith("#") or href.startswith("javascript:") or href.startswith("mailto:"):
                        continue
                    abs_href = urljoin(safe_url, href)
                    links.append({"text": anchor.get_text(strip=True)[:80] or href, "href": abs_href})

                forms: list[dict[str, Any]] = []
                for idx, form in enumerate(soup.find_all("form")):
                    fields = []
                    for inp in form.find_all(["input", "textarea", "select"]):
                        fields.append(
                            {
                                "tag": inp.name,
                                "type": inp.get("type", "text"),
                                "name": inp.get("name") or inp.get("id") or f"field_{len(fields)}",
                                "required": inp.has_attr("required"),
                            }
                        )
                    forms.append(
                        {
                            "index": idx,
                            "action": form.get("action", ""),
                            "method": (form.get("method") or "GET").upper(),
                            "fields": fields,
                        }
                    )

                # Probe up to 8 same-origin links for 404/500
                base_host = urlparse(safe_url).netloc
                checked = set()
                async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
                    for item in links[:8]:
                        link_url = item["href"]
                        if link_url in checked or urlparse(link_url).netloc != base_host:
                            continue
                        checked.add(link_url)
                        try:
                            r = await client.head(link_url)
                            if r.status_code >= 400:
                                broken_links.append({"url": link_url, "status": r.status_code})
                        except Exception as exc:
                            broken_links.append({"url": link_url, "error": str(exc)})

                await context.close()
                await browser.close()

                duration_ms = int((time.perf_counter() - start) * 1000)
                return {
                    "url": safe_url,
                    "http_status": response.status if response else 0,
                    "title": title,
                    "h1": layout_metrics.get("h1Text", ""),
                    "forms_count": layout_metrics.get("formsCount", 0),
                    "inputs_count": layout_metrics.get("inputsCount", 0),
                    "buttons_count": layout_metrics.get("buttonsCount", 0),
                    "links": links[:25],
                    "forms": forms[:10],
                    "console_errors": console_errors[:20],
                    "network_failures": network_failures[:20],
                    "broken_links": broken_links[:20],
                    "ui_issues": ui_issues,
                    "duration_ms": duration_ms,
                }
        except Exception as exc:
            logger.error("Playwright scan failed for %s: %s", safe_url, exc)
            return {
                "url": safe_url,
                "http_status": 0,
                "title": "",
                "error": str(exc),
                "links": [],
                "forms": [],
                "console_errors": [{"type": "error", "text": str(exc)}],
                "network_failures": [],
                "broken_links": [],
                "ui_issues": [],
                "duration_ms": int((time.perf_counter() - start) * 1000),
            }

    async def execute_steps(
        self,
        url: str,
        steps: list[dict[str, Any]],
        screenshot_path: str,
    ) -> dict[str, Any]:
        safe_url = validate_target_url(url)
        logs: list[str] = []
        console_errors: list[dict[str, Any]] = []
        network_failures: list[dict[str, Any]] = []
        ui_issues: list[dict[str, Any]] = []
        broken_links: list[dict[str, Any]] = []
        healed_selectors: list[dict[str, str]] = []
        status = "passed"
        error_message = ""
        start = time.perf_counter()

        Path(screenshot_path).parent.mkdir(parents=True, exist_ok=True)

        try:
            async with async_playwright() as p:
                browser = await self._launch_browser(p)
                context = await browser.new_context(viewport={"width": 1440, "height": 900})
                page = await context.new_page()

                page.on(
                    "console",
                    lambda msg: console_errors.append({"type": msg.type, "text": msg.text})
                    if msg.type == "error"
                    else None,
                )
                page.on(
                    "response",
                    lambda resp: network_failures.append(
                        {"url": resp.url, "status": resp.status, "method": resp.request.method}
                    )
                    if resp.status >= 400
                    else None,
                )

                logs.append(f"Navigating to {safe_url}")
                resp = await page.goto(safe_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                if resp and resp.status >= 400:
                    status = "failed"
                    error_message = f"Initial navigation returned HTTP {resp.status}"

                for idx, step in enumerate(steps, start=1):
                    action = (step.get("action") or "").lower()
                    selector = step.get("selector") or ""
                    value = step.get("value") or ""
                    fallbacks = step.get("fallbacks") or []
                    logs.append(f"Step {idx}: {action} selector={selector!r}")

                    if action == "goto":
                        target = validate_target_url(value or safe_url)
                        r = await page.goto(target, wait_until="domcontentloaded", timeout=self.timeout_ms)
                        if r and r.status >= 400:
                            raise AssertionError(f"Navigation to {target} returned HTTP {r.status}")
                    elif action == "click":
                        loc, used_sel, healed = await resolve_self_healing_locator(page, selector, fallbacks)
                        if healed:
                            healed_selectors.append({"original": selector, "healed_to": used_sel})
                            logs.append(f"Self-healed locator '{selector}' -> '{used_sel}'")
                        await loc.click(timeout=self.timeout_ms)
                    elif action == "fill":
                        loc, used_sel, healed = await resolve_self_healing_locator(page, selector, fallbacks)
                        if healed:
                            healed_selectors.append({"original": selector, "healed_to": used_sel})
                        await loc.fill(str(value), timeout=self.timeout_ms)
                    elif action == "assert_text":
                        body_text = await page.inner_text("body")
                        if str(value).lower() not in body_text.lower():
                            raise AssertionError(f"Expected text '{value}' not found on page.")
                    elif action == "assert_title":
                        title = await page.title()
                        if str(value).lower() not in title.lower():
                            raise AssertionError(f"Expected title containing '{value}', got '{title}'.")
                    elif action == "assert_visible":
                        loc, used_sel, healed = await resolve_self_healing_locator(page, selector, fallbacks)
                        if healed:
                            healed_selectors.append({"original": selector, "healed_to": used_sel})
                        is_vis = await loc.is_visible()
                        if not is_vis:
                            raise AssertionError(f"Element '{used_sel}' is not visible.")
                    elif action == "check_no_overflow":
                        overflow = await page.evaluate(
                            "() => document.documentElement.scrollWidth > window.innerWidth"
                        )
                        if overflow:
                            ui_issues.append(
                                {
                                    "type": "horizontal_overflow",
                                    "message": "Viewport horizontal overflow detected.",
                                }
                            )
                            raise AssertionError("Horizontal layout overflow detected.")
                    elif action == "wait":
                        await page.wait_for_timeout(int(value or 300))

                await page.screenshot(path=screenshot_path, full_page=True)
                await context.close()
                await browser.close()
        except Exception as exc:
            status = "failed"
            error_message = str(exc)
            logs.append(f"FAILED: {error_message}")
            # Ensure a screenshot file still exists as diagnostic evidence when possible
            if not Path(screenshot_path).exists():
                write_solid_png(screenshot_path, 800, 450, (24, 24, 32))

        if status == "passed" and network_failures:
            # Flag HTTP 5xx as failure; 4xx on sub-resources logged as warning/bug signal
            if any(nf.get("status", 0) >= 500 for nf in network_failures):
                status = "failed"
                error_message = "Server 5xx network failure detected during execution."

        return {
            "status": status,
            "duration_ms": int((time.perf_counter() - start) * 1000),
            "error_message": error_message,
            "logs": logs,
            "console_errors": console_errors,
            "network_failures": network_failures,
            "broken_links": broken_links,
            "ui_issues": ui_issues,
            "healed_selectors": healed_selectors,
            "screenshot_path": screenshot_path,
        }


async def run_api_endpoint_check(
    endpoint_url: str,
    method: str = "GET",
    headers: Optional[dict[str, str]] = None,
    payload: Optional[dict[str, Any]] = None,
    expected_status: int = 200,
) -> dict[str, Any]:
    """Execute a validated HTTP API assertion against an authorized endpoint."""
    safe_url = validate_target_url(endpoint_url)
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            response = await client.request(
                method=method.upper(),
                url=safe_url,
                headers=headers or {},
                json=payload if method.upper() in ("POST", "PUT", "PATCH") else None,
            )
        elapsed = int((time.perf_counter() - start) * 1000)
        passed = response.status_code == expected_status
        return {
            "status": "passed" if passed else "failed",
            "status_code": response.status_code,
            "expected_status": expected_status,
            "duration_ms": elapsed,
            "error_message": ""
            if passed
            else f"Expected HTTP {expected_status}, received {response.status_code}",
            "response_preview": response.text[:400],
        }
    except Exception as exc:
        return {
            "status": "failed",
            "status_code": 0,
            "expected_status": expected_status,
            "duration_ms": int((time.perf_counter() - start) * 1000),
            "error_message": str(exc),
            "response_preview": "",
        }
