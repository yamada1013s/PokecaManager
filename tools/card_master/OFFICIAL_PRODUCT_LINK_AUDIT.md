# Official Japanese card product-link audit

This is a small, read-only investigation of links exposed by selected official card detail pages. It does not build or modify the production card master.

## Default targets

- `1`: 基本草エネルギー (number/product-link exception candidate)
- `21079`: ルンパッパ (no candidate product link in the first pilot)
- `27010`: ツタージャ (no candidate product link in the first pilot)
- `28366`: バッフロン (campaign link candidate)
- `46567`: オンバーンex (two links with trailing-slash variation)

At most 10 IDs can be requested per run. Requests are sequential, with at least 3.5 seconds plus jitter between pages. The script stops on HTTP 403/429.

## Outputs

- `detail_link_audit.csv`: candidate links and their source scope, text, URL, normalized URL, heuristic classification, and nearby parent text.
- `audit_summary.json`: per-card counts and execution status.
- `raw_html/`: exact HTML fetched for each selected detail page.

The audit records anchors found inside `.LeftBox` separately from candidate links found elsewhere on the page. This helps distinguish a genuinely absent link from a link missed because it is outside the parser's original search area.

## Classification and duplicate handling

Classifications such as `campaign`, `deck_or_starter`, and `booster_or_pack` are heuristic labels for review only. They are not official metadata and must not be used as confirmed printing associations without verification.

`normalized_url` lowercases the host, removes a trailing slash from the path, and removes the URL fragment. It preserves query parameters. This allows `/ex/svm/` and `/ex/svm` to be compared without deleting either original row or URL.

## Run

1. Open the repository's Actions tab.
2. Select **Audit official Japanese card product links**.
3. Keep the default five IDs for the first run.
4. Run the workflow and download the `official-product-link-audit` artifact.
5. Review `detail_link_audit.csv` and `audit_summary.json`.

No production CSV, existing master, Android assets, or app data is modified.
