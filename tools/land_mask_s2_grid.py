"""
Drop ocean-only tiles from a Sentinel-2 tiling grid.

WHY THIS IS NEEDED
The MOLCA matcher keeps any tile whose geometry intersects an input raster's
*footprint*. Several inputs (GSW, GLC_FCS30D, GWL_FCS30D) are continent-spanning
granules whose footprints cover open ocean even where every pixel is nodata, so the
grid does not self-prune: for SEA all 3254 tiles matched >= 2 datasets and would have
been scheduled as real per-tile work.

HOW LAND IS DECIDED
Footprint intersection is too coarse -- it is exactly what produced the problem. This
tool reads actual pixels from a reference land-cover product (ESA WorldCover by
default) inside each tile and keeps the tile only if enough of it is neither water nor
nodata. WorldCover is a good arbiter here because it is published only for land-bearing
tiles and codes permanent water explicitly (80), so ocean reads as water-or-nodata
rather than as absent data.

Measured on the SEA grid, the separation is clean:
    49MCV  land 90.8%      46QHE  land 97.7%      (keep)
    51MYN  nodata 100%     49NHJ  water 91.2%     (drop)

A tile with no reference coverage at all is DROPPED by default -- with WorldCover that
means open ocean. Pass --keep-uncovered to invert that, e.g. if the reference product
has genuine holes over land you care about.

USAGE
    python tools/land_mask_s2_grid.py \
        --grid   .../Sentinel-2_UTM_Tiling_Grid_Southeast_Asia_Historical_within.gpkg \
        --match  .../molcx_southeast_asia_2019_s2_exist.gpkg \
        --layer  WorldCover_2020 \
        --out    .../..._Historical_land_within.gpkg

`--match` is the matcher's own output gpkg, which already maps every Tile_ID to the
reference rasters covering it -- so no second spatial index is needed.
"""

import os
import sys
import argparse

sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.windows import from_bounds

from utils.path import make_sure_dir_exist

# ESA WorldCover: 80 = permanent water bodies, 0 = nodata.
DEFAULT_WATER_VALUES = (80,)
DEFAULT_NODATA_VALUES = (0,)


def land_fraction(raster_path, tile_geom_4326, water_values, nodata_values, probe=128):
    """Fraction of the tile that is neither water nor nodata, from a coarse read."""
    with rasterio.open(raster_path) as src:
        bounds = tile_geom_4326.bounds
        if src.crs is not None and src.crs.to_epsg() != 4326:
            from rasterio.warp import transform_bounds
            bounds = transform_bounds("EPSG:4326", src.crs, *bounds)
        try:
            win = from_bounds(*bounds, transform=src.transform)
            data = src.read(1, window=win, out_shape=(1, probe, probe),
                            boundless=True, fill_value=nodata_values[0])
        except Exception:
            return None
    total = data.size
    if total == 0:
        return None
    bad = np.isin(data, list(water_values) + list(nodata_values)).sum()
    return float(total - bad) / total


