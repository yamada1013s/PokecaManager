# Official mirror pagination page-2 probe

This diagnostic verifies that the official site's own pagination UI can move
from page 1 to page 2 while retaining the mirror filter and all-regulations
selection.

## Scope and safeguards

- Opens the official card search page.
- Selects the observed `all` regulation option on the sidebar select and
  dispatches bubbling input/change events.
- Enables only the dedicated `sc_rare_mirror` checkbox through its visible label.
- Waits between the initial filtered result and the next-page action.
- Clicks page 2 in the rendered `nav.Pagination` UI exactly once.
- Captures the response already triggered by that click, only when the request
  retains `regulation_sidebar_form=all` and `sc_rare_mirror=1`.
- Does not craft or send an API request, alter query parameters manually,
  crawl further pages, open card details, download card images, or modify the
  card master or app.

If the official site returns 403 or 429, stop and do not rerun repeatedly.

## Run

1. Open repository Actions.
2. Select **Probe official mirror pagination page 2**.
3. Run the workflow once and share the run URL.

## Outputs

- `page1_summary.json`: first page count and range.
- `pagination_click.json`: whether page 2 was found and clicked in the UI.
- `page2_summary.json`: page 2 count and range, if captured.
- `page2_result.json`: captured page-2 JSON response, if available.
- `requests.json` / `responses.json`: observed result API traffic.
- `result.json`: compact diagnostic summary.
