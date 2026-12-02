#!/usr/bin/env python3
"""Inspect the official Pokémon Card search page's mirror checkbox request.

Visits one search page, enables the mirror-only checkbox, and submits one
search. It records DOM/form metadata and request/response metadata only.
No card detail pages, bulk requests, images, or master files are accessed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

SEARCH_URL = "https://www.pokemon-card.com/card-search/"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    requests_seen: list[dict] = []
    responses_seen: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.on("request", lambda req: requests_seen.append({
            "method": req.method,
            "url": req.url,
            "resource_type": req.resource_type,
            "post_data": req.post_data,
            "headers": {k: v for k, v in req.headers.items()
                        if k.lower() in ("content-type", "referer")},
        }))
        page.on("response", lambda res: responses_seen.append({
            "status": res.status,
            "url": res.url,
            "request_method": res.request.method,
            "content_type": res.headers.get("content-type", ""),
        }))

        page.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(4000)

        page_info = page.evaluate("""() => ({
          title: document.title,
          url: location.href,
          forms: [...document.forms].map((f, i) => ({
            index: i, id: f.id, name: f.name, method: f.method,
            action: f.action,
            controls: [...f.elements].map(e => ({
              tag: e.tagName, type: e.type || "", name: e.name || "",
              id: e.id || "", value: e.value || "",
              checked: !!e.checked,
              label: e.labels ? [...e.labels].map(l => l.innerText.trim()) : []
            }))
          })),
          mirrorTextMatches: [...document.querySelectorAll('label,span,div,p,li')]
            .filter(e => e.children.length < 4 &&
              (e.innerText || '').includes('ミラー仕様のカード'))
            .slice(0, 15).map(e => ({
              tag: e.tagName, text: (e.innerText || '').trim().slice(0, 200),
              html: e.outerHTML.slice(0, 1000)
            }))
        })""")
        (out / "before_submit.json").write_text(
            json.dumps(page_info, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "search_page.html").write_text(
            page.content(), encoding="utf-8")

        checkbox_info = page.evaluate("""() => {
          const labels = [...document.querySelectorAll('label')];
          const label = labels.find(l => (l.innerText || '').includes('ミラー仕様のカード'));
          if (label) {
            const input = label.control || label.querySelector('input[type=checkbox]') ||
              (label.htmlFor ? document.getElementById(label.htmlFor) : null);
            if (input && input.type === 'checkbox') {
              input.checked = true;
              input.dispatchEvent(new Event('input', {bubbles:true}));
              input.dispatchEvent(new Event('change', {bubbles:true}));
              return {found:true, method:'label', label:label.innerText.trim(),
                name:input.name, id:input.id, value:input.value, checked:input.checked};
            }
          }
          const candidates = [...document.querySelectorAll('input[type=checkbox]')];
          const match = candidates.find(input => {
            const context = input.closest('li,div,p,dd,dt') || input.parentElement;
            return context && (context.innerText || '').includes('ミラー仕様のカード');
          });
          if (match) {
            match.checked = true;
            match.dispatchEvent(new Event('input', {bubbles:true}));
            match.dispatchEvent(new Event('change', {bubbles:true}));
            return {found:true, method:'ancestor', name:match.name, id:match.id,
              value:match.value, checked:match.checked,
              context:(match.parentElement.innerText || '').trim().slice(0,200)};
          }
          return {found:false, checkboxCount:candidates.length};
        }""")
        (out / "mirror_checkbox.json").write_text(
            json.dumps(checkbox_info, ensure_ascii=False, indent=2), encoding="utf-8")

        if not checkbox_info.get("found"):
            (out / "error.txt").write_text(
                "Could not identify the mirror checkbox from its visible Japanese label. "
                "No search was submitted. Inspect search_page.html and before_submit.json.",
                encoding="utf-8")
        else:
            submit_result = page.evaluate("""() => {
              const inputs = [...document.querySelectorAll('input[type=checkbox]')];
              const mirror = inputs.find(input => {
                const context = input.closest('li,div,p,dd,dt') || input.parentElement;
                return context && (context.innerText || '').includes('ミラー仕様のカード');
              });
              const form = mirror && mirror.form;
              if (!form) return {submitted:false, reason:'mirror checkbox has no form'};
              const controls = [...form.querySelectorAll(
                'button, input[type=submit], input[type=button]')];
              const target = controls.find(c =>
                ((c.innerText || c.value || '').trim()).includes('検索'));
              if (!target) return {submitted:false, reason:'search button not found',
                formId:form.id, action:form.action, method:form.method};
              target.click();
              return {submitted:true, formId:form.id, action:form.action,
                method:form.method, buttonText:(target.innerText || target.value || '').trim()};
            }""")
            (out / "submit_result.json").write_text(
                json.dumps(submit_result, ensure_ascii=False, indent=2), encoding="utf-8")
            if submit_result.get("submitted"):
                page.wait_for_timeout(7000)
                (out / "after_submit.html").write_text(
                    page.content(), encoding="utf-8")
                (out / "after_submit.txt").write_text(
                    page.locator("body").inner_text(), encoding="utf-8")

        (out / "requests.json").write_text(
            json.dumps(requests_seen, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "responses.json").write_text(
            json.dumps(responses_seen, ensure_ascii=False, indent=2), encoding="utf-8")
        browser.close()

    print(json.dumps({
        "page_title": page_info.get("title"),
        "mirror_checkbox": checkbox_info,
        "request_count": len(requests_seen),
        "response_count": len(responses_seen),
        "output_dir": str(out),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
