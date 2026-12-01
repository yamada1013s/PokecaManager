#!/usr/bin/env python3
"""Resumable, sequential extraction of official Japanese Pokémon card details."""
from __future__ import annotations
import argparse, csv, hashlib, json, random, time
from pathlib import Path
import requests
from pilot_official_jp_card_details import DETAIL_URL, USER_AGENT, parse_card, write_csv

FIELDS = {
 "cards.csv":["official_card_id","card_name_ja","card_number","card_number_status","legacy_card_code","legacy_card_code_status","image_url","image_set_code_candidate","rarity_code_candidate","official_detail_url","left_box_text"],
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

def remove_resolved_errors(errors, fetch_status):
    """Drop historical error records for IDs whose latest checkpoint status is fetched."""
    fetched = {r.get("official_card_id", "") for r in fetch_status if r.get("status") == "fetched"}
    return [r for r in errors if r.get("official_card_id", "") not in fetched]

def load_ids(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        ids=[r["official_card_id"].strip() for r in csv.DictReader(f) if r.get("official_card_id","").strip().isdigit()]
    if not ids or len(ids)!=len(set(ids)): raise ValueError("Official ID list is empty or contains duplicate IDs")
    return ids

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ids-csv",required=True); p.add_argument("--output-dir",required=True)
    p.add_argument("--checkpoint-dir",default=""); p.add_argument("--batch-size",type=int,default=250)
    p.add_argument("--delay",type=float,default=3.5); a=p.parse_args()
    if not 1<=a.batch_size<=300: p.error("--batch-size must be between 1 and 300")
    if a.delay<3.5: p.error("--delay must be at least 3.5 seconds")
    ids=load_ids(Path(a.ids_csv)); digest=hashlib.sha256("\n".join(ids).encode()).hexdigest()
    out=Path(a.output_dir); out.mkdir(parents=True,exist_ok=True)
    raw=out/"raw_html_batch"; raw.mkdir(exist_ok=True)
    cp=Path(a.checkpoint_dir) if a.checkpoint_dir else None
    progress_file=cp/"progress.json" if cp else None
    prev=json.loads(progress_file.read_text(encoding="utf-8")) if progress_file and progress_file.exists() else {}
    if prev and prev.get("ids_sha256")!=digest: raise ValueError("Checkpoint belongs to a different official ID list")
    start=int(prev.get("next_index",0))
    if not 0<=start<=len(ids): raise ValueError("Checkpoint next_index is outside the ID list")
    batch=ids[start:min(start+a.batch_size,len(ids))]
    data={n:read_rows(cp/n) if cp else [] for n in FIELDS}
    new={n:[] for n in FIELDS}
    session=requests.Session(); session.headers.update({"User-Agent":USER_AGENT,"Accept":"text/html,application/xhtml+xml"})
    next_index=start; stop="batch_completed"
    for offset,card_id in enumerate(batch):
        if offset: time.sleep(a.delay+random.uniform(0,.75))
        response=None; error=""; attempts=0
        for attempts in range(1,4):
            try:
                response=session.get(DETAIL_URL.format(card_id=card_id),timeout=(15,45))
                if response.status_code in (403,429):
                    error=f"HTTP {response.status_code}; stopped safely"; stop=f"http_{response.status_code}"; break
                response.raise_for_status(); break
            except requests.RequestException as exc:
                error=f"{type(exc).__name__}: {exc}"
                if attempts<3: time.sleep(2**attempts)
        if response is None or not response.ok:
            new["extraction_errors.csv"].append({"official_card_id":card_id,"error":error,"attempts":attempts})
            new["card_fetch_status.csv"].append({"official_card_id":card_id,"status":"pending_retry"})
            if stop=="batch_completed": stop="request_error"
            break
        response.encoding=response.apparent_encoding or response.encoding
        (raw/f"{card_id}.html").write_text(response.text,encoding="utf-8")
        card,products,campaigns,purchases,flags=parse_card(card_id,response.text)
        new["cards.csv"].append(card); new["card_products.csv"].extend(products)
        new["card_campaigns.csv"].extend(campaigns); new["card_purchase_links.csv"].extend(purchases)
        if flags:
            new["needs_review.csv"].append({"official_card_id":card_id,"card_name_ja":card["card_name_ja"],
             "review_flags":";".join(flags),"product_link_count":len(products),"official_detail_url":card["official_detail_url"]})
        new["card_fetch_status.csv"].append({"official_card_id":card_id,"status":"fetched"})
        next_index=start+offset+1
    merged = {name: merge(data[name], new[name], KEYS[name]) for name in FIELDS}
    # A successful retry supersedes a stale error row retained in the checkpoint.
    merged["extraction_errors.csv"] = remove_resolved_errors(
        merged["extraction_errors.csv"], merged["card_fetch_status.csv"])
    for name,fields in FIELDS.items(): write_csv(out/name,merged[name],fields)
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
      "request_policy":"Sequential; >=3.5 seconds plus jitter; no concurrency; stop on HTTP 403/429",
      "scope_note":"Research extraction only. Does not modify production master CSV or Android assets."}
    (out/"batch_summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    return 0

if __name__=="__main__": raise SystemExit(main())
