#!/usr/bin/env python3
"""
Add Sentinel-2 tiles to a regional tiling grid (e.g. "Sentinel-2_UTM_Tiling_Grid_Siberia Static_within.gpkg").

The regional grids keep only the tiles lying entirely within the region polygon ("within"). Tiles that cross
the region boundary by a few kilometres are therefore missing, although CCI HRLC products are delivered for
them, and the matcher (mode s2_grid_reference_matcher) never builds MOLCA / MOLCOPA for them. This script takes
their footprints from the global Sentinel-2 grid (Sentinel-2_UTM_Tiling_Grid.gpkg, where every tile is a
GeometryCollection of the tile polygon and a label point), keeps the polygon, and appends them to the regional
grid with the same columns. The result is written to a new file; the input grid is never modified.

Usage
-----
# tiles given on the command line
python tools/add_tiles_to_region_grid.py --global_grid Sentinel-2_UTM_Tiling_Grid.gpkg \
    --region_grid "Sentinel-2_UTM_Tiling_Grid_Siberia Static_within.gpkg" \
    --tids 41UQT 42UYC 43UGT 44UQC 45XXA --out "Sentinel-2_UTM_Tiling_Grid_Siberia Static_within_plus.gpkg"

# every tile delivered by CCI (one tile id per line, e.g. from ls <CCI_DIR> | grep -oE '[0-9]{2}[A-Z]{3}' | sort -u)
python tools/add_tiles_to_region_grid.py ... --tids_file cci_tids.txt --out ...
"""
import argparse
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd


def polygon_of(geom):
    """The tile polygon of a global-grid geometry (GeometryCollection of polygon + point), else the geometry."""
    if geom.geom_type == "GeometryCollection":
        polys = [g for g in geom.geoms if g.geom_type in ("Polygon", "MultiPolygon")]
        if len(polys) != 1:
            raise ValueError(f"expected one polygon in the GeometryCollection, got {len(polys)}")
        return polys[0]
    return geom


def main():
    # parameter parsing
    parser = argparse.ArgumentParser(description="Add Sentinel-2 tiles from the global grid to a regional grid.")
    parser.add_argument("--global_grid", required=True, help="Sentinel-2_UTM_Tiling_Grid.gpkg (all tiles)")
    parser.add_argument("--region_grid", required=True, help="Regional grid to extend (not modified)")
    parser.add_argument("--tids", nargs="*", default=[], help="Tile ids to add")
    parser.add_argument("--tids_file", default=None, help="File with one tile id per line")
    parser.add_argument("--out", required=True, help="Output GeoPackage (new file)")
    parser.add_argument("--name_col", default="Name", help="Tile id column in both grids (default Name)")
    args = parser.parse_args()

    tids = list(args.tids)
    if args.tids_file:
        tids += [line.strip() for line in Path(args.tids_file).read_text().splitlines() if line.strip()]
    tids = sorted(set(tids))
    if not tids:
        sys.exit("[ERROR] no tile ids: give --tids or --tids_file")
    out = Path(args.out)
    if out.resolve() == Path(args.region_grid).resolve():
        sys.exit("[ERROR] --out must be a new file, not the regional grid itself")

    # read the grids (region grid is a subset of the global grid, so we can use the global grid to get the missing tiles)
    region = gpd.read_file(args.region_grid)
    world = gpd.read_file(args.global_grid).to_crs(region.crs)
    col = args.name_col

    already = sorted(set(tids) & set(region[col]))
    to_add = [t for t in tids if t not in set(region[col])]
    unknown = sorted(set(to_add) - set(world[col]))
    if unknown:
        sys.exit(f"[ERROR] not in the global grid: {unknown}")

    new = world[world[col].isin(to_add)].copy()
    new["geometry"] = new.geometry.apply(polygon_of)
    new = new[[c for c in region.columns if c in new.columns]].reindex(columns=region.columns)
    merged = gpd.GeoDataFrame(pd.concat([region, new], ignore_index=True), geometry="geometry", crs=region.crs)

    out.parent.mkdir(parents=True, exist_ok=True)
    merged.to_file(out, driver="GPKG")
    print(f"regional grid: {len(region)} tiles; already there: {len(already)}; added: {len(new)} {sorted(new[col])}")
    print(f"written: {out} ({len(merged)} tiles)")


if __name__ == "__main__":
    main()
