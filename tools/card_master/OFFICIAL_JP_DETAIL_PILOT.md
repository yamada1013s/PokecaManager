# Official Japanese card detail extraction pilot

This is a bounded validation run, not the production card-master rebuild.

## What it does

- Downloads the already completed official-jp-card-discovery artifact.
- Selects 20-50 IDs spread across the full discovered ID list (recommended: 20).
- Fetches detail pages sequentially, with at least 3.5 seconds between requests plus jitter.
- Saves raw HTML and five reviewable CSVs:
  - cards_pilot.csv: one row per official card ID
  - card_products_pilot.csv: candidate product/deck/promotion links; equivalent URLs differing only by trailing slash are deduplicated
  - card_campaigns_pilot.csv: campaign links kept separate from products
  - card_purchase_links_pilot.csv: purchase destinations kept separate from products and campaigns
  - needs_review_pilot.csv: missing or ambiguous fields requiring human review
- Saves pilot_summary.json.

## Parser behavior and review rules

- Card numbers support numeric denominators (for example 008 / 096) and promotional set-code denominators (for example 178 / BW-P).
- Missing card numbers are flagged for review, not automatically treated as invalid.
- Illustrator search links using regulation_illust or illust query parameters are excluded from product relationships.
- Campaign links are identified from visible campaign wording and written separately to card_campaigns_pilot.csv. Tracking parameters such as utm_campaign alone do not indicate a campaign.
- Purchase destinations with purchase wording (including Pokémon Center Online links) are written separately to card_purchase_links_pilot.csv.
- Different normalized product URLs remain separate. Trailing-slash variants are deduplicated while retaining the first observed label and source path.
- No product link on a detail page does not prove that the card has no associated product.
- The image folder code is a candidate only, not a validated set ID.
- Product links remain candidate relationships, not verified card-printing associations.

## Safety limits

- No concurrent requests.
- Minimum 3 seconds between requests (workflow uses 3.5 seconds plus jitter).
- Stops on HTTP 403 or 429.
- No production CSV, existing master, Android assets, or app data is modified.

## Parser tests

Run locally after installing requests and beautifulsoup4:

python -m pip install requests beautifulsoup4
python -m unittest discover -s tools/card_master -p "test_*.py"

The tests cover numeric card numbers, promotional number formats, missing-number handling, illustrator-link exclusion, campaign separation, purchase-link separation even when the URL contains utm_campaign, and normalized URL deduplication.

## Run

1. Open the repository Actions tab.
2. Select Pilot official Japanese card detail extraction.
3. Enter the run ID of the successful Discover official Japanese card IDs run.
4. Keep max_cards=20 for the first pilot.
5. Run the workflow and download the official-jp-detail-pilot artifact.

Review all four CSVs and the summary before considering a larger crawl. A successful pilot does not establish completeness of the official site for all historical or promotional cards.
