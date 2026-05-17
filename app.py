from __future__ import annotations

import argparse
import csv
import html
import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parent
DEFAULT_CSV = ROOT / "rookies.csv"
THUMBNAIL_DIR = ROOT / "player_thumbnails"
RAS_IMAGE_DIR = ROOT / "ras_images"
RANKING_COLUMNS = [
    "keep-trade-cut",
    "dynasty-process",
    "fantasy-navigator",
    "adp-daddy",
    "draft-sharks",
    "dynasty-daddy",
]
THUMBNAIL_BY_NAME_ID = {
    path.stem.split("_")[-1]: path.name
    for path in THUMBNAIL_DIR.glob("*")
    if path.is_file()
}

def normalize_key(value: str) -> str:
    return "".join(ch for ch in value.lower() if ch.isalnum())


RAS_IMAGE_BY_NAME_ID = {
    normalize_key(path.stem.split("_", 1)[-1]): path.name
    for path in RAS_IMAGE_DIR.glob("*")
    if path.is_file()
}


def thumbnail_url_for_name_id(name_id: str) -> str:
    filename = THUMBNAIL_BY_NAME_ID.get(name_id)
    if not filename:
        return ""
    return f"/player_thumbnails/{filename}"


def ras_image_url_for_full_name(full_name: str) -> str:
    filename = RAS_IMAGE_BY_NAME_ID.get(normalize_key(full_name))
    if not filename:
        return ""
    return f"/ras_images/{filename}"


def load_players(csv_path: Path) -> list[dict[str, Any]]:
    if not csv_path.exists():
        raise FileNotFoundError(f"Could not find CSV file: {csv_path}")

    def get_text(row: dict[str, str], key: str, default: str = "") -> str:
        value = row.get(key, default)
        return default if value is None else str(value)

    players: list[dict[str, Any]] = []
    with csv_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            players.append(
                {
                    "index": int(row["index"]),
                    "name_id": row["name_id"],
                    "full_name": row["full_name"],
                    "position": row["position"],
                    "high_scaled_value": float(row["high_scaled_value"]),
                    "low_scaled_value": float(row["low_scaled_value"]),
                    "median_scaled_value": float(row["median_scaled_value"]),
                    "mean_scaled_value": float(row["mean_scaled_value"]),
                    "college": get_text(row, "college", "TBD"),
                    "height": get_text(row, "height", "TBD"),
                    "weight": get_text(row, "weight", "TBD"),
                    "draft_round": get_text(row, "draft_round", "TBD"),
                    "draft_pick": get_text(row, "draft_pick", "TBD"),
                    "draft_team": get_text(row, "draft_team", ""),
                    "ras_score": get_text(row, "ras_score", "TBD"),
                    "combine_40": get_text(row, "combine_40", "TBD"),
                    "combine_vertical": get_text(row, "combine_vertical", "TBD"),
                    "combine_broad": get_text(row, "combine_broad", "TBD"),
                    "combine_bench": get_text(row, "combine_bench", "TBD"),
                    "combine_three_cone": get_text(row, "combine_three_cone", "TBD"),
                    "combine_shuttle": get_text(row, "combine_shuttle", "TBD"),
                    "espn_id": get_text(row, "espn_id", ""),
                    "thumbnail_url": thumbnail_url_for_name_id(row["name_id"]),
                    "ras_image_url": ras_image_url_for_full_name(row["full_name"]),
                    "ranking_values": {
                        column: float(row[column])
                        for column in RANKING_COLUMNS
                        if row.get(column) not in (None, "")
                    },
                }
            )

    players.sort(key=lambda item: item["index"])
    return players


