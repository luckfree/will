#!/usr/bin/env python3
"""
Load a JavaScript-rendered URL with Selenium (Chrome headless), extract page
metadata and HTML tables into pandas DataFrames. Optional export to CSV/Excel.

Requires Chrome installed. ChromeDriver is fetched automatically via webdriver-manager.
"""

import argparse
import io
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse, urlunparse

import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

LOAD_TIMEOUT_SEC = 30
READY_WAIT_SEC = 10
# 1a4.com lab pages are JS-heavy; allow extra time for React render
ONE_A4_WAIT_SEC = 45

# Keys we try to populate (exact strings as requested)
ONE_A4_FIELD_KEYS: Tuple[str, ...] = (
    "Cultivar",
    "Id",
    "Facility",
    "License",
    "Batch",
    "Tested By",
    "On",
    "Lab License",
    "Total THC",
    "Total Cannabinoids",
    "THCa",
    "Δ9 THC",
    "Total Terpenes",
    "CBC",
    "CBCa",
    "CBD",
    "CBDa",
    "CBDV",
    "CBG",
    "CBN",
    "Δ10 THC",
    "Δ8 THC",
    "THCV",
    "Total CBD",
)

# Label text as it appears on 1a4 (line before value) -> output key
_ONE_A4_METADATA_LABELS: Tuple[Tuple[str, str], ...] = (
    ("Cultivar", "Cultivar"),
    ("Id", "Id"),
    ("Facility", "Facility"),
    ("License", "License"),
    ("Batch", "Batch"),
    ("Tested By", "Tested By"),
    ("On", "On"),
    ("Lab License", "Lab License"),
)

# (canonical output key, label variants to search for in page text)
_ONE_A4_PERCENT_VARIANTS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("Total Cannabinoids", ("Total Cannabinoids",)),
    ("Total THC", ("Total THC",)),
    ("Total Terpenes", ("Total Terpenes",)),
    ("Total CBD", ("Total CBD",)),
    ("THCa", ("THCa",)),
    (
        "Δ9 THC",
        ("Δ9 THC", "D9 THC", "Delta 9 THC", "Delta-9 THC"),
    ),
    ("Δ10 THC", ("Δ10 THC", "D10 THC", "Delta 10 THC")),
    ("Δ8 THC", ("Δ8 THC", "D8 THC", "Delta 8 THC")),
    ("CBC", ("CBC",)),
    ("CBCa", ("CBCa",)),
    ("CBD", ("CBD",)),
    ("CBDa", ("CBDa",)),
    ("CBDV", ("CBDV",)),
    ("CBG", ("CBG",)),
    ("CBN", ("CBN",)),
    ("THCV", ("THCV",)),
)


def _get_driver():
    """Build headless Chrome WebDriver with webdriver-manager."""
    from webdriver_manager.chrome import ChromeDriverManager

    options = Options()
    options.add_argument("--headless")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1080")

    service = Service(ChromeDriverManager().install())
    return webdriver.Chrome(service=service, options=options)


