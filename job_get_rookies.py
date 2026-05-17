#%%

from pathlib import Path
from collections.abc import Mapping
import re
import unicodedata
from urllib.parse import urlparse
import requests
import pandas as pd
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parent
THUMBNAIL_DIR = ROOT / "player_thumbnails"
MAIN_TABLE_PATH = ROOT / "MainTable.csv"
RAS_IMAGE_DIR = ROOT / "ras_images"


def normalize_name(value: object) -> str:
    """
    Normalize a player name so we can join records from different sources.
    """
    text = "" if value is None else str(value)
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "", text)
    return text


def extract_link_href(link_value: object) -> str:
    """
    Extract the href from the HTML anchor stored in MainTable.csv.
    """
    text = "" if link_value is None else str(link_value)
    match = re.search(r'href="([^"]+)"', text, flags=re.IGNORECASE)
    return match.group(1) if match else text


def save_ras_images(players: pd.DataFrame, output_dir: Path) -> None:
    """
    Download one image per player from the RAS page link in MainTable.csv.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    for _, row in players.iterrows():
        page_link = extract_link_href(row.get("Link"))
        full_name = row.get("full_name", "unknown")
        if not page_link:
            print(f"⋯ Skipping {full_name} (no RAS link)")
            continue

        player_slug = normalize_name(full_name) or normalize_name(row.get("name_id"))
        image_base = output_dir / f"{row['index']:03d}_{player_slug}"
        existing_files = list(output_dir.glob(f"{image_base.name}.*"))

        if existing_files:
            print(f"✓ {full_name}: image already exists")
            continue

        try:
            result = download_ras_image_with_selenium(page_link)
            if result is None:
                print(f"⋯ {full_name}: no downloadable image found")
                continue
            image_bytes, image_url, content_type = result
            suffix = Path(urlparse(image_url).path).suffix.lower()
            if not suffix:
                suffix = {
                    "image/png": ".png",
                    "image/jpeg": ".jpg",
                    "image/jpg": ".jpg",
                    "image/webp": ".webp",
                    "image/gif": ".gif",
                }.get(content_type, ".jpg")
            image_path = image_base.with_suffix(suffix)
            image_path.write_bytes(image_bytes)
            print(f"✓ {full_name}: saved image to {image_path}")
        except Exception as exc:
            print(f"✗ {full_name}: image download failed - {exc}")


def capture_paste_image_canvas_with_selenium(page_url: str) -> bytes | None:
    """
    Open a RAS page in Selenium and capture the PasteImage canvas as PNG.
    """
    try:
        from selenium import webdriver
        from selenium.webdriver.firefox.options import Options as FirefoxOptions
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.common.by import By
    except ImportError as exc:
        raise RuntimeError("Selenium is required to download RAS images. Install the selenium package first.") from exc

    options = FirefoxOptions()
    options.add_argument("--headless")

    driver = webdriver.Firefox(options=options)
    try:
        driver.get(page_url)
        WebDriverWait(driver, 15).until(lambda d: d.execute_script("return document.readyState") == "complete")
        canvas = WebDriverWait(driver, 15).until(lambda d: d.find_element(By.CSS_SELECTOR, "#PasteImage canvas"))
        return canvas.screenshot_as_png
    finally:
        driver.quit()


def download_ras_image_with_selenium(page_url: str) -> tuple[bytes, str, str] | None:
    """
    Use Selenium to render the page and capture the PasteImage canvas.
    """
    print(f"Opening RAS page in Selenium: {page_url}")
    image_bytes = capture_paste_image_canvas_with_selenium(page_url)
    if not image_bytes:
        return None
    return image_bytes, page_url, "image/png"


def fetch_sleeper_player_thumb(player_id: int) -> bytes:
    """
    Fetch a Sleeper player thumbnail image.

    Args:
        player_id: Sleeper player id used in the thumbnail filename
    """
    url = f"https://sleepercdn.com/content/nfl/players/thumb/{player_id}.jpg"

    headers = {
        "Accept": "image/avif,image/webp,image/png,image/svg+xml,image/*;q=0.8,*/*;q=0.5",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Accept-Language": "en-US,en;q=0.9",
        "Connection": "keep-alive",
        "Host": "sleepercdn.com",
        "Referer": "https://dynasty-daddy.com/",
        "Sec-Fetch-Dest": "image",
        "Sec-Fetch-Mode": "no-cors",
        "Sec-Fetch-Site": "cross-site",
        "Sec-Fetch-Storage-Access": "none",
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:150.0) Gecko/20100101 Firefox/150.0",
    }

    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    return response.content


def fetch_player_details(slug: str) -> dict:
    """
    Fetch a single player's detail payload from dynasty-daddy.

    Args:
        slug: Player slug used in the details filename, e.g. "bijanrobinsonrb"
    """
    url = f"https://dynasty-daddy.com/api/v1/player/details/{slug}"

    headers = {
        "Accept": "application/json, text/plain, */*",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Accept-Language": "en-US,en;q=0.9",
        "Connection": "keep-alive",
        "Host": "dynasty-daddy.com",
        "Referer": f"https://dynasty-daddy.com/fantasy-rankings/{slug}",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:150.0) Gecko/20100101 Firefox/150.0",
    }

    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    return response.json()


def extract_profile_json(details: dict) -> object:
    """
    Pull profile[0].profile_json out of a dynasty-daddy details payload.
    """
    profile = details.get("profile")
    if not isinstance(profile, list) or not profile:
        return None

    first_profile = profile[0]
    if not isinstance(first_profile, dict):
        return None

    return first_profile.get("profile_json")


def fetch_player_profile_json(slug: str) -> object:
    """
    Fetch a player's profile_json payload from dynasty-daddy.
    """
    details = fetch_player_details(slug)
    return extract_profile_json(details)


def flatten_json(value: object) -> dict[str, object]:
    """
    Flatten nested JSON-like data into CSV-friendly columns.
    """
    flattened: dict[str, object] = {}

    def clean_path(path: list[str]) -> str:
        cleaned = "_".join(part for part in path if part)
        while "__" in cleaned:
            cleaned = cleaned.replace("__", "_")
        return cleaned.strip("_")

    def walk(node: object, path: list[str]) -> None:
        if isinstance(node, Mapping):
            if not node:
                flattened[clean_path(path)] = ""
                return
            for key, child in node.items():
                walk(child, path + [str(key)])
            return

        if isinstance(node, list):
            if not node:
                flattened[clean_path(path)] = ""
                return
            for idx, child in enumerate(node):
                walk(child, path + [str(idx)])
            return

        key = clean_path(path)
        if node is None:
            flattened[key] = ""
        elif isinstance(node, (str, int, float, bool)):
            flattened[key] = node
        else:
            flattened[key] = str(node)

    walk(value, [])
    return flattened


def save_player_thumbnails(players: pd.DataFrame, output_dir: Path) -> None:
    """
    Download Sleeper thumbnails for each player in the dataframe.

    Uses sleeper_id for the filename and skips rows without a valid id.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    for _, row in players.iterrows():
        sleeper_id = row.get("sleeper_id")
        name_id = row.get("name_id")
        full_name = row.get("full_name", "unknown")

        if pd.isna(sleeper_id) or str(sleeper_id).strip() == "":
            print(f"⋯ Skipping {full_name} (no sleeper_id)")
            continue

        try:
            player_id = int(float(sleeper_id))
        except (TypeError, ValueError):
            print(f"⋯ Skipping {full_name} (invalid sleeper_id: {sleeper_id})")
            continue

        filename = f"{row['index']:03d}_{player_id}_{name_id}.jpg"
        image_path = output_dir / filename

        if image_path.exists():
            print(f"✓ {full_name}: thumbnail already exists")
            continue

        try:
            image_bytes = fetch_sleeper_player_thumb(player_id)
            image_path.write_bytes(image_bytes)
            print(f"✓ {full_name}: saved thumbnail to {image_path}")
        except Exception as exc:
            print(f"✗ {full_name}: thumbnail download failed - {exc}")


