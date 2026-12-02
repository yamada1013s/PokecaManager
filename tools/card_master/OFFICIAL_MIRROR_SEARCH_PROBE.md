# Official mirror-search request probe

This diagnostic visits the official Pokémon Card search page and interacts
once with the dedicated 「ミラー仕様のカード」 checkbox.

## Checkbox identification and interaction

The visible heading 「ミラー仕様のカード」 is outside the checkbox label.
The input is identified by its exact observed name, `sc_rare_mirror`.
The site intentionally hides the native checkbox input for custom styling,
so the script clicks its visible surrounding `label.KSCheckBox` instead.

## Run

1. Open Actions in the repository.
2. Select **Probe official mirror search request**.
3. Run the workflow and download the `official-mirror-search-probe` artifact.

## Outputs

- `before_submit.json`: page/form metadata and initial checkbox state.
- `mirror_checkbox.json`: checkbox visibility, click result, and checked state.
- `requests.json`: requests to the official `resultAPI.php` endpoint only.
- `responses.json`: matching response status and content type.
- `submit_result.json`: whether the mirror parameter was observed.
- `filtered_result.json`: JSON body from the already-triggered mirror-filtered
  request, captured only if it is at most 2 MiB.
- `after_toggle.html` / `after_toggle.txt`: rendered page after the click.

The script captures the filtered response already requested by the page. It
does not issue another API request, open card detail pages, enumerate card IDs
across result pages, intentionally download card images, or modify the card
master or app. It does not click an unrelated header search button or trigger
a second search.

If the site returns 403 or 429, stop and do not rerun repeatedly.
