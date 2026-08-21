import ast, json, os, re
from collections import defaultdict

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import Polygon

HERE = os.path.dirname(os.path.abspath(__file__))
META_FILE = os.path.join(HERE, "FROM_GLC_2010_META.json")
WRS2_DESCENDING_SHP = os.path.join(HERE, "WRS2_descending_0", "WRS2_descending.shp")
HEADERS_FILE = os.path.join(HERE, "FROM_GLC_Headers.md")


def find_paths_rows_of_Landsat_by_range(min_lat, max_lat, min_lon, max_lon):
    """WRS-2 path/rows intersecting the given lat/lon bbox (descending-pass grid)."""
    wrs2 = gpd.read_file(WRS2_DESCENDING_SHP)
    query_bbox = Polygon([(min_lon, min_lat), (max_lon, min_lat), (max_lon, max_lat), (min_lon, max_lat)])
    results = wrs2[wrs2.intersects(query_bbox)]
    paths_rows = results[["PATH", "ROW"]].drop_duplicates()
    print(f"Number of path/row: {paths_rows.shape}")
    return paths_rows


def get_path_rows_from_name(name):
    parts = name.split("_")[0][2:]
    path, row = parts[:3], parts[3:]
    return int(path), int(row)

DOWNLOAD_ENDPOINT = "https://data-starcloud.pcl.ac.cn/starcloud/api/file/downloadResource"
USER_ACCOUNT = "xiaoo"
USER_ID = "10953"
COUNTRY = "Italy"  # not present in the captured curl body — unconfirmed guess, worked but should be re-verified against a real captured request if downloadResource calls ever fail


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


def get_matching_scenes(min_lat, max_lat, min_lon, max_lon, meta_file=META_FILE):
    with open(meta_file) as f:
        meta_data = json.load(f)

    metas = defaultdict(list)
    for ele in meta_data:
        if not ele["name"].lower().startswith("l5"):
            continue
        path, row = get_path_rows_from_name(ele["name"])
        metas[f"{path}_{row}"].append(ele)

    paths_rows_df = find_paths_rows_of_Landsat_by_range(min_lat, max_lat, min_lon, max_lon)

    scenes = []
    for _, row_info in paths_rows_df.iterrows():
        path, row = row_info["PATH"], row_info["ROW"]
        for ele in metas.get(f"{path}_{row}", []):
            if ele["name"].endswith(".tif.tar.gz"):
                scenes.append(ele["name"])
    return scenes


def path_from_filename(name):
    if name.lower().startswith("l5"):
        return name[2:5]
    m = re.match(r"p(\d+)r", name, re.IGNORECASE)
    return m.group(1)


def get_signed_url(filename, auth_headers):
    path = path_from_filename(filename)
    body = {
        "objectKey": f"shared-dataset/Land_cover/FROMGLCTM_GZ/{path}/{filename}",
        "resourceId": "4",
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
    scenes = get_matching_scenes(min_lat, max_lat, min_lon, max_lon)
    print(f"Matched {len(scenes)} scenes for SEA bbox")

    aoi = [[min_lon, max_lat], [min_lon, min_lat], [max_lon, min_lat], [max_lon, max_lat], [min_lon, max_lat]]

    rows = []
    failed = []
    for i, name in enumerate(scenes):
        try:
            url = get_signed_url(name, auth_headers)
        except Exception as e:
            print(f"[WARN] failed to get signed url for {name}: {e}")
            failed.append(name)
            continue
        rows.append({
            "region": "Southeast_Asia",
            "year": 2010,
            "map_name": "FROM_GLC",
            "map_year": 2010,
            "type": "URL_UNARCHIVE",
            "url": url,
            "aoi": aoi,
        })
        if (i + 1) % 20 == 0:
            print(f"  {i+1}/{len(scenes)} links generated")

    df = pd.DataFrame(rows)
    out_path = os.path.join(save_dir, "FROM_GLC30_2010_Southeast_Asia_download_links.csv")
    df.to_csv(out_path, index=False)
    print(f"Wrote {len(rows)} rows to {out_path}")
    if failed:
        print(f"Failed to generate links for {len(failed)} scenes: {failed}")
    return out_path


if __name__ == "__main__":
    generate_sea_csv(save_dir=HERE)
