# Resumable official Japanese card-master extraction

This separate workflow fetches official detail pages in bounded sequential batches. It never updates the production master CSV or Android assets.

## Safety and operation
- Default batch size: 250; maximum: 300. GitHub Actions job timeout: 30 minutes.
- Sequential requests only, at least 3.5 seconds plus jitter between requests; no concurrency.
- HTTP 403/429 stops immediately. Other request errors are retried up to three times. If unresolved, the current ID remains pending and the next run retries it.
- Each run uploads a cumulative checkpoint artifact named `official-jp-card-master-checkpoint` with 90-day retention. It contains cumulative CSVs, progress metadata, and raw HTML for only the latest batch.
- The checkpoint records a SHA-256 fingerprint of the ordered official ID list. A checkpoint from a different list is rejected.

## First run
1. Open Actions and choose **Extract official Japanese card master (resumable batches)**.
2. Set `discovery_run_id` to `45785216363` (or another verified successful discovery run).
3. Leave `previous_checkpoint_run_id` blank.
4. Keep `batch_size` at `250`.
5. Run, then inspect `batch_summary.json` and `progress.json` in the artifact.

## Resume
1. Copy the run ID of the latest extraction run.
2. Start the same workflow again with the same discovery run ID.
3. Set `previous_checkpoint_run_id` to that latest run ID and keep batch size at 250.
4. The next run resumes at `progress.json`'s `next_index`. If an ID failed, it was not advanced and will be retried.

## Output files
- `cards.csv`: canonical card rows. `card_number` stores a printed collector number only; `legacy_card_code` stores a separate historical identifier such as `DPBP#269`. A legacy code is never copied into `card_number`.
- `card_products.csv`: candidate product/deck links, not confirmed printing relationships.
- `card_campaigns.csv` and `card_purchase_links.csv`: separate relationship types.
- `needs_review.csv`: missing or ambiguous fields.
- `card_fetch_status.csv` and `extraction_errors.csv`: fetch status and request errors.
- `progress.json` and `batch_summary.json`: resumable progress and cumulative counts.
- `raw_html_batch/`: raw HTML for the latest batch only.

## Interpretation caveats
The 23,640 discovered IDs are the current result of the official listing discovery; this does not independently prove that every historical, discontinued, or promotional card appears in that listing. Missing card numbers can be legitimate exceptions (such as basic Energy). A card with a legacy identifier such as `DPBP#269` is marked `legacy_identifier_only`; that identifier is preserved separately and is not treated as a collector number. Missing product links do not prove no product association exists. Image folder codes and product-page links remain candidates until independently validated. Do not import these outputs into the Android app until extraction, reconciliation, and manual audit are complete.

## Tests
```bash
python -m pip install requests beautifulsoup4
python -m unittest discover -s tools/card_master -p "test_*.py"
```
