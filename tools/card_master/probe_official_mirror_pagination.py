#!/usr/bin/env python3
"""Verify the official site's UI pagination from mirror-search page 1 to page 2."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from playwright.sync_api import sync_playwright

SEARCH_URL = "https://www.pokemon-card.com/card-search/"
API_PATH = "/card-search/resultAPI.php"
MAX_CAPTURE_BYTES = 2 * 1024 * 1024


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    requests: list[dict] = []
    responses: list[dict] = []
    captures: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()

        def on_request(req):
            parsed = urlparse(req.url)
            if parsed.path.endswith(API_PATH):
                requests.append({
                    "method": req.method,
                    "url": req.url,
                    "query": parse_qs(parsed.query),
                    "resource_type": req.resource_type,
                })

        def on_response(res):
            parsed = urlparse(res.url)
            if not parsed.path.endswith(API_PATH):
                return
            query = parse_qs(parsed.query)
            item = {
                "status": res.status,
                "url": res.url,
                "query": query,
                "content_type": res.headers.get("content-type", ""),
            }
            responses.append(item)
            if (query.get("regulation_sidebar_form") == ["all"]
                    and query.get("sc_rare_mirror") == ["1"]):
                capture = {"request_url": res.url, "status": res.status}
                try:
                    raw = res.body()
                    capture["byte_length"] = len(raw)
                    if len(raw) > MAX_CAPTURE_BYTES:
                        capture["error"] = "Response exceeded 2 MiB capture limit"
                    else:
                        capture["body"] = json.loads(raw.decode("utf-8-sig"))
                        capture["captured"] = True
                except Exception as exc:
                    capture["error"] = str(exc)[:500]
                    capture["captured"] = False
                captures.append(capture)

        page.on("request", on_request)
        page.on("response", on_response)
        page.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(4000)

        regulation = page.locator('select[name="regulation_sidebar_form"]')
        if regulation.count() != 1:
            raise RuntimeError("Could not find the unique sidebar regulation select")
        regulation.evaluate("""el => {
          el.value = "all";
          el.dispatchEvent(new Event("input", { bubbles: true }));
          el.dispatchEvent(new Event("change", { bubbles: true }));
        }""")
        page.wait_for_timeout(2000)
        regulation_value = regulation.input_value()
        if regulation_value != "all":
            raise RuntimeError(f"Expected regulation=all, got {regulation_value!r}")

        toggle = page.locator("#AddFilterArea .AddFilterButton")
        if toggle.count() and "js-active" not in (toggle.get_attribute("class") or ""):
            toggle.click()
            page.wait_for_timeout(500)

        checkbox = page.locator('input[type="checkbox"][name="sc_rare_mirror"]')
        if checkbox.count() != 1:
            raise RuntimeError("Could not find the unique mirror checkbox")
        if not checkbox.is_checked():
            checkbox.locator("xpath=ancestor::label[1]").click(timeout=10000)

        # Allow the official page to complete the first filtered request.
        page.wait_for_timeout(6000)
        first = next((c for c in reversed(captures)
                      if c.get("body", {}).get("thisPage") == 1), None)
        first_summary = None
        if first:
            b = first["body"]
            first_summary = {
                "status": first["status"],
                "thisPage": b.get("thisPage"),
                "maxPage": b.get("maxPage"),
                "hitCnt": b.get("hitCnt"),
                "cardStart": b.get("cardStart"),
                "cardEnd": b.get("cardEnd"),
                "cardListCount": len(b.get("cardList") or []),
            }
        (out / "page1_summary.json").write_text(
            json.dumps(first_summary, ensure_ascii=False, indent=2), encoding="utf-8")

        if not first_summary or first_summary["status"] != 200:
            raise RuntimeError("Could not capture the first-page mirror-filtered response")

        # Respectful pause before the one additional UI pagination action.
        page.wait_for_timeout(4000)
        clicked = page.evaluate("""() => {
          // The official Vue pagination handler is attached to the inner div,
          // not the surrounding li. Clicking li does not trigger page change.
          const item = Array.from(document.querySelectorAll("nav.Pagination li > div"))
            .find(div => div.innerText.trim() === "2");
          if (!item) return { found: false };
          const before = document.querySelector("nav.Pagination .current")?.innerText.trim() || null;
          item.click();
          return {
            found: true,
            text: item.innerText.trim(),
            clicked_tag: item.tagName,
            clicked_class: item.className,
            current_page_before: before,
            clicked_outer_html: item.outerHTML
          };
        }""")
        (out / "pagination_click.json").write_text(
            json.dumps(clicked, ensure_ascii=False, indent=2), encoding="utf-8")
        if not clicked.get("found"):
            raise RuntimeError("Could not find page 2 in the visible pagination UI")

        # Capture the response triggered by the actual page-2 UI click.
        page.wait_for_timeout(8000)
        second = next((c for c in reversed(captures)
                       if c.get("body", {}).get("thisPage") == 2), None)
        second_summary = None
        if second:
            b = second["body"]
            second_summary = {
                "status": second["status"],
                "thisPage": b.get("thisPage"),
                "maxPage": b.get("maxPage"),
                "hitCnt": b.get("hitCnt"),
                "cardStart": b.get("cardStart"),
                "cardEnd": b.get("cardEnd"),
                "cardListCount": len(b.get("cardList") or []),
                "firstCard": (b.get("cardList") or [None])[0],
                "lastCard": (b.get("cardList") or [None])[-1],
            }
        (out / "page2_summary.json").write_text(
            json.dumps(second_summary, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "requests.json").write_text(
            json.dumps(requests, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "responses.json").write_text(
            json.dumps(responses, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "page2_result.json").write_text(
            json.dumps(second or {"captured": False}, ensure_ascii=False, indent=2),
            encoding="utf-8")
        (out / "result.json").write_text(json.dumps({
            "regulation": regulation_value,
            "mirror_checked": checkbox.is_checked(),
            "page2_ui_clicked": clicked.get("found", False),
            "page1_summary": first_summary,
            "page2_summary": second_summary,
            "api_request_count": len(requests),
            "api_response_count": len(responses),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        browser.close()

    if not second_summary or second_summary["status"] != 200:
        raise RuntimeError("The page-2 UI click did not produce a captured page-2 JSON response")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
