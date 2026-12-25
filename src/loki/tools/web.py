"""Layer 1: Lean Playwright Browser & Web Tools.

Provides search, read, and browser automation tools that return Pydantic
ToolResult and pass output through the 1,500-char truncator.

Each tool is designed for integration into AgentLoop with permission gates,
no-op guards, and the 2-second human handoff check for password/CAPTCHA pages.
"""

from __future__ import annotations

import json
import re
from json import JSONDecodeError
from pathlib import Path
from typing import Any

from ..core.guardrails import ToolResult, cap_output, TOOL_OUTPUT_DIR
from ..memory.db import MemoryDB as ContextDB

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_SEARCH_RESULTS = 5
DEFAULT_TIMEOUT = 30
MAX_OUTPUT_CHARS = ToolResult.MAX_OUTPUT_CHARS

BROWSER_PROFILE_DIR = Path.home() / ".loki" / "browser-profile"
BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _truncate_output(output: str) -> tuple[str, Optional[Path]]:
    """Truncate output at 1,500 chars and save excess to temp file."""
    return cap_output(output)


def _detect_handoff_need(page_content: str, url: str) -> tuple[bool, Optional[str]]:
    """Check if page needs human handoff (password, CAPTCHA, Cloudflare, 2FA).

    Returns (needs_handoff, hint_message).
    """
    lower = page_content.lower()

    # Password fields
    if re.search(r'input.*type.*["\']password["\']', lower):
        return True, "Password input detected on page"

    # Common CAPTCHA indicators
    captcha_keywords = ["captcha", "recaptcha", "hcaptcha", "cloudflare", "verify", "captcha"]
    if any(kw in lower for kw in captcha_keywords):
        # More specific check for Cloudflare
        if "cloudflare" in lower:
            return True, "Cloudflare challenge detected"
        if any(kw in lower for kw in ["captcha", "recaptcha", "hcaptcha"]):
            return True, "CAPTCHA detected on page"

    # 2FA indicators
    if re.search(r'(two.?factor|2fa|sms.?code|authenticator)', lower):
        return True, "2FA prompt detected on page"

    return False, None


# ---------------------------------------------------------------------------
# web_search
# ---------------------------------------------------------------------------


def web_search(query: str, max_results: int = DEFAULT_SEARCH_RESULTS) -> ToolResult:
    """Live search via ddgs returning titles, URLs, and short snippets.

    Args:
        query: Search query string.
        max_results: Maximum number of results to return (default 5).

    Returns:
        ToolResult with search results in output field.
    """
    from ddgs import DDGS

    try:
        results = []
        with DDGS() as ddgs:
            for i, r in enumerate(ddgs.query(query, max_results=max_results)):
                results.append(
                    {
                        "rank": i + 1,
                        "title": r.get("title", ""),
                        "url": r.get("href", ""),
                        "snippet": r.get("body", ""),
                    }
                )

        if not results:
            return ToolResult(ok=True, output="No search results found.")

        # Build compact output
        lines = [f"Search results for: '{query}'"]
        for r in results:
            lines.append(
                f"  [{r['rank']}] {r['title']} ({r['url']})\n"
                f"      {r['snippet']}"
            )

        output = "\n".join(lines)
        truncated, full_file = _truncate_output(output)

        return ToolResult(ok=True, output=truncated)

    except Exception as e:
        return ToolResult(ok=False, output="", error_type=f"search_error: {e}")


# ---------------------------------------------------------------------------
# web_read
# ---------------------------------------------------------------------------


