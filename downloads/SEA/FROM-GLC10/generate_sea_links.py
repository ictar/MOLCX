import ast, json, os, re

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
META_FILE = os.path.join(HERE, "FROM_GLC_2017_META.json")
HEADERS_FILE = os.path.join(HERE, "FROM_GLC_Headers.md")

DOWNLOAD_ENDPOINT = "https://data-starcloud.pcl.ac.cn/starcloud/api/file/downloadResource"
USER_ACCOUNT = "xiaoo"
USER_ID = "10953"
COUNTRY = "Italy"  # not present in the captured curl body -- unconfirmed guess, worked for 2010/2015's downloadResource calls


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


def get_matching_tiles(min_lat, max_lat, min_lon, max_lon, meta_file=META_FILE):
    """FROM-GLC10 2017 tiles: fromglc10v01_{lat}_{lon}.tif, 2x2 deg grid,
    {lat},{lon} = bottom-left corner. Keep any tile whose [lon,lon+2] x
    [lat,lat+2] square overlaps the bbox (proper interval overlap, not the
    4-corner-membership check the original script used -- that check happens
    to work for a bbox much larger than each tile, which is our case, but a
    real overlap test is simpler to trust)."""
    with open(meta_file) as f:
        meta_data = json.load(f)

    tiles = []
    for ele in meta_data:
        if not ele["name"].endswith(".tif"):
            continue
        lat, lon = ele["name"].split(".")[0].split("_")[1:]
        lat, lon = int(lat), int(lon)
        if lon + 2 > min_lon and lon < max_lon and lat + 2 > min_lat and lat < max_lat:
            tiles.append(ele["name"])
    return tiles


def get_signed_url(filename, auth_headers):
    body = {
        "objectKey": f"shared-dataset/Land_cover/fromglc10_2017v01/{filename}",
        "resourceId": "1",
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
            "year": 2019,
            "map_name": "FROM_GLC10",
            "map_year": 2017,
            "type": "URL",
            "url": url,
            "aoi": aoi,
        })
        if (i + 1) % 20 == 0:
            print(f"  {i+1}/{len(tiles)} links generated")

    df = pd.DataFrame(rows)
    out_path = os.path.join(save_dir, "FROM_GLC10_Southeast_Asia_download_links.csv")
    df.to_csv(out_path, index=False)
    print(f"Wrote {len(rows)} rows to {out_path}")
    if failed:
        print(f"Failed to generate links for {len(failed)} tiles: {failed}")
    return out_path


if __name__ == "__main__":
    generate_sea_csv(save_dir=HERE)
