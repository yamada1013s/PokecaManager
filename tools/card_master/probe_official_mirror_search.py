#!/usr/bin/env python3
"""Probe the official Pokémon Card mirror filter with one UI interaction."""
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
    api_requests: list[dict] = []
    api_responses: list[dict] = []
    filtered_response_capture: dict = {"captured": False}

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()

        def on_request(req):
            parsed = urlparse(req.url)
            if parsed.path.endswith(API_PATH):
                api_requests.append({
                    "method": req.method, "url": req.url,
                    "query": parse_qs(parsed.query), "post_data": req.post_data,
                    "resource_type": req.resource_type,
                })

        def on_response(res):
            parsed = urlparse(res.url)
            if parsed.path.endswith(API_PATH):
                query = parse_qs(parsed.query)
                api_responses.append({
                    "status": res.status, "url": res.url,
                    "request_method": res.request.method,
                    "content_type": res.headers.get("content-type", ""),
                })
                # Capture only the response to the mirror-filtered request.
                # This is the response already requested by the page; do not
                # issue another API call or navigate through result pages.
                if query.get("sc_rare_mirror") == ["1"] and query.get("regulation_sidebar_form") == ["all"]:
                    try:
                        raw = res.body()
                        filtered_response_capture["byte_length"] = len(raw)
                        if len(raw) > MAX_CAPTURE_BYTES:
                            filtered_response_capture["error"] = (
                                f"Response exceeded {MAX_CAPTURE_BYTES} byte capture limit"
                            )
                        else:
                            filtered_response_capture["body"] = json.loads(
                                raw.decode("utf-8-sig")
                            )
                            filtered_response_capture["captured"] = True
                    except Exception as exc:
                        filtered_response_capture["error"] = str(exc)[:500]

        page.on("request", on_request)
        page.on("response", on_response)
        page.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(4000)

        before = page.evaluate("""() => {
          const e=document.querySelector('input[name="sc_rare_mirror"]');
          const r=document.querySelector('select[name="regulation_sidebar_form"]');
          const f=document.querySelector('#CardSearchForm');
          return {
            title:document.title, url:location.href,
            form:f?{id:f.id,action:f.action,method:f.method}:null,
            regulationSelect:r?{value:r.value,options:Array.from(r.options).map(o=>({value:o.value,text:o.textContent.trim()}))}:null,
            filterToggleClass:document.querySelector('#AddFilterArea .AddFilterButton')?.className||null,
            mirrorInput:e?{name:e.name,type:e.type,value:e.value,checked:e.checked,
              disabled:e.disabled,inputVisible:!!(e.offsetWidth||e.offsetHeight||e.getClientRects().length),
              labelVisible:!!(e.closest('label')?.offsetWidth||e.closest('label')?.offsetHeight||
                e.closest('label')?.getClientRects().length),
              labelClass:e.closest('label')?.className||null}:null
          };
        }""")
        (out / "before_submit.json").write_text(
            json.dumps(before, ensure_ascii=False, indent=2), encoding="utf-8")

        # Select the explicitly observed all-regulations option in the actual
        # sidebar control used by resultAPI.php, before enabling the mirror filter.
        regulation = page.locator('select[name="regulation_sidebar_form"]')
        regulation_info = {"found": regulation.count() == 1}
        if regulation.count() == 1:
            regulation_info["value_before"] = regulation.input_value()
            # The site's native select is visually hidden behind a custom
            # dropdown, so Playwright select_option() cannot interact with it.
            # Set the observed option value through the DOM and dispatch the
            # normal bubbling events so the page's UI framework handles it.
            regulation.evaluate("""el => {
              el.value = "all";
              el.dispatchEvent(new Event("input", { bubbles: true }));
              el.dispatchEvent(new Event("change", { bubbles: true }));
            }""")
            page.wait_for_timeout(2000)
            regulation_info["value_after"] = regulation.input_value()
            regulation_info["all_option_selected"] = regulation_info["value_after"] == "all"
            if not regulation_info["all_option_selected"]:
                raise RuntimeError(
                    "Could not switch the hidden regulation select to all; "
                    f"current value is {regulation_info['value_after']!r}"
                )

        toggle = page.locator("#AddFilterArea .AddFilterButton")
        if toggle.count() and "js-active" not in (toggle.get_attribute("class") or ""):
            toggle.click()
            page.wait_for_timeout(500)

        checkbox = page.locator('input[type="checkbox"][name="sc_rare_mirror"]')
        info = {"found": checkbox.count() == 1, "regulation": regulation_info}
        if checkbox.count() == 1:
            label = checkbox.locator("xpath=ancestor::label[1]")
            info.update({
                "name": "sc_rare_mirror",
                "input_visible": checkbox.is_visible(),
                "label_visible": label.is_visible(),
                "checked_before": checkbox.is_checked(),
            })
            try:
                # The input is intentionally visually hidden by the site's
                # custom checkbox CSS; click its visible label instead.
                label.click(timeout=10000)
                info["interaction"] = "visible_custom_checkbox_label_click"
            except Exception as exc:
                info["click_error"] = str(exc)[:500]
            page.wait_for_timeout(6000)
            info["checked_after"] = checkbox.is_checked()
            info["filter_toggle_class_after"] = toggle.get_attribute("class") if toggle.count() else None
            info["api_request_count"] = len(api_requests)
            info["api_requests"] = api_requests[:]
        else:
            info["checkbox_count"] = checkbox.count()

        (out / "mirror_checkbox.json").write_text(
            json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        submit_info = {
            "submitted_by_script": False,
            "reason": "The sidebar regulation select was changed to all, then only the "
                      "visible mirror checkbox label was clicked. No unrelated header "
                      "search button was triggered.",
            "api_request_count_after_toggle": len(api_requests),
            "mirror_parameter_observed": any(
                "sc_rare_mirror" in r.get("query", {}) or
                (r.get("post_data") and "sc_rare_mirror" in r["post_data"])
                for r in api_requests
            ),
            "all_regulations_mirror_request_observed": any(
                r.get("query", {}).get("sc_rare_mirror") == ["1"] and
                r.get("query", {}).get("regulation_sidebar_form") == ["all"]
                for r in api_requests
            ),
            "filtered_response_body_captured": filtered_response_capture.get("captured", False),
        }
        (out / "submit_result.json").write_text(
            json.dumps(submit_info, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "requests.json").write_text(
            json.dumps(api_requests, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "responses.json").write_text(
            json.dumps(api_responses, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "filtered_result.json").write_text(
            json.dumps(filtered_response_capture, ensure_ascii=False, indent=2),
            encoding="utf-8")
        (out / "after_toggle.html").write_text(page.content(), encoding="utf-8")
        (out / "after_toggle.txt").write_text(
            page.locator("body").inner_text(), encoding="utf-8")
        browser.close()

    print(json.dumps({
        "page_title": before.get("title"), "checkbox": info,
        "result_api_requests": len(api_requests),
        "result_api_responses": len(api_responses),
        "filtered_response_body_captured": filtered_response_capture.get("captured", False),
        "output_dir": str(out),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