def web_read(url: str) -> ToolResult:
    """Fast httpx + trafilatura Markdown/text extraction first.

    Falls back to Playwright only if the page needs JS rendering.

    Args:
        url: URL to read.

    Returns:
        ToolResult with extracted content.
    """
    from trafilatura import fetch_url, extract
    from httpx import Client, HTTPStatusError, TimeoutException

    try:
        # Step 1: Try fast httpx + trafilatura
        response = Client(timeout=DEFAULT_TIMEOUT).get(url, follow_redirects=True)
        response.raise_for_status()

        page_bytes = response.content
        text = extract(page_bytes, url=url, include_links=True, include_images=False)

        if not text or text.strip() == "":
            # Try fetch_url fallback
            downloaded = fetch_url(url)
            if downloaded:
                text = extract(downloaded, url=url, include_links=True, include_images=False)

        if not text or text.strip() == "":
            return ToolResult(ok=False, output="", error_type="content_extraction_failed", fix_hint=f"Could not extract content from {url}")

        # Check for handoff need on the extracted text
        needs_handoff, hint = _detect_handoff_need(text, url)
        if needs_handoff:
            return ToolResult(
                ok=False,
                output="",
                error_type="human_handoff",
                fix_hint=f"{hint}. Complete login/CAPTCHA in browser, then resume.",
            )

        # Truncate output
        truncated, full_file = _truncate_output(text)

        # Build summary output
        output_parts = [
            f"Content from: {url}",
            f"{len(text)} chars extracted",
        ]
        # Add first 1000 chars of truncated content
        output_parts.append(truncated[:1000])
        if len(text) > 1000:
            output_parts.append(f"\n... (full text {len(text)} chars, see saved file)")

        output = "\n".join(output_parts)
        return ToolResult(ok=True, output=output)

    except HTTPStatusError as e:
        return ToolResult(ok=False, output="", error_type=f"http_error: {e.response.status_code}")
    except TimeoutException:
        return ToolResult(ok=False, output="", error_type="timeout")
    except Exception as e:
        # Fall back to Playwright for JS-rendered pages
        try:
            from playwright.async_api import async_playwright

            return _read_with_playwright(url)
        except Exception as fallback_error:
            return ToolResult(
                ok=False,
                output="",
                error_type=f"read_error: {str(fallback_error)}",
            )


def _read_with_playwright(url: str) -> ToolResult:
    """Read a page using Playwright for JS-rendered content."""
    import asyncio

    try:
        from playwright.async_api import async_playwright

        async def _read():
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context()
                page = await context.new_page()
                await page.goto(url, wait_until="networkidle")
                # Wait briefly for content
                await page.wait_for_selector("body", timeout=5000)
                text = await page.content()
                # Extract meaningful text - simple approach
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(text, "html.parser")
                # Remove script and style elements
                for script in soup(["script", "style", "nav", "footer", "aside"]):
                    script.decompose()
                text = soup.get_text(separator=" ", strip=True)

                # Check for handoff need
                lower = text.lower()
                captcha_keywords = ["captcha", "recaptcha", "hcaptcha", "cloudflare", "verify"]
                needs_handoff = any(kw in lower for kw in captcha_keywords)

                if needs_handoff:
                    await browser.close()
                    return ToolResult(
                        ok=False,
                        output="",
                        error_type="human_handoff",
                        fix_hint="CAPTCHA/verification detected. Complete it in the browser, then resume.",
                    )

                # Truncate
                truncated, full_file = _truncate_output(text)

                output_parts = [
                    f"Content from (JS-rendered): {url}",
                    f"{len(text)} chars extracted",
                ]
                output_parts.append(truncated[:1000])
                if len(text) > 1000:
                    output_parts.append(f"\n... (full text {len(text)} chars, see saved file)")

                return ToolResult(ok=True, output="\n".join(output_parts))

        # Run async
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(_read())
            return result
        finally:
            loop.close()

    except ImportError:
        return ToolResult(
            ok=False,
            output="",
            error_type="playwright_not_available",
            fix_hint="Playwright not available. Install with: uv add playwright",
        )
    except Exception as e:
        return ToolResult(ok=False, output="", error_type=f"playwright_read_error: {e}")


# ---------------------------------------------------------------------------
# browser_open
# ---------------------------------------------------------------------------


