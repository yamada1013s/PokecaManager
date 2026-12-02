#!/usr/bin/env python3
"""Collect all mirror-filtered listing pages through the official UI only."""
from __future__ import annotations
import argparse, json, time
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright

SEARCH_URL = "https://www.pokemon-card.com/card-search/"
API_PATH = "/card-search/resultAPI.php"
EXPECTED_HITS = 943
EXPECTED_PAGES = 25
PAGE_DELAY_MS = 4500
RESPONSE_TIMEOUT_MS = 20000
MAX_CAPTURE_BYTES = 2 * 1024 * 1024

def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    requests, responses, captures = [], [], {}
    blocked_status = None

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()

        def on_request(req):
            parsed = urlparse(req.url)
            if parsed.path.endswith(API_PATH):
                requests.append({"method": req.method, "url": req.url,
                    "query": parse_qs(parsed.query), "resource_type": req.resource_type})

        def on_response(res):
            nonlocal blocked_status
            parsed = urlparse(res.url)
            if not parsed.path.endswith(API_PATH):
                return
            query = parse_qs(parsed.query)
            responses.append({"status": res.status, "url": res.url, "query": query,
                "content_type": res.headers.get("content-type", "")})
            if res.status in (403, 429):
                blocked_status = res.status
            if query.get("regulation_sidebar_form") != ["all"] or query.get("sc_rare_mirror") != ["1"]:
                return
            capture = {"request_url": res.url, "status": res.status}
            try:
                raw = res.body()
                capture["byte_length"] = len(raw)
                if len(raw) > MAX_CAPTURE_BYTES:
                    capture["error"] = "Response exceeded 2 MiB capture limit"
                else:
                    body = json.loads(raw.decode("utf-8-sig"))
                    capture.update({"body": body, "captured": True})
                    page_no = body.get("thisPage")
                    if isinstance(page_no, int):
                        captures[page_no] = capture
            except Exception as exc:
                capture.update({"error": str(exc)[:500], "captured": False})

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
        if regulation.input_value() != "all":
            raise RuntimeError("Could not select all regulations")

        toggle = page.locator("#AddFilterArea .AddFilterButton")
        if toggle.count() and "js-active" not in (toggle.get_attribute("class") or ""):
            toggle.click()
            page.wait_for_timeout(500)
        checkbox = page.locator('input[type="checkbox"][name="sc_rare_mirror"]')
        if checkbox.count() != 1:
            raise RuntimeError("Could not find the unique mirror checkbox")
        if not checkbox.is_checked():
            checkbox.locator("xpath=ancestor::label[1]").click(timeout=10000)

        # The mirror-filter dropdown can remain open after selecting the checkbox
        # and intercept pointer events over the pagination controls. Close it
        # through the same visible UI toggle before navigating pages.
        if "js-active" in (toggle.get_attribute("class") or ""):
            toggle.click(timeout=10000)
            page.wait_for_timeout(500)

        deadline = time.monotonic() + RESPONSE_TIMEOUT_MS / 1000
        while 1 not in captures and time.monotonic() < deadline and blocked_status is None:
            page.wait_for_timeout(250)
        if blocked_status is not None:
            raise RuntimeError(f"Official site returned HTTP {blocked_status}; stopping immediately")
        first = captures.get(1)
        if not first or first["status"] != 200:
            raise RuntimeError("Could not capture a successful first-page response")
        if first["body"].get("hitCnt") != EXPECTED_HITS or first["body"].get("maxPage") != EXPECTED_PAGES:
            raise RuntimeError("Search result count/pages changed from 943/25; stop for review")

        summaries, all_ids = [], []
        for target_page in range(1, EXPECTED_PAGES + 1):
            if target_page == 1:
                body = first["body"]
            else:
                page.wait_for_timeout(PAGE_DELAY_MS)
                if blocked_status is not None:
                    raise RuntimeError(f"Official site returned HTTP {blocked_status}; stopping immediately")
                next_control = page.locator("nav.Pagination .next")
                if next_control.count() != 1:
                    raise RuntimeError(f"Could not find next-page UI at page {target_page - 1}")
                next_control.click(timeout=10000)
                deadline = time.monotonic() + RESPONSE_TIMEOUT_MS / 1000
                while target_page not in captures and time.monotonic() < deadline and blocked_status is None:
                    page.wait_for_timeout(250)
                if blocked_status is not None:
                    raise RuntimeError(f"Official site returned HTTP {blocked_status}; stopping immediately")
                capture = captures.get(target_page)
                if not capture:
                    raise RuntimeError(f"No page-{target_page} response after UI next click")
                if capture["status"] != 200:
                    raise RuntimeError(f"Page {target_page} returned HTTP {capture['status']}; stopping")
                body = capture["body"]

            if body.get("thisPage") != target_page:
                raise RuntimeError(f"Expected page {target_page}, got {body.get('thisPage')}")
            if body.get("hitCnt") != EXPECTED_HITS or body.get("maxPage") != EXPECTED_PAGES:
                raise RuntimeError(f"Search metadata changed on page {target_page}")
            cards = body.get("cardList") or []
            start, end = (target_page - 1) * 39 + 1, min(target_page * 39, EXPECTED_HITS)
            if body.get("cardStart") != start or body.get("cardEnd") != end or len(cards) != end - start + 1:
                raise RuntimeError(f"Unexpected card range/count on page {target_page}")
            write_json(out / f"page_{target_page:02d}.json", body)
            ids = [str(c["cardID"]) for c in cards if c.get("cardID") is not None]
            all_ids.extend(ids)
            summaries.append({"page": target_page, "status": 200, "cardStart": start,
                "cardEnd": end, "cardListCount": len(cards),
                "firstCard": cards[0] if cards else None, "lastCard": cards[-1] if cards else None})

        duplicates = sorted({x for x in all_ids if all_ids.count(x) > 1})
        summary = {"regulation": "all", "mirror_filter": True, "expected_hit_count": EXPECTED_HITS,
            "expected_pages": EXPECTED_PAGES, "pages_captured": len(summaries),
            "records_captured": len(all_ids), "unique_card_ids": len(set(all_ids)),
            "duplicate_card_ids": duplicates, "all_pages_successful": len(summaries) == EXPECTED_PAGES,
            "pages": summaries, "api_request_count": len(requests), "api_response_count": len(responses),
            "blocked_status": blocked_status}
        write_json(out / "summary.json", summary)
        write_json(out / "requests.json", requests)
        write_json(out / "responses.json", responses)
        browser.close()

    if len(summaries) != EXPECTED_PAGES or len(all_ids) != EXPECTED_HITS or len(set(all_ids)) != EXPECTED_HITS:
        raise RuntimeError("Listing collection failed completeness/uniqueness checks")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
