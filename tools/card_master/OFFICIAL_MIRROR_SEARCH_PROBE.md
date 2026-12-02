# Official mirror-search request probe

This diagnostic visits the official Pokémon Card search page, selects
「すべてのレギュレーション」 in the sidebar regulation control, and interacts
once with the dedicated 「ミラー仕様のカード」 checkbox.

## Checkbox identification and interaction

The visible heading 「ミラー仕様のカード」 is outside the checkbox label.
The input is identified by its exact observed name, `sc_rare_mirror`.
The site intentionally hides the native checkbox input for custom styling,
so the script clicks its visible surrounding `label.KSCheckBox` instead.

## Regulation selection

The sidebar control `select[name="regulation_sidebar_form"]` is the control
whose selected value was observed in the official API query. Its native select
is visually hidden behind the site's custom dropdown, so ordinary Playwright
`select_option()` interaction times out. The script sets the observed option
value `all` on that select and dispatches bubbling `input` and `change` events,
then verifies that the selected value is `all` before enabling the mirror filter.
It captures only the response whose query contains both
`regulation_sidebar_form=all` and `sc_rare_mirror=1`.

## Run

1. Open Actions in the repository.
2. Select **Probe official mirror search request**.
3. Run the workflow and download the `official-mirror-search-probe` artifact.

## Outputs

- `before_submit.json`: page/form metadata, regulation options, and initial checkbox state.
- `mirror_checkbox.json`: checkbox visibility, click result, and selected regulation.
- `requests.json`: requests to the official `resultAPI.php` endpoint only.
- `responses.json`: matching response status and content type.
- `submit_result.json`: whether the all-regulations mirror query was observed.
- `filtered_result.json`: JSON body from the already-triggered all-regulations
  mirror-filtered request, captured only if it is at most 2 MiB.
- `after_toggle.html` / `after_toggle.txt`: rendered page after the click.

The script uses the page's observed UI controls and captures the filtered
response already requested by the page. It does not issue a manually crafted
API request, navigate through result pages, open card detail pages, intentionally
download card images, or modify the card master or app. It does not click an
unrelated header search button.

If the site returns 403 or 429, stop and do not rerun repeatedly.
