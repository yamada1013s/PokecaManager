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
    # Build a short, human-readable report so the full artifact never needs to
    # be pasted into chat. Inspect only the one page and scripts already captured.
    keyword_patterns = [
        r"収録商品", r"収録", r"商品名", r"商品", r"card[_-]?product",
        r"product[_-]?(?:id|name|list|data)?", r"expansion", r"series",
        r"card[_-]?id", r"details\\.php", r"resultAPI",
    ]
    report_sections: list[str] = [
        "# Official card page investigation report",
        "",
        f"- Card ID: {args.card_id}",
        f"- Page: {url}",
        f"- Title: {title}",
        f"- Navigation error: {navigation_error or 'none'}",
        f"- Captured same-origin scripts: {len(list(script_dir.glob('*.js')))}",
        f"- Captured XHR/fetch responses: {len([e for e in events if e.get('resource_type') in ('xhr', 'fetch')])}",
        "",
        "## Rendered page text: product-related lines",
    ]

    body_lines = body_text.splitlines()
    body_hits = [(i, line.strip()) for i, line in enumerate(body_lines)
                 if any(re.search(p, line, re.IGNORECASE) for p in keyword_patterns)]
    if body_hits:
        for i, line in body_hits[:30]:
            report_sections.append(f"- L{i + 1}: {line[:240]}")
    else:
        report_sections.append("- No matching product/card relationship terms found in rendered body text.")

    report_sections.extend(["", "## HTML / JavaScript source matches"])
    source_files = [out / "rendered_page.html", *sorted(script_dir.glob("*.js"))]
    source_hits = 0
    for source_path in source_files:
        if not source_path.exists():
            continue
        source = source_path.read_text(encoding="utf-8", errors="replace")
        hits_for_file = []
        for pattern in keyword_patterns:
            for match in re.finditer(pattern, source, re.IGNORECASE):
                start = max(0, match.start() - 140)
                end = min(len(source), match.end() + 220)
                snippet = re.sub(r"\\s+", " ", source[start:end]).strip()
                if snippet not in hits_for_file:
                    hits_for_file.append(snippet)
                if len(hits_for_file) >= 8:
                    break
            if len(hits_for_file) >= 8:
                break
        if hits_for_file:
            report_sections.append(f"### {source_path.name}")
            for snippet in hits_for_file:
                report_sections.append(f"- `{snippet[:420]}`")
                source_hits += 1

    if source_hits == 0:
        report_sections.append("- No matching terms found in captured HTML or JavaScript.")

    report_sections.extend(["", "## Network response summary"])
    api_events = [e for e in events if e.get("resource_type") in ("xhr", "fetch")]
    if api_events:
        for event in api_events[:25]:
            report_sections.append(
                f"- {event.get('method')} {event.get('status')} "
                f"{event.get('url')} "
                f"(type={event.get('content_type')}, body={event.get('body_file', 'not saved')})"
            )
    else:
        report_sections.append("- No XHR/fetch responses were observed.")

    report_sections.extend([
        "",
        "## Interpretation guardrails",
        "- A matching word or URL is only a lead, not proof of a card-to-product relationship.",
        "- Product relationships must be verified from explicit product IDs/names linked to this card ID.",
        "- This report covers exactly one detail page; it does not establish historical completeness.",
    ])
    report_text = "\\n".join(report_sections) + "\\n"
    (out / "investigation_report.md").write_text(report_text, encoding="utf-8")
    print("\\n" + report_text)

    result = {
        "card_id": args.card_id,
        "page_url": url,
        "page_title": title,
        "navigation_error": navigation_error,
        "wait_ms": args.wait_ms,
        "xhr_fetch_responses": events,
        "official_script_files": [e for e in events if e.get("resource_type") == "script"],
        "resource_entries": resources,
        "scope_note": "One official detail page only. No parallel card-page requests. Investigation only; no master CSV or Android assets are modified.",
    }
    (out / "probe_summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not navigation_error else 1


if __name__ == "__main__":
    raise SystemExit(main())
