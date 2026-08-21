import ast, json, os, re

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
META_FILE = os.path.join(HERE, "FROM_GLC_2015_META.json")
HEADERS_FILE = os.path.join(HERE, "FROM_GLC_Headers.md")

DOWNLOAD_ENDPOINT = "https://data-starcloud.pcl.ac.cn/starcloud/api/file/downloadResource"
USER_ACCOUNT = "xiaoo"
USER_ID = "10953"
COUNTRY = "Italy"  # not present in the captured curl body -- unconfirmed guess, worked for 2010's downloadResource calls


def load_auth_headers(headers_file=HEADERS_FILE):
    """Parse the `headers = {...}` Python dict pasted into FROM_GLC_Headers.md
    (curlconverter.com's "Copy as cURL (bash)" -> python-requests output).
    The Cookie key, if present, must be uncommented -- requests reads it
    straight out of the headers dict, no separate cookies= param needed."""
    with open(headers_file) as f:
        text = f.read()
    match = re.search(r"headers\s*=\s*(\{.*?\n\})", text, re.DOTALL)
    if not match:
        raise ValueError(f"No 'headers = {{...}}' dict found in {headers_file}")
    dict_text = re.sub(r"#.*", "", match.group(1))  # strip comment lines (e.g. a commented-out Cookie)
    return ast.literal_eval(dict_text)


def adjust_to_nearest_10(value, is_latitude, is_min):
    if is_latitude:
        return max(-60, (value // 10) * 10) if is_min else min(80, ((value + 9) // 10) * 10)
    return max(-180, (value // 10) * 10) if is_min else min(180, ((value + 9) // 10) * 10)


def get_matching_tiles(min_lat, max_lat, min_lon, max_lon, meta_file=META_FILE):
    """FROM-GLC30 2015 tiles: {lon:03d}E{lat:02d}{N|S}.tif, 10x10 deg grid,
    {lon},{lat} = bottom-left corner."""
    with open(meta_file) as f:
        meta_data = json.load(f)
    names = {ele["name"] for ele in meta_data if ele["name"].endswith(".tif")}

    lat_min = adjust_to_nearest_10(min_lat, True, True)
    lat_max = adjust_to_nearest_10(max_lat, True, False)
    lon_min = adjust_to_nearest_10(min_lon, False, True)
    lon_max = adjust_to_nearest_10(max_lon, False, False)

    tiles = []
    for lat in range(int(lat_max), int(lat_min) - 10, -10):
        for lon in range(int(lon_min), int(lon_max), 10):
            lat_label = f"{abs(lat):0>2}{'N' if lat >= 0 else 'S'}"
            lon_label = f"{abs(lon):0>3}{'E' if lon >= 0 else 'W'}"
            name = f"{lon_label}{lat_label}.tif"
            if name in names:
                tiles.append(name)
            else:
                print(f"No data for {name}")
    return tiles


def get_signed_url(filename, auth_headers):
    body = {
        "objectKey": f"shared-dataset/Land_cover/fromglc2015release/{filename}",
        "resourceId": "3",
        "userAccount": USER_ACCOUNT,
        "userId": USER_ID,
        "country": COUNTRY,
        "resourceType": "REMOTE_SENSING",
    }
    r = requests.post(DOWNLOAD_ENDPOINT, headers=auth_headers, json=body, timeout=20)
    r.raise_for_status()
    data = r.json()
    return data["signedUrl"]


def generate_sea_csv(save_dir="."):
    auth_headers = load_auth_headers()
    if "Cookie" not in auth_headers:
        raise ValueError(
            f"No 'Cookie' key in {HEADERS_FILE}'s headers dict -- uncomment the "
            "'# Cookie': ... line (remove the leading '# ') before running this."
        )

    min_lat, max_lat, min_lon, max_lon = -11.5, 29.5, 91.5, 141.5
    tiles = get_matching_tiles(min_lat, max_lat, min_lon, max_lon)
    print(f"Matched {len(tiles)} tiles for SEA bbox")

    aoi = [[min_lon, max_lat], [min_lon, min_lat], [max_lon, min_lat], [max_lon, max_lat], [min_lon, max_lat]]

    rows = []
    failed = []
    for i, name in enumerate(tiles):
        try:
            url = get_signed_url(name, auth_headers)
        except Exception as e:
            print(f"[WARN] failed to get signed url for {name}: {e}")
            failed.append(name)
            continue
        rows.append({
            "region": "Southeast_Asia",
            "year": 2015,
            "map_name": "FROM_GLC30",
            "map_year": 2015,
            "type": "URL",
            "url": url,
            "aoi": aoi,
        })
        if (i + 1) % 10 == 0:
            print(f"  {i+1}/{len(tiles)} links generated")

    df = pd.DataFrame(rows)
    out_path = os.path.join(save_dir, "FROM_GLC30_2015_Southeast_Asia_download_links.csv")
    df.to_csv(out_path, index=False)
    print(f"Wrote {len(rows)} rows to {out_path}")
    if failed:
        print(f"Failed to generate links for {len(failed)} tiles: {failed}")
    return out_path


if __name__ == "__main__":
    generate_sea_csv(save_dir=HERE)
