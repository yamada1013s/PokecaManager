#!/usr/bin/env python3
"""Audit links on selected official Japanese Pokémon card detail pages."""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.pokemon-card.com"
DETAIL_URL = BASE_URL + "/card-search/details.php/card/{card_id}/regu/all"
DEFAULT_IDS = ["1", "21079", "27010", "28366", "46567"]
USER_AGENT = "PokecaManager-product-link-audit/1.0 (careful sequential research)"
PRODUCT_PATH = re.compile(r"/(?:products?/|ex/|special/|event/)", re.I)
PRODUCT_LABEL = re.compile(
    r"(拡張パック|強化拡張パック|コンセプトパック|ハイクラスパック|"
    r"スターター|デッキ|プロモ|キャンペーン|商品|セット|BOX|ボックス|パック)", re.I
)

def clean(value: str) -> str:
    return re.sub(r"\\s+", " ", value or "").strip()

def normalize_url(url: str) -> str:
    parts = urlsplit(url)
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query, ""))

def classify(label: str, href: str) -> str:
    value = f"{label} {href}"
    if re.search(r"(?:[?&])(?:regulation_illust|illust)=", href, re.I):
        return "illustrator_search"
    if re.search(r"キャンペーン|発売記念|campaign", value, re.I):
        return "campaign"
    if re.search(r"プロモ|promo", value, re.I):
        return "promotion"
    if re.search(r"スターター|デッキ|構築", value, re.I):
        return "deck_or_starter"
    if re.search(r"拡張パック|強化拡張パック|ハイクラスパック|コンセプトパック|パック", value, re.I):
        return "booster_or_pack"
    if PRODUCT_PATH.search(href):
        return "product_page_unclassified"
    if PRODUCT_LABEL.search(label):
        return "product_or_set_unclassified"
    return "other"

def audit_page(card_id: str, html: str) -> tuple[list[dict], dict]:
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    name = clean(h1.get_text(" ", strip=True)) if h1 else ""
    left = soup.select_one(".LeftBox")
    rows = []
    seen = set()
    all_anchor_count = len(soup.find_all("a", href=True))
    left_anchors = left.find_all("a", href=True) if left else []
    for scope, anchors in (("left_box", left_anchors), ("whole_page_candidate", soup.find_all("a", href=True))):
        for a in anchors:
            href = (a.get("href") or "").strip()
            label = clean(a.get_text(" ", strip=True))
            if not href:
                continue
            absolute = urljoin(BASE_URL, href)
            if scope == "whole_page_candidate" and not (PRODUCT_PATH.search(href) or PRODUCT_LABEL.search(label)):
                continue
            key = (scope, label, absolute)
            if key in seen:
                continue
            seen.add(key)
            parent = a.parent
            context = clean(parent.get_text(" ", strip=True))[:300] if parent else ""
            rows.append({
                "official_card_id": card_id,
                "card_name_ja": name,
                "anchor_scope": scope,
                "anchor_text": label,
                "link_path": href,
                "product_url": absolute,
                "normalized_url": normalize_url(absolute),
                "link_classification_candidate": classify(label, href),
                "parent_context": context,
            })
    summary = {
        "official_card_id": card_id,
        "card_name_ja": name,
        "left_box_found": left is not None,
        "left_box_anchor_count": len(left_anchors),
        "whole_page_anchor_count": all_anchor_count,
        "candidate_link_count": sum(1 for row in rows if row["anchor_scope"] == "whole_page_candidate"),
    }
    return rows, summary

def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--card-ids", default=",".join(DEFAULT_IDS),
                        help="Comma-separated official card IDs; defaults to the five investigation targets")
    parser.add_argument("--output-dir", default="build/official-product-link-audit")
    parser.add_argument("--delay", type=float, default=3.5)
    args = parser.parse_args()
    ids = [value.strip() for value in args.card_ids.split(",") if value.strip()]
    if not ids or any(not value.isdigit() for value in ids):
        parser.error("--card-ids must contain numeric IDs")
    if len(ids) > 10:
        parser.error("At most 10 IDs are allowed per run")
    if len(set(ids)) != len(ids):
        parser.error("--card-ids must not contain duplicates")
    if args.delay < 3.0:
        parser.error("--delay must be at least 3 seconds")

    out = Path(args.output_dir)
    raw_dir = out / "raw_html"
    raw_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"})
    rows, summaries, errors = [], [], []
    for index, card_id in enumerate(ids):
        if index:
            time.sleep(args.delay + random.uniform(0, 0.75))
        url = DETAIL_URL.format(card_id=card_id)
        try:
            response = session.get(url, timeout=(15, 45))
        except requests.RequestException as exc:
            errors.append({"official_card_id": card_id, "error": str(exc)})
            break
        if response.status_code in (403, 429):
            errors.append({"official_card_id": card_id,
                           "error": f"HTTP {response.status_code}; stopped safely"})
            break
        response.raise_for_status()
        response.encoding = response.apparent_encoding or response.encoding
        html = response.text
        (raw_dir / f"{card_id}.html").write_text(html, encoding="utf-8")
        page_rows, summary = audit_page(card_id, html)
        rows.extend(page_rows)
        summaries.append(summary)

    write_csv(out / "detail_link_audit.csv", rows, [
        "official_card_id", "card_name_ja", "anchor_scope", "anchor_text",
        "link_path", "product_url", "normalized_url",
        "link_classification_candidate", "parent_context"])
    result = {
        "requested_ids": ids,
        "fetched_count": len(summaries),
        "page_summaries": summaries,
        "audit_rows": len(rows),
        "errors": errors,
        "request_policy": "Sequential; >=3 seconds between requests; no concurrency; stop on HTTP 403/429",
        "classification_note": "Heuristic candidates for human review; not authoritative product/printing relationships.",
        "scope_note": "Investigation only. No production master CSV or Android assets are created or modified."
    }
    (out / "audit_summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if errors else 0

if __name__ == "__main__":
    raise SystemExit(main())
