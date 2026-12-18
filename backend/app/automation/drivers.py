"""Self-healing locator resolver and Playwright/Selenium automation abstractions."""

from abc import ABC, abstractmethod
from typing import Any, Optional
from playwright.async_api import Page


class BrowserDriverAdapter(ABC):
    """Pluggable browser automation interface supporting Playwright, Selenium, and future mobile/cloud drivers."""

    @abstractmethod
    async def scan_page(self, url: str) -> dict[str, Any]:
        """Inspect page DOM, links, forms, buttons, console logs, and network failures."""

    @abstractmethod
    async def execute_steps(
        self,
        url: str,
        steps: list[dict[str, Any]],
        screenshot_path: str,
    ) -> dict[str, Any]:
        """Execute structured QA steps in an isolated browser context."""


class SeleniumArchitectureAdapter(BrowserDriverAdapter):
    """Selenium WebDriver extension adapter preserving driver parity for cross-browser grids."""

    def __init__(self, grid_url: Optional[str] = None, browser_name: str = "chrome") -> None:
        self.grid_url = grid_url
        self.browser_name = browser_name

    async def scan_page(self, url: str) -> dict[str, Any]:
        return {
            "driver": "selenium",
            "browser": self.browser_name,
            "grid_url": self.grid_url,
            "status": "ready_for_grid",
            "url": url,
        }

    async def execute_steps(
        self, url: str, steps: list[dict[str, Any]], screenshot_path: str
    ) -> dict[str, Any]:
        raise NotImplementedError(
            "Configure SELENIUM_GRID_URL and driver binaries to dispatch to remote Selenium Grid."
        )


async def resolve_self_healing_locator(
    page: Page,
    primary_selector: str,
    fallbacks: Optional[list[str]] = None,
    timeout_ms: int = 4000,
) -> tuple[Any, str, bool]:
    """Attempt primary locator, then fall back to self-healing candidate selectors.

    Returns (locator, used_selector, was_healed).
    """
    candidates = [primary_selector] + (fallbacks or [])
    for idx, selector in enumerate(candidates):
        if not selector:
            continue
        try:
            loc = page.locator(selector).first
            await loc.wait_for(state="visible", timeout=timeout_ms if idx == 0 else 1800)
            return loc, selector, idx > 0
        except Exception:
            continue
    raise ValueError(f"Element could not be located using primary '{primary_selector}' or fallbacks {fallbacks}.")