def save_player_profiles(players: pd.DataFrame) -> pd.DataFrame:
    """
    Fetch player profile_json payloads and add them to the dataframe.
    """
    enriched_rows: list[dict[str, object]] = []

    for _, row in players.iterrows():
        slug = str(row.get("name_id", "")).strip()
        full_name = row.get("full_name", "unknown")

        if not slug:
            print(f"⋯ Skipping {full_name} (no name_id slug)")
            enriched_rows.append({})
            continue

        try:
            profile_json = fetch_player_profile_json(slug)
            enriched_rows.append(flatten_json(profile_json))
            print(f"✓ {full_name}: fetched profile_json")
        except Exception as exc:
            print(f"✗ {full_name}: profile_json fetch failed - {exc}")
            enriched_rows.append({})

    enriched_df = players.reset_index(drop=True).copy()
    profile_df = pd.DataFrame(enriched_rows)
    profile_df = profile_df.rename(columns=lambda col: col.removeprefix("profile_"))
    return pd.concat([enriched_df, profile_df], axis=1)

def fetch_player_data(market_id: int):
    """
    Fetch player data from dynasty-daddy.com API
    
    Args:
        market_id: The market ID (integer at the end of the filename)
    """
    url = f"https://dynasty-daddy.com/api/v1/player/all/market/{market_id}"
    
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Accept-Language": "en-US,en;q=0.9",
        "Connection": "keep-alive",
        "Host": "dynasty-daddy.com",
        "If-None-Match": 'W/"e071b-q4JPxoIEi539DUR7D1FikKvNomQ"',
        "Referer": "https://dynasty-daddy.com/fantasy-rankings",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:150.0) Gecko/20100101 Firefox/150.0"
    }
    
    response = requests.get(url, headers=headers)
    response.raise_for_status()
    
    return response.json()