def render_page(csv_name: str) -> str:
    safe_csv_name = html.escape(csv_name)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Fantasy Draft Tracker</title>
  <style>
    :root {{
      --bg: #08111f;
      --panel: rgba(10, 18, 31, 0.88);
      --panel-strong: #101a2b;
      --text: #edf3ff;
      --muted: #93a4bf;
      --border: rgba(148, 163, 184, 0.18);
      --accent: #64d2ff;
      --accent-2: #9bffb8;
      --danger: #ff7b7b;
      --drafted: rgba(100, 210, 255, 0.12);
      --shadow: 0 24px 60px rgba(0, 0, 0, 0.32);
    }}

    * {{
      box-sizing: border-box;
    }}

    body {{
      margin: 0;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: var(--text);
      background:
        radial-gradient(circle at top left, rgba(100, 210, 255, 0.18), transparent 28%),
        radial-gradient(circle at top right, rgba(155, 255, 184, 0.12), transparent 24%),
        linear-gradient(180deg, #08111f 0%, #0c1628 55%, #08111f 100%);
      min-height: 100vh;
    }}

    .shell {{
      max-width: 1400px;
      margin: 0 auto;
      padding: 32px 20px 48px;
    }}

    .panel {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 24px;
      box-shadow: var(--shadow);
      backdrop-filter: blur(18px);
      overflow: hidden;
    }}

    .toolbar {{
      display: grid;
      gap: 12px;
      grid-template-columns: 1.4fr 1.2fr 0.8fr 0.8fr 0.9fr auto auto;
      padding: 18px;
      border-bottom: 1px solid var(--border);
      background: linear-gradient(180deg, rgba(255, 255, 255, 0.03), transparent);
    }}

    .control, select, input[type="search"] {{
      width: 100%;
      border-radius: 14px;
      border: 1px solid var(--border);
      background: rgba(5, 10, 18, 0.7);
      color: var(--text);
      padding: 12px 14px;
      font-size: 0.96rem;
      outline: none;
    }}

    .control::placeholder, input[type="search"]::placeholder {{
      color: #7c8ba4;
    }}

    .control:focus, select:focus, input[type="search"]:focus {{
      border-color: rgba(100, 210, 255, 0.65);
      box-shadow: 0 0 0 3px rgba(100, 210, 255, 0.13);
    }}

    .ranking-picker {{
      position: relative;
    }}

    .ranking-toggle-btn {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      text-align: left;
    }}

    .ranking-toggle-label {{
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }}

    .ranking-caret {{
      flex: 0 0 auto;
      opacity: 0.8;
    }}

    .ranking-menu {{
      position: absolute;
      top: calc(100% + 8px);
      left: 0;
      z-index: 30;
      width: min(320px, 100%);
      max-height: 320px;
      overflow: auto;
      padding: 10px;
      border-radius: 16px;
      border: 1px solid var(--border);
      background: rgba(7, 12, 21, 0.98);
      box-shadow: 0 20px 36px rgba(0, 0, 0, 0.35);
    }}

    .ranking-option {{
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 8px 6px;
      border-radius: 10px;
      cursor: pointer;
      color: var(--text);
      font-size: 0.93rem;
    }}

    .ranking-option:hover {{
      background: rgba(255, 255, 255, 0.05);
    }}

    .ranking-option input {{
      accent-color: var(--accent);
      flex: 0 0 auto;
    }}

    .ranking-option span {{
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }}

    button {{
      border: 0;
      border-radius: 14px;
      padding: 12px 14px;
      font-weight: 700;
      cursor: pointer;
      transition: transform 120ms ease, opacity 120ms ease, background 120ms ease;
    }}

    button:hover {{
      transform: translateY(-1px);
    }}

    .primary {{
      background: linear-gradient(135deg, var(--accent), #8bdbff);
      color: #06203a;
    }}

    .ghost {{
      background: rgba(255, 255, 255, 0.06);
      color: var(--text);
      border: 1px solid var(--border);
    }}

    .chart-wrap {{
      padding: 18px;
      border-bottom: 1px solid var(--border);
    }}

    .chart-shell {{
      border: 1px solid var(--border);
      border-radius: 18px;
      overflow: auto;
      background: rgba(255, 255, 255, 0.03);
      max-height: 74vh;
    }}

    .chart-title {{
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 12px;
      margin-bottom: 12px;
    }}

    .chart-title h2 {{
      margin: 0;
      font-size: 1rem;
      letter-spacing: 0.02em;
    }}

    .chart-title span {{
      color: var(--muted);
      font-size: 0.9rem;
    }}

    .chart-list {{
      display: grid;
      gap: 0;
      padding: 12px 0 0;
      min-width: 980px;
    }}

    .chart-header {{
      display: grid;
      grid-template-columns: 260px minmax(240px, 1fr) 132px;
      gap: 14px;
      padding: 0 4px 6px;
      color: var(--muted);
      font-size: 0.76rem;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      align-items: end;
    }}

    .chart-row {{
      display: grid;
      grid-template-columns: 260px minmax(240px, 1fr) 132px;
      gap: 14px;
      align-items: center;
      margin-top: -1px;
      padding: 12px;
      border: 0;
      border-radius: 0;
      background: rgba(255, 255, 255, 0.02);
      transition: background 120ms ease, border-color 120ms ease;
      --pos-accent: #64d2ff;
      --pos-accent-soft: rgba(100, 210, 255, 0.22);
      --pos-accent-faint: rgba(100, 210, 255, 0.12);
      --pos-marker: rgba(155, 255, 184, 0.96);
    }}

    .chart-row.expanded {{
      background: rgba(255, 255, 255, 0.05);
    }}

    .chart-row:hover {{
      background: rgba(255, 255, 255, 0.045);
    }}

    .chart-row.drafted {{
      background: var(--drafted);
    }}

    .round-separator {{
      grid-column: 1 / -1;
      height: 0;
      padding: 12px 0;
      margin: 2px 0;
      position: relative;
    }}

    .round-separator::before,
    .round-separator::after {{
      content: "";
      position: absolute;
      left: 0;
      right: 0;
      height: 2px;
      border-radius: 999px;
      background: linear-gradient(90deg, transparent, rgba(100, 210, 255, 0.7), transparent);
      box-shadow: 0 0 0 1px rgba(100, 210, 255, 0.08);
    }}

    .chart-player {{
      display: flex;
      align-items: center;
      gap: 10px;
      min-width: 0;
    }}

    .player-toggle {{
      display: flex;
      align-items: center;
      gap: 10px;
      min-width: 0;
      width: 100%;
      padding: 0;
      border: 0;
      background: transparent;
      color: inherit;
      text-align: left;
    }}

    .player-toggle:focus-visible {{
      outline: 2px solid rgba(100, 210, 255, 0.7);
      outline-offset: 4px;
      border-radius: 12px;
    }}

    .chart-name {{
      display: block;
      font-size: 0.98rem;
      font-weight: 800;
      line-height: 1.2;
      min-width: 0;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}

    .chart-name.drafted-text {{
      color: #bfdcff;
      text-decoration: line-through;
      text-decoration-thickness: 2px;
    }}

    .position-pill {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: fit-content;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 0.76rem;
      font-weight: 800;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--pos-accent);
      background: var(--pos-accent-faint);
      border: 1px solid color-mix(in srgb, var(--pos-accent) 45%, transparent);
      flex: 0 0 auto;
    }}

    .player-details {{
      grid-column: 1 / -1;
      padding: 14px 14px 16px;
      margin: 2px 0 4px;
      border-top: 1px solid rgba(148, 163, 184, 0.12);
      background: rgba(5, 10, 18, 0.22);
    }}

    .detail-hero {{
      display: grid;
      grid-template-columns: minmax(260px, 320px) minmax(0, 1fr);
      gap: 14px;
      align-items: start;
      margin-bottom: 12px;
    }}

    .detail-thumb {{
      width: 132px;
      aspect-ratio: 1 / 1;
      border-radius: 18px;
      overflow: hidden;
      border: 1px solid rgba(148, 163, 184, 0.18);
      background: rgba(255, 255, 255, 0.04);
      box-shadow: 0 10px 24px rgba(0, 0, 0, 0.25);
    }}

    .detail-thumb img {{
      display: block;
      width: 100%;
      height: 100%;
      object-fit: cover;
    }}

    .detail-thumb-placeholder {{
      display: grid;
      place-items: center;
      width: 100%;
      height: 100%;
      color: var(--muted);
      font-size: 0.78rem;
      letter-spacing: 0.06em;
      text-transform: uppercase;
    }}

    .detail-left {{
      display: grid;
      gap: 10px;
    }}

    .detail-metrics {{
      display: grid;
      grid-template-columns: 1fr;
      gap: 8px;
    }}

    .detail-right {{
      display: grid;
      gap: 10px;
      align-content: start;
    }}

    .detail-card {{
      border-radius: 14px;
      padding: 10px 12px;
      border: 1px solid rgba(148, 163, 184, 0.12);
      background: rgba(255, 255, 255, 0.035);
    }}

    .detail-card span {{
      display: block;
      color: var(--muted);
      font-size: 0.72rem;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      margin-bottom: 6px;
    }}

    .detail-card strong {{
      display: block;
      font-size: 0.94rem;
      font-weight: 700;
      line-height: 1.35;
    }}

    .detail-card a {{
      color: var(--accent);
      text-decoration: none;
      font-weight: 700;
    }}

    .detail-card a:hover {{
      text-decoration: underline;
    }}

    .detail-wide {{
      grid-column: 1 / -1;
    }}

    .bar-wrap {{
      position: relative;
      height: 30px;
      border-radius: 999px;
      background:
        linear-gradient(90deg, color-mix(in srgb, var(--pos-accent) 14%, transparent), color-mix(in srgb, var(--pos-accent) 7%, transparent));
      border: 1px solid color-mix(in srgb, var(--pos-accent) 18%, transparent);
      overflow: hidden;
    }}

    .range-bar {{
      position: absolute;
      top: 50%;
      transform: translateY(-50%);
      height: 14px;
      border-radius: 999px;
      background: linear-gradient(90deg, color-mix(in srgb, var(--pos-accent) 25%, transparent), color-mix(in srgb, var(--pos-accent) 60%, transparent));
      border: 1px solid color-mix(in srgb, var(--pos-accent) 62%, white 8%);
      box-shadow: 0 0 0 1px color-mix(in srgb, var(--pos-accent) 10%, transparent) inset;
    }}

    .mean-marker {{
      position: absolute;
      top: 50%;
      transform: translate(-50%, -50%);
      width: 7px;
      height: 22px;
      border-radius: 999px;
      background: var(--pos-marker);
      border: 1px solid color-mix(in srgb, var(--pos-marker) 92%, white 8%);
      box-shadow: 0 0 0 1px color-mix(in srgb, var(--pos-marker) 12%, transparent) inset;
    }}

    .chart-actions {{
      display: flex;
      justify-content: flex-end;
    }}

    .stat {{
      background: rgba(255, 255, 255, 0.035);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 14px 16px;
    }}

    .stat-label {{
      color: var(--muted);
      font-size: 0.85rem;
      margin-bottom: 8px;
    }}

    .stat-value {{
      font-size: 1.7rem;
      font-weight: 800;
      line-height: 1;
    }}

    .badge {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 48px;
      padding: 6px 10px;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.08);
      border: 1px solid var(--border);
      font-weight: 700;
      color: var(--text);
    }}

    .status-btn {{
      width: 100%;
      padding: 10px 12px;
      border-radius: 12px;
      font-weight: 800;
      border: 1px solid transparent;
    }}

    .status-btn[data-drafted="false"] {{
      background: rgba(100, 210, 255, 0.14);
      color: var(--text);
      border-color: rgba(100, 210, 255, 0.22);
    }}

    .status-btn[data-drafted="true"] {{
      background: rgba(255, 123, 123, 0.14);
      color: #ffd1d1;
      border-color: rgba(255, 123, 123, 0.24);
    }}

    .empty {{
      padding: 42px 20px;
      text-align: center;
      color: var(--muted);
    }}

    .footer {{
      padding: 14px 18px 18px;
      color: var(--muted);
      font-size: 0.9rem;
      border-top: 1px solid rgba(148, 163, 184, 0.12);
    }}

    @media (max-width: 1100px) {{
      .toolbar {{
        grid-template-columns: 1fr 1fr;
      }}
    }}

    @media (max-width: 720px) {{
      .shell {{
        padding: 18px 12px 28px;
      }}

      .toolbar {{
        grid-template-columns: 1fr;
      }}

      h1 {{
        max-width: none;
      }}
    }}
  </style>
