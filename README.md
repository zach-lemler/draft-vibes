# Fantasy Football Draft Tracker

This project has two parts:

- `app.py` serves a simple web app to mark players as drafted during your draft
- `job_get_rookies.py` builds the enriched `rookies.csv` for this copy

## Run the tracker

```bash
python app.py
```

Then open:

```text
http://127.0.0.1:8000
```

If you prefer the packaged entry point:

```bash
uv run ff-draft
```

## How it works

- The web app reads `rookies.csv`
- Drafted state is stored in your browser with `localStorage`
- Use the search box and filters to narrow the board during the draft
- Click a player name to expand placeholder details and ESPN information

## Regenerate data

```bash
python dashboard_copy/job_get_rookies.py --output dashboard_copy/rookies.csv
```

## Refreshing data

If you regenerate `rookies.csv` with `main.py`, click `Refresh board` in the web app to load the latest file.