def fetch_player_today_data(market_id: int):
    """
    Fetch today's player data from dynasty-daddy.com API
    
    Args:
        market_id: The market ID (query parameter)
    """
    url = "https://dynasty-daddy.com/api/v1/player/all/today"
    
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Accept-Language": "en-US,en;q=0.9",
        "Connection": "keep-alive",
        "Host": "dynasty-daddy.com",
        "Referer": "https://dynasty-daddy.com/fantasy-rankings",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:150.0) Gecko/20100101 Firefox/150.0"
    }
    
    params = {"market": market_id}
    
    response = requests.get(url, headers=headers, params=params)
    response.raise_for_status()
    
    return response.json()

player_data = fetch_player_today_data(14)

# Convert player_data to dataframe with specific columns
player_df = pd.DataFrame(player_data)
player_df = player_df[['name_id', 'sleeper_id', 'full_name', 'team', 'position', 'age', 'experience']]

main_table_df = pd.read_csv(MAIN_TABLE_PATH, encoding="utf-8-sig")
main_table_df["name_key"] = main_table_df["Name"].map(normalize_name)
main_table_df["pos_key"] = main_table_df["Pos"].map(normalize_name)

ranking_sources = {
 0:'keep-trade-cut',
 2:'dynasty-process',
 3:'fantasy-navigator',
 6:'adp-daddy',
 #9:'pro-football-network',
 12:'draft-sharks',
 14:'dynasty-daddy'
 }

# Example usage: fetch market data and convert to dataframes by source


dataframes = {}

for market_id, source_name in ranking_sources.items():
    try:
        data = fetch_player_data(market_id)
        # Convert data to dataframe
        df = pd.DataFrame(data)
        
        # Keep only name_id and sf_trade_value columns
        df = df[['name_id', 'sf_trade_value']]
        
        # Create 0-1 scaled version of trade value
        min_val = df['sf_trade_value'].min()
        max_val = df['sf_trade_value'].max()
        df['sf_trade_value_scaled'] = (df['sf_trade_value'] - min_val) / (max_val - min_val)
        
        # Store in dictionary with source name as key
        dataframes[source_name] = df
        
        print(f"✓ {source_name}: {len(df)} players")
    except Exception as e:
        print(f"✗ {source_name}: Error - {e}")

