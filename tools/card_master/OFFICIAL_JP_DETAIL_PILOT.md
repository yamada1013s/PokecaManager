# Official Japanese card detail extraction pilot

This is a bounded validation run, not the production card-master rebuild.

## Outputs

- cards_pilot.csv: one row per official card ID.
- card_products_pilot.csv: candidate product/deck links. URL variants differing only by trailing slash are deduplicated.
- card_campaigns_pilot.csv: campaign links kept separate from products.
- needs_review_pilot.csv: missing or ambiguous fields requiring human review.
- Raw HTML and pilot_summary.json are also saved.

## Parser behavior

- Numeric and promotional card-number formats are supported.
- Missing card numbers are flagged for review, not automatically treated as invalid.
- Illustrator search links using regulation_illust or illust query parameters are excluded from product relationships.
- Campaign links are written separately to card_campaigns_pilot.csv.
- Different normalized product URLs remain separate. Trailing-slash variants are deduplicated while retaining the first observed label and source path.
- No product link on a detail page does not prove that the card has no associated product.
- The image folder code is a candidate only, not a validated set ID.

## Safety limits

- No concurrent requests.
- Minimum 3 seconds between requests (workflow uses 3.5 seconds plus jitter).
- Stops on HTTP 403 or 429.
- No production CSV, existing master, Android assets, or app data is modified.

## Parser tests

Run: python -m unittest discover -s tools/card_master -p "test_*.py"

Tests cover card-number formats, missing numbers, illustrator-link exclusion, campaign separation, and normalized URL deduplication.