def browser_open(url: str, headless: bool = False) -> ToolResult:
    """Open URL in persistent Chromium context at ~/.loki/browser-profile/.

    Keeps user logins/cookies saved across calls. Returns title, URL, and
    compact numbered list of visible interactive elements.

    Args:
        url: URL to open.
        headless: Whether to run headless (default False for user interaction).

    Returns:
        ToolResult with page title, URL, and interactive elements list.
    """
    import asyncio

    try:
        from playwright.async_api import async_playwright

        async def _open():
            BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)

            async with async_playwright() as p:
                # Launch browser with persistent context
                browser = await p.chromium.launch(
                    headless=headless,
                    user_data_dir=str(BROWSER_PROFILE_DIR),
                )
                context = await browser.new_context()
                page = await context.new_page()
                await page.goto(url, wait_until="networkidle")
                await page.wait_for_selector("body", timeout=5000)

                # Get title and URL
                title = await page.title()
                page_url = page.url

                # Extract interactive elements - visible buttons, inputs, links
                elements = await page.evaluate(
                    """() => {
                        const elements = [];
                        const visibleElements = document.querySelectorAll(
                            'button:not([style*="display: none"]), '
                            'input:not([style*="display: none"]), '
                            'a:not([style*="display: none"])'
                        );
                        for (let el of visibleElements) {
                            const tag = el.tagName.toLowerCase();
                            const type = el.type || '';
                            const text = (el.innerText || el.value || '').trim().substring(0, 50);
                            const id = el.id || '';
                            const cls = el.className || '';
                            elements.push({
                                tag,
                                type,
                                text,
                                id: id.substring(0, 30),
                                cls: cls.substring(0, 30),
                            });
                        }
                        // Limit to first 20 elements
                        return elements.slice(0, 20);
                    }"""
                )

                # Build compact numbered list
                lines = [
                    f"Browser open: {title}",
                    f"URL: {page_url}",
                    f"Interactive elements:",
                ]

                for i, el in enumerate(elements):
                    tag = el.get("tag", "unknown")
                    text = el.get("text", "").strip()
                    if text:
                        lines.append(f"  [{i + 1}] {tag} \"{text}\"")
                    else:
                        # Provide a short label based on tag type
                        if tag == "button":
                            lines.append(f"  [{i + 1}] button")
                        elif tag == "input":
                            lines.append(f"  [{i + 1}] input")
                        elif tag == "a":
                            lines.append(f"  [{i + 1}] link")

                # Check for handoff need
                lower = " ".join([el.get("text", "").lower() for el in elements]).lower()
                captcha_keywords = ["captcha", "recaptcha", "hcaptcha", "cloudflare", "verify", "login", "password"]
                needs_handoff = any(kw in lower for kw in captcha_keywords)

                if needs_handoff:
                    await browser.close()
                    return ToolResult(
                        ok=False,
                        output="",
                        error_type="human_handoff",
                        fix_hint="Login/CAPTCHA detected in browser. Complete it, then resume.",
                    )

                output = "\n".join(lines)
                truncated, full_file = _truncate_output(output)

                return ToolResult(ok=True, output=truncated)

        # Run async
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(_open())
            return result
        finally:
            loop.close()

    except ImportError:
        return ToolResult(
            ok=False,
            output="",
            error_type="playwright_not_available",
            fix_hint="Playwright not available. Install with: uv add playwright",
        )
    except Exception as e:
        return ToolResult(ok=False, output="", error_type=f"browser_open_error: {e}")


# ---------------------------------------------------------------------------
# browser_act
# ---------------------------------------------------------------------------