</head>
<body>
  <div class="shell">
    <section class="panel">
      <div class="toolbar">
        <input id="search" class="control" type="search" placeholder="Search player, name ID, or position">
        <select id="position-filter">
          <option value="ALL">All positions</option>
          <option value="QB">QB</option>
          <option value="RB">RB</option>
          <option value="WR">WR</option>
          <option value="TE">TE</option>
        </select>
        <div class="ranking-picker">
          <button id="ranking-toggle" class="control ranking-toggle-btn" type="button" aria-haspopup="true" aria-expanded="false" aria-controls="ranking-menu">
            <span id="ranking-label" class="ranking-toggle-label">Ranking sources</span>
            <span class="ranking-caret">▾</span>
          </button>
          <div id="ranking-menu" class="ranking-menu" hidden>
            <label class="ranking-option"><input type="checkbox" value="keep-trade-cut" checked><span>Keep Trade Cut</span></label>
            <label class="ranking-option"><input type="checkbox" value="dynasty-process" checked><span>Dynasty Process</span></label>
            <label class="ranking-option"><input type="checkbox" value="fantasy-navigator" checked><span>Fantasy Navigator</span></label>
            <label class="ranking-option"><input type="checkbox" value="adp-daddy" checked><span>ADP Daddy</span></label>
            <label class="ranking-option"><input type="checkbox" value="draft-sharks" checked><span>Draft Sharks</span></label>
            <label class="ranking-option"><input type="checkbox" value="dynasty-daddy" checked><span>Dynasty Daddy</span></label>
          </div>
        </div>
        <select id="draft-filter">
          <option value="remaining">Remaining only</option>
          <option value="drafted">Drafted only</option>
        </select>
        <select id="sort-filter">
          <option value="mean_desc" selected>Sort by mean, high to low</option>
          <option value="high_desc">Sort by max, high to low</option>
          <option value="low_desc">Sort by min, high to low</option>
          <option value="mean_asc">Sort by mean, low to high</option>
        </select>
        <button id="clear-btn" class="ghost" type="button">Clear drafted</button>
        <button id="refresh-btn" class="primary" type="button">Refresh board</button>
      </div>

      <div class="chart-wrap">
        <div class="chart-title">
          <h2>Value range chart</h2>
          <span>Low to high band with mean marker and drafted toggle for each visible player</span>
        </div>
        <div class="chart-shell" id="chart-shell">
          <div id="player-chart" class="chart-list" aria-label="Player value chart"></div>
        </div>
      </div>

      <div class="footer" id="footer-note">
        Drafted state is stored locally in this browser.
      </div>
    </section>
  </div>

  <script>
    const API_URL = "/api/players";
    const STORAGE_KEY = "ff_drafted_players_v1";

    const state = {{
      players: [],
      drafted: new Set(),
      expandedPlayers: new Set(),
      rankingSelections: new Set(),
      search: "",
      position: "ALL",
      draftFilter: "remaining",
      sortFilter: "mean_desc",
    }};

    const el = (id) => document.getElementById(id);

    function loadDrafted() {{
      try {{
        const raw = localStorage.getItem(STORAGE_KEY);
        const parsed = raw ? JSON.parse(raw) : [];
        return new Set(Array.isArray(parsed) ? parsed : []);
      }} catch (error) {{
        return new Set();
      }}
    }}

    function loadExpanded() {{
      try {{
        const raw = localStorage.getItem("ff_expanded_players_v1");
        const parsed = raw ? JSON.parse(raw) : [];
        return new Set(Array.isArray(parsed) ? parsed : []);
      }} catch (error) {{
        return new Set();
      }}
    }}

    function saveDrafted() {{
      localStorage.setItem(STORAGE_KEY, JSON.stringify([...state.drafted]));
    }}

    function saveExpanded() {{
      localStorage.setItem("ff_expanded_players_v1", JSON.stringify([...state.expandedPlayers]));
    }}

    function loadRankingSelections() {{
      try {{
        const raw = localStorage.getItem("ff_ranking_selections_v1");
        const parsed = raw ? JSON.parse(raw) : [];
        const selections = new Set(Array.isArray(parsed) ? parsed : []);
        return selections.size ? selections : new Set({json.dumps(RANKING_COLUMNS)});
      }} catch (error) {{
        return new Set({json.dumps(RANKING_COLUMNS)});
      }}
    }}

    function saveRankingSelections() {{
      localStorage.setItem("ff_ranking_selections_v1", JSON.stringify([...state.rankingSelections]));
    }}

    function formatPct(value) {{
      return `${{Math.round(value * 100)}}%`;
    }}

    function formatMaybe(value, fallback = "TBD") {{
      return value && String(value).trim() ? String(value).trim() : fallback;
    }}

    function slugify(name) {{
      return String(name)
        .toLowerCase()
        .replace(/['".]/g, "")
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-+|-+$/g, "");
    }}

    function positionPalette(position) {{
      switch (position) {{
        case "QB":
          return {{
            accent: "#b79cff",
            accentSoft: "rgba(183, 156, 255, 0.22)",
            accentFaint: "rgba(183, 156, 255, 0.12)",
            marker: "#d6c6ff",
          }};
        case "RB":
          return {{
            accent: "#9bffb8",
            accentSoft: "rgba(155, 255, 184, 0.22)",
            accentFaint: "rgba(155, 255, 184, 0.12)",
            marker: "#bcffd0",
          }};
        case "WR":
          return {{
            accent: "#64d2ff",
            accentSoft: "rgba(100, 210, 255, 0.22)",
            accentFaint: "rgba(100, 210, 255, 0.12)",
            marker: "#b9ecff",
          }};
        case "TE":
          return {{
            accent: "#ffd26b",
            accentSoft: "rgba(255, 210, 107, 0.22)",
            accentFaint: "rgba(255, 210, 107, 0.12)",
            marker: "#ffe2a3",
          }};
        default:
          return {{
            accent: "#94a3b8",
            accentSoft: "rgba(148, 163, 184, 0.18)",
            accentFaint: "rgba(148, 163, 184, 0.10)",
            marker: "#cbd5e1",
          }};
      }}
    }}

    function getSelectedRankingColumns() {{
      const selected = [...state.rankingSelections];
      return selected.length ? selected : [...{json.dumps(RANKING_COLUMNS)}];
    }}

    function getPlayerMetrics(player) {{
      const columns = getSelectedRankingColumns();
      const values = columns
        .map((column) => player.ranking_values?.[column])
        .filter((value) => Number.isFinite(value));

      if (!values.length) {{
        return {{
          low: player.low_scaled_value,
          high: player.high_scaled_value,
          mean: player.mean_scaled_value,
          selected_count: 0,
        }};
      }}

      return {{
        low: Math.min(...values),
        high: Math.max(...values),
        mean: values.reduce((sum, value) => sum + value, 0) / values.length,
        selected_count: values.length,
      }};
    }}

    function matchPlayer(player) {{
      const query = state.search.trim().toLowerCase();
      const drafted = state.drafted.has(player.name_id);
      if (state.position !== "ALL" && player.position !== state.position) return false;
      if (state.draftFilter === "remaining" && drafted) return false;
      if (state.draftFilter === "drafted" && !drafted) return false;
      if (!query) return true;
      const haystack = `${{player.full_name}} ${{player.position}} ${{player.name_id}}`.toLowerCase();
      return haystack.includes(query);
    }}

    function sortedPlayers() {{
      const filtered = [...state.players].filter(matchPlayer);
      const draftedLast = (a, b) => {{
        const draftedA = state.drafted.has(a.name_id);
        const draftedB = state.drafted.has(b.name_id);
        if (draftedA !== draftedB) return draftedA - draftedB;
        return a.index - b.index;
      }};

      const meanDesc = (a, b) => {{
        const metricsA = getPlayerMetrics(a);
        const metricsB = getPlayerMetrics(b);
        const draftedA = state.drafted.has(a.name_id);
        const draftedB = state.drafted.has(b.name_id);
        if (draftedA !== draftedB) return draftedA - draftedB;
        if (metricsB.mean !== metricsA.mean) return metricsB.mean - metricsA.mean;
        return a.index - b.index;
      }};

      const meanAsc = (a, b) => {{
        const metricsA = getPlayerMetrics(a);
        const metricsB = getPlayerMetrics(b);
        const draftedA = state.drafted.has(a.name_id);
        const draftedB = state.drafted.has(b.name_id);
        if (draftedA !== draftedB) return draftedA - draftedB;
        if (metricsA.mean !== metricsB.mean) return metricsA.mean - metricsB.mean;
        return a.index - b.index;
      }};

      const highDesc = (a, b) => {{
        const metricsA = getPlayerMetrics(a);
        const metricsB = getPlayerMetrics(b);
        const draftedA = state.drafted.has(a.name_id);
        const draftedB = state.drafted.has(b.name_id);
        if (draftedA !== draftedB) return draftedA - draftedB;
        if (metricsB.high !== metricsA.high) return metricsB.high - metricsA.high;
        return a.index - b.index;
      }};

      const lowDesc = (a, b) => {{
        const metricsA = getPlayerMetrics(a);
        const metricsB = getPlayerMetrics(b);
        const draftedA = state.drafted.has(a.name_id);
        const draftedB = state.drafted.has(b.name_id);
        if (draftedA !== draftedB) return draftedA - draftedB;
        if (metricsB.low !== metricsA.low) return metricsB.low - metricsA.low;
        return a.index - b.index;
      }};

      const comparator =
        state.sortFilter === "mean_desc" ? meanDesc :
        state.sortFilter === "high_desc" ? highDesc :
        state.sortFilter === "low_desc" ? lowDesc :
        state.sortFilter === "mean_asc" ? meanAsc : draftedLast;
      return filtered.sort(comparator);
    }}

    function escapeHtml(value) {{
      return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&apos;");
    }}

    function renderChart(rows) {{
      const chart = el("player-chart");
      if (!rows.length) {{
        chart.innerHTML = '<div class="empty">No players match the current filters.</div>';
        return;
      }}

      const scaleSource = rows.filter((player) => !state.drafted.has(player.name_id));
      const scaleRows = scaleSource.length ? scaleSource : rows;
      const scaleBuffer = 0.015;
      const scaleMax = Math.max(
        ...scaleRows.map((player) => getPlayerMetrics(player).high),
        0.000001
      );
      const chartMax = scaleMax * (1 + scaleBuffer);
      const chartMin = Math.min(0, -scaleMax * scaleBuffer);

      const body = rows
        .map((player, index) => {{
          const drafted = state.drafted.has(player.name_id);
          const expanded = state.expandedPlayers.has(player.name_id);
          const colors = positionPalette(player.position);
          const metrics = getPlayerMetrics(player);
          const low = Math.max(0, Math.min(1, metrics.low));
          const high = Math.max(0, Math.min(1, metrics.high));
          const mean = Math.max(0, Math.min(1, metrics.mean));
          const scaleSpan = chartMax - chartMin;
          const leftPct = Math.max(0, Math.min(100, ((low - chartMin) / scaleSpan) * 100));
          const widthPct = Math.max(0.8, ((high - low) / scaleSpan) * 100);
          const meanPct = Math.max(0, Math.min(100, ((mean - chartMin) / scaleSpan) * 100));
          const draftLabel = drafted ? "Drafted" : "Mark drafted";
          const draftTitle = drafted ? "Remove drafted mark" : "Mark player as drafted";
          const tooltipHeader = `${{player.full_name}} (${{player.position}})`;
          const tooltipDetails = `range: ${{formatPct(metrics.low)}} to ${{formatPct(metrics.high)}} | mean: ${{formatPct(metrics.mean)}}`;
          const espnUrl = player.espn_id
            ? `https://www.espn.com/nfl/player/_/id/${{player.espn_id}}/${{slugify(player.full_name)}}`
            : `https://www.espn.com/nfl/players?search=${{encodeURIComponent(player.full_name)}}`;
          const thumbnailMarkup = player.thumbnail_url
            ? `<div class="detail-thumb"><img src="${{escapeHtml(player.thumbnail_url)}}" alt="${{escapeHtml(player.full_name)}} thumbnail" loading="lazy"></div>`
            : `<div class="detail-thumb"><div class="detail-thumb-placeholder">No photo</div></div>`;
          const rasImageMarkup = player.ras_image_url
            ? `<div class="detail-thumb" style="width: 100%; aspect-ratio: 16 / 10;"><img src="${{escapeHtml(player.ras_image_url)}}" alt="${{escapeHtml(player.full_name)}} RAS graphic" loading="lazy"></div>`
            : "";
          const draftRound = formatMaybe(player.draft_round, "Undrafted");
          const draftPick = formatMaybe(player.draft_pick, "TBD");
          const separator = (index + 1) % 12 === 0 && index !== rows.length - 1
            ? `<div class="round-separator" aria-hidden="true"></div>`
            : "";
          return `
              <div class="chart-row ${{drafted ? "drafted" : ""}} ${{expanded ? "expanded" : ""}}" data-name-id="${{escapeHtml(player.name_id)}}" style="--pos-accent: ${{colors.accent}}; --pos-accent-soft: ${{colors.accentSoft}}; --pos-accent-faint: ${{colors.accentFaint}}; --pos-marker: ${{colors.marker}};">
                <div class="chart-player">
                  <button class="player-toggle" type="button" data-action="toggle-expand" data-name-id="${{escapeHtml(player.name_id)}}" aria-expanded="${{expanded ? "true" : "false"}}">
                    <span class="chart-name ${{drafted ? "drafted-text" : ""}}">${{escapeHtml(player.full_name)}}</span>
                    <span class="position-pill">${{escapeHtml(player.position)}}</span>
                  </button>
                </div>
              <div class="bar-wrap" title="${{escapeHtml(`${{tooltipHeader}} - ${{tooltipDetails}}`)}}">
                <div class="range-bar" style="left: ${{leftPct}}%; width: ${{widthPct}}%;"></div>
                <div class="mean-marker" style="left: ${{meanPct}}%;"></div>
              </div>
              <div class="chart-actions">
                <button class="status-btn" data-drafted="${{drafted}}" data-name-id="${{escapeHtml(player.name_id)}}" type="button" title="${{draftTitle}}">
                  ${{draftLabel}}
                </button>
              </div>
                <div class="player-details" ${{expanded ? "" : "hidden"}}>
                  <div class="detail-hero">
                    <div class="detail-left">
                      ${{thumbnailMarkup}}
                      <div class="detail-metrics">
                        <div class="detail-card">
                          <span>Draft Round</span>
                          <strong>${{escapeHtml(draftRound)}}</strong>
                        </div>
                        <div class="detail-card">
                          <span>Draft Pick</span>
                          <strong>${{escapeHtml(draftPick)}}</strong>
                        </div>
                      </div>
                    </div>
                    <div class="detail-right">
                      ${{rasImageMarkup}}
                    </div>
                  </div>
                </div>
            </div>
            ${{separator}}
          `;
        }})
        .join("");

      chart.innerHTML = `
        <div class="chart-header">
          <span>Player</span>
          <span>Value range</span>
          <span>Draft</span>
        </div>
        ${{body}}
      `;
    }}

    function renderBoard() {{
      const rows = sortedPlayers();
      renderChart(rows);
    }}

    function toggleExpanded(nameId) {{
      if (state.expandedPlayers.has(nameId)) {{
        state.expandedPlayers.delete(nameId);
      }} else {{
        state.expandedPlayers.add(nameId);
      }}
      saveExpanded();
      renderBoard();
    }}

    function setDrafted(nameId, drafted) {{
      if (drafted) {{
        state.drafted.add(nameId);
      }} else {{
        state.drafted.delete(nameId);
      }}
      saveDrafted();
      renderBoard();
    }}

    async function loadPlayers() {{
      const response = await fetch(API_URL, {{ cache: "no-store" }});
      if (!response.ok) {{
        throw new Error(`Failed to load players: ${{response.status}}`);
      }}
      state.players = await response.json();
      renderBoard();
    }}

    function rankingLabelText() {{
      const selected = getSelectedRankingColumns();
      if (!selected.length) return "No ranking sources";
      if (selected.length === {len(RANKING_COLUMNS)}) return "All ranking sources";
      if (selected.length === 1) {{
        const labels = {json.dumps({col: col.replace("-", " ").title() for col in RANKING_COLUMNS})};
        return labels[selected[0]] || selected[0];
      }}
      return `${{selected.length}} ranking sources selected`;
    }}

    function syncRankingDropdown() {{
      const menu = el("ranking-menu");
      const inputs = [...menu.querySelectorAll('input[type="checkbox"]')];
      inputs.forEach((input) => {{
        input.checked = state.rankingSelections.has(input.value);
      }});
      el("ranking-label").textContent = rankingLabelText();
      el("ranking-toggle").setAttribute("aria-expanded", String(!menu.hidden));
      saveRankingSelections();
    }}

    function setRankingMenuOpen(open) {{
      const menu = el("ranking-menu");
      menu.hidden = !open;
      el("ranking-toggle").setAttribute("aria-expanded", String(open));
    }}

    function wireControls() {{
      el("search").addEventListener("input", (event) => {{
        state.search = event.target.value;
        renderBoard();
      }});

      el("position-filter").addEventListener("change", (event) => {{
        state.position = event.target.value;
        renderBoard();
      }});

      el("draft-filter").addEventListener("change", (event) => {{
        state.draftFilter = event.target.value;
        renderBoard();
      }});

      el("ranking-toggle").addEventListener("click", (event) => {{
        event.stopPropagation();
        setRankingMenuOpen(el("ranking-menu").hidden);
      }});

      el("ranking-menu").addEventListener("change", (event) => {{
        const target = event.target;
        if (!(target instanceof HTMLInputElement)) return;
        const selections = new Set(
          [...el("ranking-menu").querySelectorAll('input[type="checkbox"]:checked')].map((input) => input.value)
        );
        state.rankingSelections = selections.size ? selections : new Set(getSelectedRankingColumns());
        syncRankingDropdown();
        renderBoard();
      }});

      el("sort-filter").addEventListener("change", (event) => {{
        state.sortFilter = event.target.value;
        renderBoard();
      }});

      el("clear-btn").addEventListener("click", () => {{
        state.drafted.clear();
        saveDrafted();
        renderBoard();
      }});

      el("refresh-btn").addEventListener("click", async () => {{
        await loadPlayers();
      }});

      el("player-chart").addEventListener("click", (event) => {{
        const target = event.target;
        if (!(target instanceof HTMLElement)) return;
        const button = target.closest("button");
        if (!button) return;
        const nameId = button.dataset.nameId;
        if (!nameId) return;
        if (button.dataset.action === "toggle-expand") {{
          toggleExpanded(nameId);
          return;
        }}
        if (button.classList.contains("status-btn")) {{
          const drafted = button.dataset.drafted === "true";
          setDrafted(nameId, !drafted);
        }}
      }});

      document.addEventListener("click", (event) => {{
        const picker = el("ranking-picker");
        if (!(event.target instanceof Node) || !picker.contains(event.target)) {{
          setRankingMenuOpen(false);
        }}
      }});
    }}

    async function init() {{
      state.drafted = loadDrafted();
      state.expandedPlayers = loadExpanded();
      state.rankingSelections = loadRankingSelections();
      wireControls();
      syncRankingDropdown();
      try {{
        await loadPlayers();
      }} catch (error) {{
        el("player-chart").innerHTML = `<div class="empty">Could not load players from {safe_csv_name}. ${{error.message}}</div>`;
      }}
    }}

    init();
  </script>
</body>
</html>
"""


class DraftTrackerHandler(BaseHTTPRequestHandler):
    csv_path = DEFAULT_CSV

    def _send_html(self, body: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _send_json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        encoded = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _send_file(self, file_path: Path, content_type: str) -> None:
        if not file_path.exists() or not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        data = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path

        if path in {"/", "/index.html"}:
            try:
                body = render_page(self.csv_path.name)
            except FileNotFoundError as exc:
                self._send_html(
                    f"<h1>Missing rookies.csv</h1><p>{html.escape(str(exc))}</p>",
                    HTTPStatus.NOT_FOUND,
                )
                return
            self._send_html(body)
            return

        if path == "/api/players":
            try:
                players = load_players(self.csv_path)
            except FileNotFoundError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
                return
            self._send_json(players)
            return

        if path.startswith("/player_thumbnails/"):
            filename = unquote(path.removeprefix("/player_thumbnails/"))
            file_path = THUMBNAIL_DIR / filename
            content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
            self._send_file(file_path, content_type)
            return

        if path.startswith("/ras_images/"):
            filename = unquote(path.removeprefix("/ras_images/"))
            file_path = RAS_IMAGE_DIR / filename
            content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
            self._send_file(file_path, content_type)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fantasy football draft tracker")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV, help="Path to rookies.csv")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    DraftTrackerHandler.csv_path = args.csv
    server = ThreadingHTTPServer((args.host, args.port), DraftTrackerHandler)
    print(f"Serving draft tracker at http://{args.host}:{args.port}")
    print(f"Using CSV: {args.csv}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
