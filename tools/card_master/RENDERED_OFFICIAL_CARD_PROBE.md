# Rendered official card-page product-data probe

This is a narrowly scoped diagnostic for cases where the official card detail page
shows product names to a browser/search renderer but those names are absent from
the static HTML fetched by the existing sequential extractor.

## Run

1. Open Actions.
2. Select **Probe rendered official card product data**.
3. Use card ID `1000` for the known DP Heracross example.
4. Run once and download `official-rendered-page-probe`.

The probe visits exactly one detail page. It records the rendered body text,
rendered HTML, resource URLs, XHR/fetch response metadata and small text/JSON
bodies (up to 1 MB each), plus same-origin JavaScript source files (up to 2 MB each).
It also saves the primary official card image from that one detail page as
`card_image_<card-id>.<ext>` and records its URL, HTTP status, content type, and
size in `probe_summary.json`. The image request is made only after the single
detail page has loaded. It does not visit a list of cards, change the master,
or modify Android assets.

## What to inspect

- `rendered_body.txt`: whether the three known product names appear after rendering.
- `probe_summary.json`: XHR/fetch request URLs and response metadata.
- `network_responses/`: captured small text/JSON response bodies.
- `official_scripts/`: captured same-origin JavaScript files, including `detail.js` when loaded.
- `rendered_page.html`: final DOM after the wait.
- `card_image_<card-id>.<ext>`: primary card image downloaded from the official page.
- `probe_summary.json` → `card_image_capture`: image URL and download result.

A captured endpoint is only a candidate source. Before using it for extraction,
verify its schema and whether it links product IDs to card IDs. Do not infer a
card-product relationship from a product name alone or from an unrelated URL.

## Limits

This is a one-page investigation, not a bulk scraper. Do not change the script to
loop over card IDs or run concurrent browser pages. Any future bulk extraction
must be separately reviewed for rate limits and data completeness.