def browser_act(action: str, target: int | str, text: str | None = None) -> ToolResult:
    """Run an action on the numbered element in the current browser context.

    Supported actions: click, type, scroll, press (Enter/Space).

    Args:
        action: One of "click", "type", "scroll", "press".
        target: Element number (1-indexed) or selector string.
        text: Text to type if action is "type".

    Returns:
        ToolResult with updated browser state.
    """
    import asyncio

    try:
        from playwright.async_api import async_playwright

        async def _act():
            from pathlib import Path

            BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)

            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True,
                    user_data_dir=str(BROWSER_PROFILE_DIR),
                )
                context = await browser.new_context()
                pages = context.pages
                # Use existing page if available, otherwise new one
                if pages:
                    page = pages[0]
                else:
                    page = await context.new_page()

                # Determine what the target refers to
                element_text = None

                if isinstance(target, int):
                    # Click/type on element number
                    elements = await page.evaluate(
                        """(targetNum) => {
                            const visibleElements = document.querySelectorAll(
                                'button:not([style*="display: none"]), '
                                'input:not([style*="display: none"]), '
                                'a:not([style*="display: none"])'
                            );
                            const idx = targetNum - 1; // 1-indexed to 0-indexed
                            if (idx >= 0 && idx < visibleElements.length) {
                                const el = visibleElements[idx];
                                return {
                                    tag: el.tagName.toLowerCase(),
                                    text: (el.innerText || '').trim().substring(0, 50),
                                    type: el.type || ''
                                };
                            }
                            return null;
                        }""",
                        target,
                    )
                    if not elements or elements == "null":
                        await browser.close()
                        return ToolResult(
                            ok=False,
                            output="",
                            error_type="element_not_found",
                            fix_hint=f"Element number {target} not found. Available elements: 1-{20}",
                        )
                    element_text = elements.get("text", "")

                # Execute the action
                if action == "click":
                    if isinstance(target, int):
                        await page.click(f"nth={target}")  # simplified
                        # Try by text if we have it
                        if element_text:
                            await page.click(f"text={element_text}")
                    else:
                        await page.click(target)

                elif action == "type":
                    if text is None:
                        await browser.close()
                        return ToolResult(
                            ok=False,
                            output="",
                            error_type="missing_text",
                            fix_hint="`text` parameter required for 'type' action.",
                        )
                    if isinstance(target, int):
                        await page.fill(f"nth={target}", text)
                    else:
                        await page.fill(target, text)

                elif action == "scroll":
                    await page.evaluate("window.scrollBy(0, window.innerHeight)")
                    # Wait for DOM settle
                    await page.wait_for_timeout(500)

                elif action == "press":
                    if isinstance(target, int):
                        await page.press(f"nth={target}", "Enter")
                    else:
                        await page.press(target, "Enter")

                else:
                    await browser.close()
                    return ToolResult(
                        ok=False,
                        output="",
                        error_type="invalid_action",
                        fix_hint=f"Action '{action}' not supported. Use: click, type, scroll, press",
                    )

                # Get updated element list
                elements = await page.evaluate(
                    """() => {
                        const elements = [];
                        const visibleElements = document.querySelectorAll(
                            'button:not([style*="display: none"]), '
                            'input:not([style*="display: none"]), '
                            'a:not([style*="display: none"])'
                        );
                        for (let el of visibleElements) {
                            const tag = el.tagName.toLowerCase();
                            const type = el.type || '';
                            const text = (el.innerText || el.value || '').trim().substring(0, 50);
                            elements.push({tag, text});
                        }
                        return elements.slice(0, 20);
                    }"""
                )

                # Build compact state output
                lines = [
                    f"Browser action: {action} on element {target}",
                    f"URL: {page.url}",
                ]

                for i, el in enumerate(elements):
                    text = el.get("text", "").strip()
                    if text:
                        lines.append(f"  [{i + 1}] {el.get('tag', 'unknown')} \"{text}\"")
                    else:
                        tag = el.get("tag", "unknown")
                        if tag == "button":
                            lines.append(f"  [{i + 1}] button")
                        elif tag == "input":
                            lines.append(f"  [{i + 1}] input")
                        elif tag == "a":
                            lines.append(f"  [{i + 1}] link")

                output = "\n".join(lines)
                truncated, full_file = _truncate_output(output)

                await browser.close()
                return ToolResult(ok=True, output=truncated)

        # Run async
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(_act())
            return result
        finally:
            loop.close()

    except ImportError:
        return ToolResult(
            ok=False,
            output="",
            error_type="playwright_not_available",
            fix_hint="Playwright not available. Install with: uv add playwright",
        )
    except Exception as e:
        return ToolResult(ok=False, output="", error_type=f"browser_act_error: {e}")