import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))

MIN_LON, MAX_LON = 91.5, 141.5
MIN_LAT, MAX_LAT = -11.5, 29.5
STEP = 2
YEARS = [2019, 2024]


def generate_grid_csv(save_dir=HERE):
    lon_edges = []
    lon = MIN_LON
    while lon < MAX_LON:
        lon_edges.append(lon)
        lon += STEP

    lat_edges = []
    lat = MIN_LAT
    while lat < MAX_LAT:
        lat_edges.append(lat)
        lat += STEP

    rows = []
    tile_num = 0
    for lat0 in lat_edges:
        lat1 = min(lat0 + STEP, MAX_LAT)
        for lon0 in lon_edges:
            lon1 = min(lon0 + STEP, MAX_LON)
            tile_num += 1
            aoi = f"[[[{lon0}, {lat1}], [{lon1}, {lat1}], [{lon1}, {lat0}], [{lon0}, {lat0}], [{lon0}, {lat1}]]]"
            tile_id = f"t{tile_num:03d}_{lon0:.1f}E{lat0:.1f}N"
            for year in YEARS:
                rows.append({
                    "region": "Southeast_Asia",
                    "year": year,
                    "map_name": "DynamicWorld",
                    "map_year": year,
                    "type": "GEE",
                    "url": "GOOGLE/DYNAMICWORLD/V1",
                    "aoi": aoi,
                    "gee_collection_extract_method": "MODE",
                    "scale": 10,
                    "bands": "['label']",
                    "tile_id": tile_id,
                })

    print(f"{tile_num} tiles x {len(YEARS)} epochs = {len(rows)} rows")

    out_path = os.path.join(save_dir, "DynamicWorld_Southeast_Asia_download_links_2x2deg.csv")
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "region", "year", "map_name", "map_year", "type", "url",
            "aoi", "gee_collection_extract_method", "scale", "bands", "tile_id",
        ])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} rows to {out_path}")
    return out_path


if __name__ == "__main__":
    generate_grid_csv()
