#!/usr/bin/env python3
"""Resumable, sequential extraction from browser-rendered official Japanese card pages."""
from __future__ import annotations
import argparse, csv, hashlib, json, random, time
from pathlib import Path
from pilot_official_jp_card_details import DETAIL_URL, USER_AGENT, parse_card, write_csv

FIELDS = {
 "cards.csv":["official_card_id","card_name_ja","card_number","card_number_status","product_link_status","image_url","image_set_code_candidate","rarity_code_candidate","official_detail_url","left_box_text"],
 "card_products.csv":["official_card_id","product_name","product_url","normalized_url","link_path"],
 "card_campaigns.csv":["official_card_id","campaign_name","campaign_url","link_path"],
 "card_purchase_links.csv":["official_card_id","purchase_link_name","purchase_url","normalized_url","link_path"],
 "needs_review.csv":["official_card_id","card_name_ja","review_flags","product_link_count","official_detail_url"],
 "extraction_errors.csv":["official_card_id","error","attempts"],
 "card_fetch_status.csv":["official_card_id","status"],
}
KEYS={"cards.csv":("official_card_id",),"card_products.csv":("official_card_id","normalized_url"),
 "card_campaigns.csv":("official_card_id","campaign_url"),"card_purchase_links.csv":("official_card_id","normalized_url"),
 "needs_review.csv":("official_card_id",),"extraction_errors.csv":("official_card_id","error"),
 "card_fetch_status.csv":("official_card_id",)}

def read_rows(path):
    if not path.exists(): return []
    with path.open(encoding="utf-8-sig",newline="") as f: return list(csv.DictReader(f))

def merge(old,new,keys):
    rows={}
    for row in old+new: rows[tuple(str(row.get(k,"")) for k in keys)]=row
    return list(rows.values())