print("\nDataframes by source:")
for source_name, df in dataframes.items():
    print(f"\n{source_name}:")
    print(df.head())

# Combine all dataframes by name_id
combined_df = None
for source_name, df in dataframes.items():
    df_copy = df[['name_id', 'sf_trade_value_scaled']].copy()
    df_copy.columns = ['name_id', source_name]
    
    if combined_df is None:
        combined_df = df_copy
    else:
        combined_df = combined_df.merge(df_copy, on='name_id', how='outer')

# Calculate stats across sources
scaled_columns = [col for col in combined_df.columns if col != 'name_id']
combined_df['high_scaled_value'] = combined_df[scaled_columns].max(axis=1)
combined_df['low_scaled_value'] = combined_df[scaled_columns].min(axis=1)
combined_df['median_scaled_value'] = combined_df[scaled_columns].median(axis=1)
combined_df['mean_scaled_value'] = combined_df[scaled_columns].mean(axis=1)

# Sort by mean scaled value (descending)
combined_df = combined_df.sort_values('mean_scaled_value', ascending=False, ignore_index=True)

# Filter combined_df by name_id of rookies (experience = 0)
rookie_name_ids = player_df[player_df['experience'] == 0]['name_id'].values
rookie_name_ids = [name_id for name_id in rookie_name_ids if not str(name_id).endswith('pi')]
filtered_combined_df = combined_df[combined_df['name_id'].isin(rookie_name_ids)]

drop_name_ids = ['trinidadchamblissqb', 'leveonmossrb']
filtered_combined_df = filtered_combined_df[~filtered_combined_df['name_id'].isin(drop_name_ids)]

filtered_combined_df = filtered_combined_df.reset_index(drop=True).reset_index(drop=False)
filtered_combined_df['index'] = filtered_combined_df['index'] + 1  # Start index at 1 for labeling

filtered_combined_df[filtered_combined_df['name_id'].str.contains('lev')]


# Add player metadata for labeling
filtered_combined_df = filtered_combined_df.merge(
    player_df[['name_id', 'full_name', 'position', 'sleeper_id']],
    on='name_id',
    how='left'
)


filtered_combined_df["name_key"] = filtered_combined_df["full_name"].map(normalize_name)
filtered_combined_df["pos_key"] = filtered_combined_df["position"].map(normalize_name)
filtered_combined_df = filtered_combined_df.merge(
    main_table_df[["name_key", "pos_key", "RAS", "Round", "Pick", "Draft Team", "Link"]],
    on=["name_key", "pos_key"],
    how="left",
)
filtered_combined_df = filtered_combined_df.rename(
    columns={
        "RAS": "ras_score",
        "Round": "draft_round",
        "Pick": "draft_pick",
        "Draft Team": "draft_team",
    }
)

name_mapping = {
    'jmaritaylorrb': 'Jaguars',
    'terionstewartrb': 'Cheifs',
}
mask = filtered_combined_df['name_id'].isin(name_mapping)
filtered_combined_df.loc[mask, 'draft_team'] = filtered_combined_df.loc[mask, 'name_id'].map(name_mapping)

filtered_combined_df = filtered_combined_df.drop(columns=["name_key", "pos_key"])

#filtered_combined_df[filtered_combined_df['draft_team'].isna()]
                     
save_ras_images(filtered_combined_df, RAS_IMAGE_DIR)

print(f"\n\nFiltered to {len(filtered_combined_df)} rookie players (experience = 0)")
#save_player_thumbnails(filtered_combined_df, THUMBNAIL_DIR)
#filtered_combined_df = save_player_profiles(filtered_combined_df)
#filtered_combined_df = save_player_profiles(filtered_combined_df)
filtered_combined_df.to_csv('rookies.csv', index=False) 
