#!/usr/bin/env python3
"""
Open a URL in Chrome (headless), click the green "Yes" submit button, wait for
the page to finish loading, then return the full page HTML.

Requires Chrome. ChromeDriver is resolved via webdriver-manager (see scrape_js_page.py).
"""

import argparse
import sys
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

LOAD_TIMEOUT_SEC = 30
READY_WAIT_SEC = 30

# Matches: <button type="submit" class="btn btn-lg btn-success text-uppercase">Yes</button>
YES_BUTTON = (
    By.XPATH,
    "//button[@type='submit' and @class='btn btn-lg btn-success text-uppercase' "
    "and normalize-space()='Yes']",
)


def _get_driver(headless: bool = True) -> webdriver.Chrome:
    from webdriver_manager.chrome import ChromeDriverManager

    options = Options()
    if headless:
        options.add_argument("--headless")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1080")

    service = Service(ChromeDriverManager().install())
    return webdriver.Chrome(service=service, options=options)


def fetch_html_after_clicking_yes(url: str, *, headless: bool = True) -> str:
    """
    Load ``url``, click the Yes button, wait for load, return ``driver.page_source``.
    """
    driver = None
    try:
        driver = _get_driver(headless=headless)
        driver.set_page_load_timeout(LOAD_TIMEOUT_SEC)
        driver.get(url)

        WebDriverWait(driver, READY_WAIT_SEC).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )

        wait = WebDriverWait(driver, READY_WAIT_SEC)
        button = wait.until(EC.element_to_be_clickable(YES_BUTTON))
        button.click()

        wait.until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )

        return driver.page_source
    finally:
        if driver is not None:
            driver.quit()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Click the Yes submit button and print the resulting page HTML."
    )
    parser.add_argument("url", help="Page URL to open before clicking Yes")
    parser.add_argument(
        "--no-headless",
        action="store_true",
        help="Show the browser window (default is headless)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        metavar="FILE",
        help="Write HTML to this file instead of stdout",
    )
    args = parser.parse_args()

    try:
        html = fetch_html_after_clicking_yes(args.url, headless=not args.no_headless)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if args.output is not None:
        args.output.write_text(html, encoding="utf-8")
        print(f"Wrote {len(html)} bytes to {args.output}")
    else:
        print(html)


if __name__ == "__main__":
    main()
