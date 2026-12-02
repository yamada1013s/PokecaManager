# Official mirror-search request probe

This diagnostic visits the official Pokémon Card search page and selects the
dedicated 「ミラー仕様のカード」 checkbox once.

## How the checkbox is identified

The page's rendered HTML places the visible heading 「ミラー仕様のカード」
outside the checkbox's label. The actual input is identified by its exact
observed name: `sc_rare_mirror`. The script uses Playwright's checkbox
interaction so the page's UI event handlers can run; it does not set the DOM
property directly.

## Run

1. Open Actions in the repository.
2. Select **Probe official mirror search request**.
3. Run the workflow. It takes no card ID and makes one search-page visit.
4. Download the `official-mirror-search-probe` artifact.

## Outputs

- `before_submit.json`: page/form metadata and initial checkbox state.
- `mirror_checkbox.json`: exact checkbox identification and state before/after.
- `requests.json`: requests to the official `resultAPI.php` endpoint only.
- `responses.json`: matching response status and content type.
- `submit_result.json`: whether a request was observed after the UI toggle.
- `after_toggle.html` / `after_toggle.txt`: rendered page after the toggle.

The script does not open card detail pages, enumerate card IDs, download
card images intentionally, or modify the card master or app. It records only
the official search API requests and does not trigger a second search if the
checkbox interaction already generated one.

If the site returns 403 or 429, stop and do not rerun repeatedly.
