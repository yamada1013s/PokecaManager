#!/usr/bin/env python3
"""Probe the official Pokémon Card mirror filter with one UI interaction.

The checkbox is selected by its observed HTML name (sc_rare_mirror), not by
assuming its visible text is nested in the label. The script records only
resultAPI.php requests/responses. It does not open card details or edit data.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright

SEARCH_URL = "https://www.pokemon-card.com/card-search/"
API_PATH = "/card-search/resultAPI.php"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    api_requests: list[dict] = []
    api_responses: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()

        def on_request(req):
            parsed = urlparse(req.url)
            if parsed.path.endswith(API_PATH):
                api_requests.append({
                    "method": req.method,
                    "url": req.url,
                    "query": parse_qs(parsed.query),
                    "post_data": req.post_data,
                    "resource_type": req.resource_type,
                })

        def on_response(res):
            parsed = urlparse(res.url)
            if parsed.path.endswith(API_PATH):
                api_responses.append({
                    "status": res.status,
                    "url": res.url,
                    "request_method": res.request.method,
                    "content_type": res.headers.get("content-type", ""),
                })

        page.on("request", on_request)
        page.on("response", on_response)
        page.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(4000)

        before = page.evaluate("""() => ({
          title: document.title,
          url: location.href,
          form: (() => {
            const f = document.querySelector('#CardSearchForm');
            return f ? {id:f.id, action:f.action, method:f.method} : null;
          })(),
          filterTogglePresent: !!document.querySelector('#AddFilterArea .AddFilterButton'),
          mirrorInput: (() => {
            const e = document.querySelector('input[name="sc_rare_mirror"]');
            return e ? {name:e.name, type:e.type, value:e.value,
              checked:e.checked, disabled:e.disabled,
              visible:!!(e.offsetWidth || e.offsetHeight || e.getClientRects().length)} : null;
          })()
        })""")
        (out / "before_submit.json").write_text(
            json.dumps(before, ensure_ascii=False, indent=2), encoding="utf-8")

        # The filter panel is collapsed initially on some page loads.
        toggle = page.locator("#AddFilterArea .AddFilterButton")
        if toggle.count() and not page.locator(
            'input[name="sc_rare_mirror"]').is_visible():
            toggle.click()
            page.wait_for_timeout(500)

        checkbox = page.locator('input[type="checkbox"][name="sc_rare_mirror"]')
        checkbox_info = {"found": checkbox.count() == 1}
        if checkbox.count() == 1:
            checkbox_info.update({
                "name": "sc_rare_mirror",
                "visible": checkbox.is_visible(),
                "checked_before": checkbox.is_checked(),
            })
            try:
                checkbox.check(timeout=10000)
                checkbox_info["check_action"] = "playwright_check"
            except Exception as exc:
                checkbox_info["check_error"] = str(exc)[:500]
            page.wait_for_timeout(6000)
            checkbox_info["checked_after"] = checkbox.is_checked()
            checkbox_info["api_request_count_after_toggle"] = len(api_requests)
            checkbox_info["api_requests_after_toggle"] = api_requests[:]
        else:
            checkbox_info["checkbox_count"] = checkbox.count()

        (out / "mirror_checkbox.json").write_text(
            json.dumps(checkbox_info, ensure_ascii=False, indent=2), encoding="utf-8")

        # A checkbox change may itself issue the search request. Never submit a
        # second request if that already happened.
        if len(api_requests) <= 1 and checkbox_info.get("checked_after"):
            submit_info = {
                "submitted_by_script": False,
                "reason": "No dedicated search button exists inside CardSearchForm; "
                          "captured the UI-triggered request if the checkbox caused one.",
                "api_request_count": len(api_requests),
            }
        else:
            submit_info = {
                "submitted_by_script": False,
                "reason": "Checkbox was not successfully enabled or an API request "
                          "was already observed; no additional search was triggered.",
                "api_request_count": len(api_requests),
            }
        (out / "submit_result.json").write_text(
            json.dumps(submit_info, ensure_ascii=False, indent=2), encoding="utf-8")

        (out / "requests.json").write_text(
            json.dumps(api_requests, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "responses.json").write_text(
            json.dumps(api_responses, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "after_toggle.html").write_text(page.content(), encoding="utf-8")
        (out / "after_toggle.txt").write_text(
            page.locator("body").inner_text(), encoding="utf-8")
        browser.close()

    print(json.dumps({
        "page_title": before.get("title"),
        "checkbox": checkbox_info,
        "result_api_requests": len(api_requests),
        "result_api_responses": len(api_responses),
        "output_dir": str(out),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
