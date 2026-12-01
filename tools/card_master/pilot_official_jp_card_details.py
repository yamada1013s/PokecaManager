#!/usr/bin/env python3
"""Fetch a small, rate-limited pilot of official Japanese card detail pages."""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import time
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.pokemon-card.com"
DETAIL_URL = BASE_URL + "/card-search/details.php/card/{card_id}/regu/all"
USER_AGENT = "PokecaManager-card-master-pilot/1.0 (careful sequential research)"
PRODUCT_PATH = re.compile(r"/(?:products?/|ex/|special/|event/)", re.I)
PRODUCT_LABEL = re.compile(r"(拡張パック|強化拡張パック|コンセプトパック|ハイクラスパック|スターター|デッキ|プロモ|商品|セット|BOX|ボックス|パック)", re.I)
CAMPAIGN_LABEL = re.compile(r"(キャンペーン|発売記念|campaign)", re.I)
PURCHASE_LABEL = re.compile(r"(購入はこちら|購入する|購入|オンラインショップ|販売ページ)", re.I)
ILLUSTRATOR_QUERY = re.compile(r"(?:[?&])(?:regulation_illust|illust)=", re.I)

def normalize_url(url: str) -> str:
    from urllib.parse import urlsplit, urlunsplit
    parts = urlsplit(url)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", parts.query, ""))