def _normalize_1a4_url(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return u
    if not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    p = urlparse(u)
    scheme = (p.scheme or "https").lower()
    netloc = p.netloc.lower()
    path = p.path if p.path else "/"
    return urlunparse((scheme, netloc, path, "", "", ""))


def _body_ready_1a4(driver: webdriver.Chrome) -> bool:
    try:
        t = driver.find_element(By.TAG_NAME, "body").text or ""
    except Exception:
        return False
    markers = (
        "Cultivar",
        "Lab Results",
        "Total Cannabinoids",
        "### Cannabinoids",
        "Cannabinoids",
    )
    return any(m in t for m in markers)


def _percent_after_label(text: str, label: str) -> Optional[str]:
    esc = re.escape(label)
    m = re.search(rf"(?:^|\n)\s*{esc}\s*\n\s*([\d.]+%|N/A|n/a)", text, re.MULTILINE)
    if m:
        return m.group(1).strip()
    m = re.search(rf"(?:^|\n)\s*{esc}\s+([\d.]+%|N/A|n/a)", text, re.MULTILINE)
    if m:
        return m.group(1).strip()
    return None


def _parse_1a4_percentages(body: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for canonical, variants in _ONE_A4_PERCENT_VARIANTS:
        for v in variants:
            pct = _percent_after_label(body, v)
            if pct:
                out[canonical] = pct
                break
    return out


def _parse_1a4_metadata(body: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    lines = body.splitlines()
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        matched = False
        for lbl, key in _ONE_A4_METADATA_LABELS:
            if s == lbl + ":" or s.startswith(lbl + ":"):
                matched = True
                rest = s[len(lbl) :].lstrip()
                if rest.startswith(":"):
                    rest = rest[1:].strip()
                if rest:
                    out[key] = rest
                    i += 1
                else:
                    j = i + 1
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    if j < len(lines):
                        out[key] = lines[j].strip()
                    i = j + 1
                break
        if not matched:
            i += 1
    return out


def scrape_1a4(url: str) -> Dict[str, Optional[str]]:
    """
    Load a 1a4.com lab results URL (case-insensitive), wait for React content,
    and return a dict with requested field keys. Missing fields are ``None``.

    The page is rendered with JavaScript; this waits until body text includes
    lab markers (e.g. Cultivar / Lab Results / Cannabinoids) before parsing.
    """
    result: Dict[str, Optional[str]] = {k: None for k in ONE_A4_FIELD_KEYS}
    norm = _normalize_1a4_url(url)
    if not norm:
        return result

    driver = None
    try:
        driver = _get_driver()
        driver.set_page_load_timeout(LOAD_TIMEOUT_SEC)
        driver.get(norm)
        WebDriverWait(driver, READY_WAIT_SEC).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
        WebDriverWait(driver, ONE_A4_WAIT_SEC).until(_body_ready_1a4)
        body = driver.find_element(By.TAG_NAME, "body").text or ""
        for k, v in _parse_1a4_metadata(body).items():
            if k in result:
                result[k] = v
        for k, v in _parse_1a4_percentages(body).items():
            if k in result:
                result[k] = v
        return result
    finally:
        if driver is not None:
            driver.quit()


def scrape_page(url: str):
    """
    Load URL with headless Chrome, extract metadata and all HTML tables.

    Returns:
        tuple: (metadata_df, list_of_table_dfs)
        - metadata_df: one row with columns url, title, body_text, links_count
        - list_of_table_dfs: list of DataFrames, one per <table> on the page
    """
    driver = None
    try:
        driver = _get_driver()
        driver.set_page_load_timeout(LOAD_TIMEOUT_SEC)
        driver.get(url)

        WebDriverWait(driver, READY_WAIT_SEC).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )

        title = driver.title or ""
        body_el = driver.find_element(By.TAG_NAME, "body")
        body_text = (body_el.text or "").strip()
        body_text = re.sub(r"\n{3,}", "\n\n", body_text)
        links_count = len(driver.find_elements(By.TAG_NAME, "a"))

        metadata_df = pd.DataFrame(
            [
                {
                    "url": url,
                    "title": title,
                    "body_text": body_text,
                    "links_count": links_count,
                }
            ]
        )

        page_source = driver.page_source
        try:
            table_dfs = pd.read_html(io.StringIO(page_source))
        except ValueError:
            table_dfs = []

        return metadata_df, table_dfs
    finally:
        if driver is not None:
            driver.quit()


def _save_output(
    metadata_df: pd.DataFrame,
    table_dfs: List[pd.DataFrame],
    output_dir: Optional[Path] = None,
    excel_path: Optional[Path] = None,
) -> None:
    if output_dir is not None:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        metadata_df.to_csv(output_dir / "metadata.csv", index=False)
        for i, df in enumerate(table_dfs):
            df.to_csv(output_dir / f"table_{i}.csv", index=False)

    if excel_path is not None:
        excel_path = Path(excel_path)
        excel_path.parent.mkdir(parents=True, exist_ok=True)
        with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
            metadata_df.to_excel(writer, sheet_name="metadata", index=False)
            for i, df in enumerate(table_dfs):
                df.to_excel(writer, sheet_name=f"table_{i}", index=False)


def main():
    parser = argparse.ArgumentParser(
        description="Scrape a JS-rendered URL with headless Chrome into DataFrames."
    )
    parser.add_argument("url", help="URL to load (e.g. https://example.com/page)")
    parser.add_argument(
        "--output-dir",
        "-o",
        type=Path,
        default=None,
        help="Write metadata.csv and table_*.csv into this directory",
    )
    parser.add_argument(
        "--excel",
        "-e",
        type=Path,
        default=None,
        metavar="PATH",
        help="Write one Excel file with sheets: metadata, table_0, table_1, ...",
    )
    args = parser.parse_args()

    try:
        metadata_df, table_dfs = scrape_page(args.url)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"URL: {args.url}")
    print(f"Title: {metadata_df['title'].iloc[0]}")
    print(f"Links: {metadata_df['links_count'].iloc[0]}")
    print(f"Tables: {len(table_dfs)}")

    if args.output_dir is not None or args.excel is not None:
        _save_output(metadata_df, table_dfs, args.output_dir, args.excel)
        if args.output_dir:
            print(f"Wrote CSV(s) to {args.output_dir}")
        if args.excel:
            print(f"Wrote Excel to {args.excel}")

    return metadata_df, table_dfs


if __name__ == "__main__":
    main()