def load_ids(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        ids=[r["official_card_id"].strip() for r in csv.DictReader(f) if r.get("official_card_id","").strip().isdigit()]
    if not ids or len(ids)!=len(set(ids)): raise ValueError("Official ID list is empty or contains duplicate IDs")
    return ids

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ids-csv",required=True); p.add_argument("--output-dir",required=True)
    p.add_argument("--checkpoint-dir",default=""); p.add_argument("--batch-size",type=int,default=250)
    p.add_argument("--delay",type=float,default=3.5); p.add_argument("--render-wait-ms",type=int,default=8000)
    p.add_argument("--render-timeout-ms",type=int,default=15000)
    a=p.parse_args()
    if not 1<=a.batch_size<=750: p.error("--batch-size must be between 1 and 750")
    if a.delay<3.5: p.error("--delay must be at least 3.5 seconds")
    if not 5000<=a.render_timeout_ms<=30000: p.error("--render-timeout-ms must be between 5000 and 30000")
    ids=load_ids(Path(a.ids_csv)); digest=hashlib.sha256("\\n".join(ids).encode()).hexdigest()
    out=Path(a.output_dir); out.mkdir(parents=True,exist_ok=True)
    raw=out/"raw_rendered_html"; raw.mkdir(exist_ok=True)
    cp=Path(a.checkpoint_dir) if a.checkpoint_dir else None
    progress_file=cp/"progress.json" if cp else None
    prev=json.loads(progress_file.read_text(encoding="utf-8")) if progress_file and progress_file.exists() else {}
    if prev and prev.get("ids_sha256")!=digest: raise ValueError("Checkpoint belongs to a different official ID list")
    start=int(prev.get("next_index",0))
    if not 0<=start<=len(ids): raise ValueError("Checkpoint next_index is outside the ID list")
    batch=ids[start:min(start+a.batch_size,len(ids))]
    data={n:read_rows(cp/n) if cp else [] for n in FIELDS}
    new={n:[] for n in FIELDS}
    next_index=start; stop="batch_completed"; browser_errors=[]
    readiness_waits=[]; readiness_timeouts=0
    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page()
        page.set_extra_http_headers({"User-Agent":USER_AGENT,"Accept":"text/html,application/xhtml+xml"})
        for offset,card_id in enumerate(batch):
            if offset: time.sleep(a.delay+random.uniform(0,.75))
            url=DETAIL_URL.format(card_id=card_id); html=None; error=""; attempts=0
            for attempts in range(1,4):
                try:
                    response=page.goto(url,wait_until="domcontentloaded",timeout=60000)
                    status=response.status if response else 0
                    if status in (403,429):
                        error=f"HTTP {status}; stopped safely"; stop=f"http_{status}"
                        break
                    if status>=400: raise RuntimeError(f"HTTP {status}")
                    ready_started=time.monotonic()
                    try:
                        page.wait_for_function(
                            """() => {
                                const title = document.querySelector("h1");
                                const box = document.querySelector(".LeftBox");
                                const image = box && box.querySelector("img[src*='/card_images/large/']");
                                const subtext = box && box.querySelector(".subtext");
                                return !!(title && title.textContent.trim() && image && image.getAttribute("src") && subtext);
                            }""",
                            timeout=a.render_timeout_ms,
                        )
                    except PlaywrightTimeoutError:
                        readiness_timeouts += 1
                        # Keep the HTML for diagnosis; the parser will flag missing fields.
                    readiness_waits.append(round((time.monotonic()-ready_started)*1000))
                    html=page.content()
                    break
                except (PlaywrightTimeoutError,RuntimeError,Exception) as exc:
                    error=f"{type(exc).__name__}: {exc}"
                    if attempts<3: time.sleep(min(30,5*attempts))
            if html is None:
                new["extraction_errors.csv"].append({"official_card_id":card_id,"error":error,"attempts":attempts})
                new["card_fetch_status.csv"].append({"official_card_id":card_id,"status":"pending_retry"})
                browser_errors.append({"official_card_id":card_id,"error":error})
                if stop=="batch_completed": stop="render_or_request_error"
                break
            (raw/f"{card_id}.html").write_text(html,encoding="utf-8")
            card,products,campaigns,purchases,flags=parse_card(card_id,html)
            new["cards.csv"].append(card); new["card_products.csv"].extend(products)
            new["card_campaigns.csv"].extend(campaigns); new["card_purchase_links.csv"].extend(purchases)
            if flags:
                new["needs_review.csv"].append({"official_card_id":card_id,"card_name_ja":card["card_name_ja"],
                 "review_flags":";".join(flags),"product_link_count":len(products),"official_detail_url":card["official_detail_url"]})
            new["card_fetch_status.csv"].append({"official_card_id":card_id,"status":"fetched_rendered"})
            next_index=start+offset+1
            if stop.startswith("http_"): break
        browser.close()
    for name,fields in FIELDS.items(): write_csv(out/name,merge(data[name],new[name],KEYS[name]),fields)
    progress={"total_ids":len(ids),"next_index":next_index,"ids_sha256":digest,
      "last_batch_start_index":start,"last_batch_end_index_exclusive":next_index,
      "last_batch_requested":len(batch),"last_batch_fetched":len(new["cards.csv"]),
      "complete":next_index==len(ids),"stopped_reason":stop}
    (out/"progress.json").write_text(json.dumps(progress,ensure_ascii=False,indent=2),encoding="utf-8")
    summary={**progress,"total_cards_rows":len(read_rows(out/"cards.csv")),
      "product_relationship_rows":len(read_rows(out/"card_products.csv")),
      "campaign_relationship_rows":len(read_rows(out/"card_campaigns.csv")),
      "purchase_link_rows":len(read_rows(out/"card_purchase_links.csv")),
      "needs_review_rows":len(read_rows(out/"needs_review.csv")),
      "error_rows":len(read_rows(out/"extraction_errors.csv")),
      "render_wait_strategy":"Wait for non-empty h1, card image URL, and .LeftBox .subtext; no fixed sleep",
      "render_timeout_ms":a.render_timeout_ms,
      "readiness_wait_total_ms":sum(readiness_waits),
      "readiness_wait_average_ms":round(sum(readiness_waits)/len(readiness_waits),1) if readiness_waits else 0,
      "readiness_wait_max_ms":max(readiness_waits) if readiness_waits else 0,
      "readiness_timeout_count":readiness_timeouts,
      "request_policy":"One browser page; sequential only; >=3.5 seconds plus jitter between cards; stop immediately on HTTP 403/429",
      "scope_note":"Rendered-page research extraction only. Does not modify production master CSV or Android assets.",
      "errors_this_batch":browser_errors}
    (out/"batch_summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    return 0
if __name__=="__main__": raise SystemExit(main())