# Official card numbers include ordinary numeric denominators (008 / 096)
# and promotional set codes (178 / BW-P). Do not require digits on both sides.
CARD_NUMBER = re.compile(
    r"(?<![A-Z0-9])(\d{1,3}\s*/\s*(?:\d{1,3}|[A-Z]{1,5}(?:-[A-Z0-9]{1,5})?))(?![A-Z0-9])",
    re.I,
)


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def parse_card(card_id: str, html: str) -> tuple[dict, list[dict], list[dict], list[dict], list[str]]:
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    name = clean(h1.get_text(" ", strip=True)) if h1 else ""
    left = soup.select_one(".LeftBox")
    left_text = clean(left.get_text(" ", strip=True)) if left else ""
    number_match = CARD_NUMBER.search(left_text)
    number = re.sub(r"\s*/\s*", " / ", number_match.group(1)) if number_match else ""
    # DP-era cards may show a DPBP identifier instead of a modern collector number.
    # Keep this legacy identifier in its own field; it is not a card number.
    legacy_match = re.search(r"\b(DPBP\s*#\s*[A-Z0-9-]+)", left_text, re.I)
    legacy_code = re.sub(r"\s+", "", legacy_match.group(1)).upper() if legacy_match else ""

    image = None
    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src") or ""
        alt = clean(img.get("alt", ""))
        if src and ((name and alt == name) or "/card_images/large/" in src):
            image = urljoin(BASE_URL, src)
            break
    image_path = image or ""
    code_match = re.search(r"/card_images/large/([^/]+)/", image_path)
    set_code = code_match.group(1) if code_match else ""

    rarity = ""
    for img in soup.select("img[src*='/rarity/']"):
        src = img.get("src", "")
        match = re.search(r"/rarity/([^/?#]+)", src)
        if match:
            rarity = match.group(1).rsplit(".", 1)[0]
            break

    # Separate product/deck links from campaigns and illustrator-search links.
    # Deduplicate equivalent product URLs while retaining the first source label.
    products = []
    campaigns = []
    purchases = []
    seen_products = set()
    seen_campaigns = set()
    seen_purchases = set()
    for a in soup.find_all("a", href=True):
        label = clean(a.get_text(" ", strip=True))
        href = (a.get("href") or "").strip()
        url = urljoin(BASE_URL, href)
        if not label or ILLUSTRATOR_QUERY.search(href):
            continue
        # Purchase destinations are separate from campaigns and product relationships.
        if PURCHASE_LABEL.search(label) and ("購入" in label or "pokemoncenter-online.com" in url.lower()):
            key = normalize_url(url)
            if key not in seen_purchases:
                seen_purchases.add(key)
                purchases.append({"official_card_id": card_id, "purchase_link_name": label,
                                  "purchase_url": url, "normalized_url": key, "link_path": href})
            continue
        # utm_campaign is a tracking parameter, not evidence of a campaign.
        if CAMPAIGN_LABEL.search(label):
            key = normalize_url(url)
            if key not in seen_campaigns:
                seen_campaigns.add(key)
                campaigns.append({
                    "official_card_id": card_id,
                    "campaign_name": label,
                    "campaign_url": url,
                    "link_path": href,
                })
            continue
        if not (PRODUCT_PATH.search(href) or PRODUCT_LABEL.search(label)):
            continue
        key = normalize_url(url)
        if key in seen_products:
            continue
        seen_products.add(key)
        products.append({
            "official_card_id": card_id,
            "product_name": label,
            "product_url": url,
            "normalized_url": key,
            "link_path": href,
        })

    card = {
        "official_card_id": card_id,
        "card_name_ja": name,
        "card_number": number,
        "card_number_status": "found" if number else ("legacy_identifier_only" if legacy_code else "not_found_in_left_box"),
        "legacy_card_code": legacy_code,
        "legacy_card_code_status": "found" if legacy_code else "not_found_in_left_box",
        "image_url": image or "",
        "image_set_code_candidate": set_code,
        "rarity_code_candidate": rarity,
        "official_detail_url": DETAIL_URL.format(card_id=card_id),
        "left_box_text": left_text,
    }
    review = []
    if not name:
        review.append("card_name_missing")
    if not number and not legacy_code:
        # This is a review status, not proof that the source data is invalid:
        # some cards (for example basic Energy) may have no printed card number.
        review.append("card_number_missing_or_exception")
    if not image:
        review.append("card_image_missing")
    if not set_code:
        review.append("image_set_code_missing")
    if len(products) == 0:
        # No link on the detail page does not mean the card has no product
        # association; it means this page did not expose a candidate link.
        review.append("product_link_not_found_on_detail_page")
    elif len(products) > 1:
        review.append("multiple_product_links_review")
    return card, products, campaigns, purchases, review


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ids-csv", required=True)
    parser.add_argument("--output-dir", default="build/official-jp-detail-pilot")
    parser.add_argument("--max-cards", type=int, default=20)
    parser.add_argument("--delay", type=float, default=3.5)
    args = parser.parse_args()
    if not 20 <= args.max_cards <= 50:
        parser.error("--max-cards must be between 20 and 50")
    if args.delay < 3.0:
        parser.error("--delay must be at least 3 seconds")

    out = Path(args.output_dir)
    raw_dir = out / "raw_html"
    raw_dir.mkdir(parents=True, exist_ok=True)
    with Path(args.ids_csv).open(encoding="utf-8-sig", newline="") as f:
        ids = [row["official_card_id"].strip() for row in csv.DictReader(f)
               if row.get("official_card_id", "").strip().isdigit()]
    if len(ids) < args.max_cards:
        raise SystemExit(f"Need at least {args.max_cards} IDs; found {len(ids)}")

    indexes = sorted({round(i * (len(ids) - 1) / (args.max_cards - 1))
                      for i in range(args.max_cards)})
    sample_ids = [ids[i] for i in indexes]
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT,
                            "Accept": "text/html,application/xhtml+xml"})
    cards, products, campaigns, purchases, reviews = [], [], [], [], []
    errors = []
    for index, card_id in enumerate(sample_ids):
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
        card, card_products, card_campaigns, card_purchases, flags = parse_card(card_id, html)
        cards.append(card)
        products.extend(card_products)
        campaigns.extend(card_campaigns)
        purchases.extend(card_purchases)
        if flags:
            reviews.append({
                "official_card_id": card_id,
                "card_name_ja": card["card_name_ja"],
                "review_flags": ";".join(flags),
                "product_link_count": len(card_products),
                "official_detail_url": card["official_detail_url"],
            })

    write_csv(out / "cards_pilot.csv", cards, [
        "official_card_id", "card_name_ja", "card_number", "card_number_status",
        "legacy_card_code", "legacy_card_code_status", "image_url", "image_set_code_candidate", "rarity_code_candidate",
        "official_detail_url", "left_box_text"])
    write_csv(out / "card_products_pilot.csv", products, [
        "official_card_id", "product_name", "product_url", "normalized_url", "link_path"])
    write_csv(out / "card_campaigns_pilot.csv", campaigns, [
        "official_card_id", "campaign_name", "campaign_url", "link_path"])
    write_csv(out / "card_purchase_links_pilot.csv", purchases, [
        "official_card_id", "purchase_link_name", "purchase_url", "normalized_url", "link_path"])
    write_csv(out / "needs_review_pilot.csv", reviews, [
        "official_card_id", "card_name_ja", "review_flags",
        "product_link_count", "official_detail_url"])
    summary = {
        "requested_count": len(sample_ids),
        "fetched_count": len(cards),
        "sampled_ids": sample_ids,
        "product_relationship_rows": len(products),
        "campaign_relationship_rows": len(campaigns),
        "purchase_link_rows": len(purchases),
        "needs_review_rows": len(reviews),
        "errors": errors,
        "request_policy": "Sequential; >=3 seconds between requests; no concurrency; stop on HTTP 403/429",
        "scope_note": "Pilot only. No production master CSV or Android assets are created or modified.",
    }
    (out / "pilot_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