def main():
    ap = argparse.ArgumentParser(description="Drop ocean-only tiles from an S2 tiling grid.")
    ap.add_argument("--grid", required=True, help="Input S2 grid GPKG (Name + geometry)")
    ap.add_argument("--match", required=True, help="Matcher output GPKG (Tile_ID -> rasters)")
    ap.add_argument("--layer", default="WorldCover_2020",
                    help="Reference dataset layer name in the match file")
    ap.add_argument("--fallback-layer", default=None,
                    help="Second reference used only where --layer has no coverage. The "
                         "primary product may not span the whole AOI (WorldCover was "
                         "downloaded to the SEA bbox, so tiles east of 141.5E have none) "
                         "and those tiles would otherwise be dropped as if they were ocean.")
    ap.add_argument("--fallback-water-values", default="60",
                    help="Comma-separated water codes for the fallback layer "
                         "(default 60 = water in FROM_GLC10)")
    ap.add_argument("--fallback-nodata-values", default="0",
                    help="Comma-separated nodata codes for the fallback layer (default 0)")
    ap.add_argument("--out", required=True, help="Output GPKG path")
    ap.add_argument("--min-land", type=float, default=0.005,
                    help="Keep a tile if at least this fraction is land (default 0.5%%)")
    ap.add_argument("--keep-uncovered", action="store_true",
                    help="Keep tiles the reference product does not cover (default: drop)")
    ap.add_argument("--tile-id-column", default="Tile_ID")
    args = ap.parse_args()

    grid = gpd.read_file(args.grid)
    match = gpd.read_file(args.match)

    ref = match[match["layer"] == args.layer]
    if ref.empty:
        raise SystemExit(f"No rows with layer == {args.layer!r} in {args.match}")
    # ALL reference rasters overlapping a tile, not just one. A reference granule is
    # coarser than an S2 tile (WorldCover is 3x3 degrees), so a tile can straddle
    # several: taking only the first drops real land whenever that first granule
    # happens to cover the tile's offshore side. Sampling showed 20% of drops were
    # false this way -- 48QWJ read 0.3% land from one granule and 68.6% from another.
    ref_by_tile = {}
    for tid, path in zip(ref[args.tile_id_column], ref["Existing_data_location"]):
        ref_by_tile.setdefault(tid, []).append(path)

    fb_by_tile = {}
    fb_water = tuple(int(v) for v in args.fallback_water_values.split(",") if v.strip())
    fb_nodata = tuple(int(v) for v in args.fallback_nodata_values.split(",") if v.strip())
    if args.fallback_layer:
        fb = match[match["layer"] == args.fallback_layer]
        for tid, path in zip(fb[args.tile_id_column], fb["Existing_data_location"]):
            fb_by_tile.setdefault(tid, []).append(path)
        print(f"[land_mask] fallback '{args.fallback_layer}' covers {len(fb_by_tile)} tiles")

    print(f"[land_mask] grid tiles: {len(grid)}")
    print(f"[land_mask] reference '{args.layer}' covers {len(ref_by_tile)} tiles")

    keep, dropped_ocean, dropped_uncovered = [], 0, 0
    for i, row in enumerate(grid.itertuples(), 1):
        tid = getattr(row, "Name")
        paths = ref_by_tile.get(tid)
        water_vals, nodata_vals = DEFAULT_WATER_VALUES, DEFAULT_NODATA_VALUES
        if not paths:
            # Primary reference does not reach here; try the fallback before assuming ocean.
            paths = fb_by_tile.get(tid)
            water_vals, nodata_vals = fb_water, fb_nodata
        if not paths:
            if args.keep_uncovered:
                keep.append(tid)
            else:
                dropped_uncovered += 1
            continue
        # Keep the tile as soon as any overlapping granule shows land: each granule
        # sees only its own slice of the tile, so the maximum is the honest estimate.
        best = 0.0
        for path in paths:
            frac = land_fraction(path, row.geometry, water_vals, nodata_vals)
            if frac is not None:
                best = max(best, frac)
                if best >= args.min_land:
                    break
        if best < args.min_land:
            dropped_ocean += 1
        else:
            keep.append(tid)
        if i % 500 == 0:
            print(f"  ... {i}/{len(grid)} tiles checked, keeping {len(keep)}", flush=True)

    out = grid[grid["Name"].isin(keep)].copy().reset_index(drop=True)

    make_sure_dir_exist(args.out, is_file=True)
    layer_name = os.path.splitext(os.path.basename(args.out))[0]
    out.to_file(args.out, layer=layer_name, driver="GPKG")

    print(f"\n[land_mask] kept {len(out)} of {len(grid)} tiles "
          f"({100.0 * len(out) / max(len(grid), 1):.1f}%)")
    print(f"[land_mask]   dropped {dropped_ocean} as water/nodata, "
          f"{dropped_uncovered} as not covered by {args.layer}")
    print(f"[land_mask] wrote {args.out}")


if __name__ == "__main__":
    main()
