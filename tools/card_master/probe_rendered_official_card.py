#!/usr/bin/env python3
"""One-page Playwright probe for product data rendered on official card detail pages.

This is an investigation tool, not a bulk scraper. It visits exactly one card
page per run and records rendered text plus XHR/fetch response metadata.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright

BASE_URL = "https://www.pokemon-card.com/card-search/details.php/card/{card_id}/regu/all"
MAX_RESPONSE_BYTES = 1_000_000


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--card-id", default="1000")
    parser.add_argument("--output-dir", default="build/official-rendered-page-probe")
    parser.add_argument("--wait-ms", type=int, default=8000)
    args = parser.parse_args()
    if not args.card_id.isdigit():
        parser.error("--card-id must be numeric")
    if not 1000 <= args.wait_ms <= 15000:
        parser.error("--wait-ms must be between 1000 and 15000")

    out = Path(args.output_dir)
    response_dir = out / "network_responses"
    script_dir = out / "official_scripts"
    response_dir.mkdir(parents=True, exist_ok=True)
    script_dir.mkdir(parents=True, exist_ok=True)
    events: list[dict] = []
    image_capture: dict = {"status": "not_found"}
    url = BASE_URL.format(card_id=quote(args.card_id))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        def record_response(response):
            request = response.request
            is_api = request.resource_type in ("xhr", "fetch")
            is_official_script = (
                request.resource_type == "script"
                and response.url.startswith("https://www.pokemon-card.com/")
                and response.url.split("?", 1)[0].lower().endswith(".js")
            )
            if not (is_api or is_official_script):
                return
            item = {
                "url": response.url,
                "method": request.method,
                "resource_type": request.resource_type,
                "status": response.status,
                "content_type": response.headers.get("content-type", ""),
            }
            try:
                body = response.body()
                if is_official_script and len(body) <= 2_000_000:
                    name = hashlib.sha256(response.url.encode("utf-8")).hexdigest()[:16] + ".js"
                    (script_dir / name).write_bytes(body)
                    item["body_file"] = "official_scripts/" + name
                    item["body_bytes"] = len(body)
                elif len(body) <= MAX_RESPONSE_BYTES and any(
                    kind in item["content_type"].lower()
                    for kind in ("json", "text", "javascript", "xml", "html")
                ):
                    suffix = ".json" if "json" in item["content_type"].lower() else ".txt"
                    name = hashlib.sha256(response.url.encode("utf-8")).hexdigest()[:16] + suffix
                    (response_dir / name).write_bytes(body)
                    item["body_file"] = "network_responses/" + name
                    item["body_bytes"] = len(body)
                else:
                    item["body_bytes"] = len(body)
                    item["body_saved"] = False
            except Exception as exc:
                item["body_error"] = type(exc).__name__
            events.append(item)

        page.on("response", record_response)
        navigation_error = None
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(args.wait_ms)
            title = page.title()
            body_text = page.locator("body").inner_text(timeout=10000)
            html = page.content()
            resources = page.evaluate(
                "() => performance.getEntriesByType('resource').map(x => ({name:x.name, initiatorType:x.initiatorType, duration:x.duration}))"
            )
            image_candidates = page.locator("img").evaluate_all(
                "(imgs) => imgs.map(img => ({src: img.currentSrc || img.src, alt: img.alt || ''}))"
            )
            card_images = [x for x in image_candidates if "/assets/images/card_images/large/" in x["src"]]
            if card_images:
                image_url = card_images[0]["src"]
                if image_url.startswith("https://www.pokemon-card.com/"):
                    image_response = page.request.get(image_url, timeout=30000)
                    image_capture = {
                        "url": image_url,
                        "alt": card_images[0]["alt"],
                        "http_status": image_response.status,
                        "content_type": image_response.headers.get("content-type", ""),
                    }
                    if image_response.ok:
                        image_path = out / ("card_image_" + args.card_id + Path(image_url).suffix.lower())
                        image_path.write_bytes(image_response.body())
                        image_capture["file"] = image_path.name
                        image_capture["bytes"] = image_path.stat().st_size
                else:
                    image_capture = {"status": "rejected_non_official_url"}
        except Exception as exc:
            navigation_error = f"{type(exc).__name__}: {exc}"
            title = page.title()
            try:
                body_text = page.locator("body").inner_text(timeout=3000)
                html = page.content()
                resources = page.evaluate(
                    "() => performance.getEntriesByType('resource').map(x => ({name:x.name, initiatorType:x.initiatorType, duration:x.duration}))"
                )
            except Exception:
                body_text, html, resources = "", "", []
        finally:
            browser.close()

    (out / "rendered_body.txt").write_text(body_text, encoding="utf-8")
    (out / "rendered_page.html").write_text(html, encoding="utf-8")
    result = {
        "card_id": args.card_id,
        "page_url": url,
        "page_title": title,
        "navigation_error": navigation_error,
        "wait_ms": args.wait_ms,
        "xhr_fetch_responses": events,
        "official_script_files": [e for e in events if e.get("resource_type") == "script"],
        "resource_entries": resources,
        "card_image_capture": image_capture,
        "scope_note": "One official detail page and its primary card image only. No parallel card-page requests. Investigation only; no master CSV or Android assets are modified.",
    }
    (out / "probe_summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not navigation_error else 1


if __name__ == "__main__":
    raise SystemExit(main())
