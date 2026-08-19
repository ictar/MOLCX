"""
Sentinel-2 UTM Tiling Grid Generator
====================================

Builds a Sentinel-2 (MGRS) tiling grid GeoPackage covering an Area of Interest,
for use as `matcher.s2_grid_path` in the MOLCX usecase configs.

WHY THIS EXISTS:
The MOLCA pipeline defines its AOI *only* through the S2 grid file given to
`matcher.s2_grid_reference_matcher` -- there is no bounding-box config key. The
per-region grids shipped with the project (Africa, Siberia, Amazonia) were clipped
from a global ESA grid that is not available on this machine, so regions without a
grid (e.g. Southeast Asia) are generated offline here instead.

The output carries only the two columns the matcher actually reads -- `Name`
(the MGRS tile id) and `geometry` (EPSG:4326) -- matching the schema of the
existing `*_within.gpkg` grids.

HOW TILES ARE BUILT:
Each S2 tile is a 109,800 m square defined in its own UTM zone (100 km of unique
extent plus a 4,900 m overlap on each side). Tiles are therefore constructed in
UTM and then reprojected to EPSG:4326, so the output polygons carry the real
trapezoidal shape rather than a lat/lon approximation.

The MGRS 100 km square origins come from the `mgrs` library, which is the same
authority `utils.epsg.get_epsg_from_tileid` assumes for zone/hemisphere parsing.

USAGE:
    python tools/gen_s2_grid_from_bbox.py \
        --bbox 91.5 -11.5 141.5 29.5 \
        -o "/path/Sentinel-2_UTM_Tiling_Grid_Southeast_Asia_Historical_within.gpkg"

    python tools/gen_s2_grid_from_bbox.py \
        --aoi downloads/SEA/sea_aoi_bounding_box.geojson \
        -o "/path/grid.gpkg"
"""

import os
import sys
import argparse

sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import geopandas as gpd
import numpy as np
from pyproj import Transformer
from shapely.geometry import box, Polygon

from utils.epsg import get_epsg_from_tileid
from utils.path import make_sure_dir_exist

# Sentinel-2 tiles are 109800m squares: 100km of unique extent plus overlap.
S2_TILE_SIZE = 109800

# A tile's north-west corner sits at a fixed offset from the north-west corner of
# its MGRS 100km square. Verified against the shipped ESA grids, where every tile
# lands on x = ...9980 and y = ...0040 (e.g. 34PHB spans 799980..909780 easting,
# 1590240..1700040 northing, for an MGRS corner of 800000/1600000).
S2_ORIGIN_DX = -20
S2_ORIGIN_DY = 40

# MGRS latitude bands, 8 degrees each, from 80S up to 84N. 'I' and 'O' are unused.
LAT_BANDS = "CDEFGHJKLMNPQRSTUVWX"

# The northernmost band 'X' is 12 degrees tall rather than 8.
BAND_HEIGHT = 8
BAND_MIN_LAT = -80


def band_bounds(band):
    """Return the (min_lat, max_lat) covered by an MGRS latitude band letter."""
    idx = LAT_BANDS.index(band)
    lat0 = BAND_MIN_LAT + idx * BAND_HEIGHT
    lat1 = lat0 + (12 if band == "X" else BAND_HEIGHT)
    return lat0, lat1


def zone_bounds(zone):
    """Return the (min_lon, max_lon) covered by a UTM zone number."""
    lon0 = -180 + (zone - 1) * 6
    return lon0, lon0 + 6


def candidate_zones_bands(minx, miny, maxx, maxy):
    """Yield the (zone, band) pairs whose nominal extent overlaps the AOI bbox."""
    for zone in range(1, 61):
        lon0, lon1 = zone_bounds(zone)
        if lon1 < minx or lon0 > maxx:
            continue
        for band in LAT_BANDS:
            lat0, lat1 = band_bounds(band)
            if lat1 < miny or lat0 > maxy:
                continue
            yield zone, band


def tile_ids_for(zone, band, mgrs_encoder):
    """
    Return the MGRS 100km square ids that exist inside one zone/band.

    Rather than reimplementing the MGRS 100km lettering scheme (which shifts per
    zone and hemisphere), probe the band on a grid of points and let the `mgrs`
    library report which squares are actually there.
    """
    lon0, lon1 = zone_bounds(zone)
    lat0, lat1 = band_bounds(band)
    prefix = f"{zone:02d}{band}"

    ids = set()
    # ~0.1 degree probing is comfortably finer than a 100km square at any latitude
    # in this AOI, so no square inside the band is missed.
    for lat in np.arange(lat0 + 0.05, lat1, 0.1):
        for lon in np.arange(lon0 + 0.05, lon1, 0.1):
            try:
                code = mgrs_encoder.toMGRS(float(lat), float(lon), MGRSPrecision=0)
            except Exception:
                continue
            if code.startswith(prefix):
                ids.add(code[:5])
    return sorted(ids)


def tile_geometry(tile_id, mgrs_encoder, to_wgs84_cache):
    """
    Build one S2 tile polygon in EPSG:4326.

    The tile's UTM origin is recovered by asking `mgrs` for the corner of its
    100km square, then the full 109800m footprint is laid out in UTM and
    reprojected.
    """
    epsg = int(get_epsg_from_tileid(tile_id))

    # MGRSToUTM gives the south-west corner of the 100km square in that zone's UTM;
    # the tile hangs down-and-right from the square's north-west corner.
    _, _, easting, northing = mgrs_encoder.MGRSToUTM(tile_id)

    west = easting + S2_ORIGIN_DX
    north = northing + 100000 + S2_ORIGIN_DY
    east = west + S2_TILE_SIZE
    south = north - S2_TILE_SIZE

    if epsg not in to_wgs84_cache:
        to_wgs84_cache[epsg] = Transformer.from_crs(
            f"EPSG:{epsg}", "EPSG:4326", always_xy=True
        )
    transformer = to_wgs84_cache[epsg]

    # Densify each edge so the reprojected polygon keeps its curved UTM shape.
    xs, ys = [], []
    steps = 10
    corners = [(west, south), (east, south), (east, north), (west, north), (west, south)]
    for (x0, y0), (x1, y1) in zip(corners[:-1], corners[1:]):
        for t in np.linspace(0, 1, steps, endpoint=False):
            xs.append(x0 + (x1 - x0) * t)
            ys.append(y0 + (y1 - y0) * t)
    xs.append(corners[0][0])
    ys.append(corners[0][1])

    lons, lats = transformer.transform(xs, ys)
    return Polygon(zip(lons, lats))


def gen_grid(minx, miny, maxx, maxy, out_path, layer_name=None):
    import mgrs

    encoder = mgrs.MGRS()
    aoi = box(minx, miny, maxx, maxy)

    print(f"[gen_s2_grid] AOI bbox: {minx}, {miny}, {maxx}, {maxy}")

    pairs = list(candidate_zones_bands(minx, miny, maxx, maxy))
    print(f"[gen_s2_grid] Probing {len(pairs)} zone/band combinations ...")

    tile_ids = set()
    for zone, band in pairs:
        found = tile_ids_for(zone, band, encoder)
        tile_ids.update(found)
    print(f"[gen_s2_grid] Found {len(tile_ids)} candidate tiles, building geometries ...")

    cache = {}
    names, geoms = [], []
    for tid in sorted(tile_ids):
        try:
            geom = tile_geometry(tid, encoder, cache)
        except Exception as exc:
            print(f"  ! skipping {tid}: {exc}")
            continue
        # Keep only tiles that really touch the AOI. The probe grid works on the
        # nominal zone/band rectangle, so edge tiles can fall outside it.
        if not geom.intersects(aoi):
            continue
        names.append(tid)
        geoms.append(geom)

    gdf = gpd.GeoDataFrame({"Name": names, "geometry": geoms}, crs="EPSG:4326")
    gdf = gdf.sort_values("Name").reset_index(drop=True)

    make_sure_dir_exist(out_path, is_file=True)
    layer = layer_name or os.path.splitext(os.path.basename(out_path))[0]
    gdf.to_file(out_path, layer=layer, driver="GPKG")

    print(f"[gen_s2_grid] Wrote {len(gdf)} tiles -> {out_path} (layer={layer})")
    print(f"[gen_s2_grid] Bounds: {gdf.total_bounds}")
    zones = sorted({int(n[:2]) for n in gdf['Name']})
    print(f"[gen_s2_grid] UTM zones: {zones}")
    return gdf


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate a Sentinel-2 UTM tiling grid GPKG covering an AOI."
    )
    parser.add_argument(
        "--bbox", nargs=4, type=float, metavar=("MINX", "MINY", "MAXX", "MAXY"),
        help="AOI bounding box in EPSG:4326 (lon/lat)",
    )
    parser.add_argument(
        "--aoi", help="Path to an AOI vector file; its total_bounds is used as the bbox"
    )
    parser.add_argument("-o", "--out", required=True, help="Output GPKG path")
    parser.add_argument("-l", "--layer", help="Output layer name (defaults to the file stem)")
    args = parser.parse_args()

    if args.bbox:
        minx, miny, maxx, maxy = args.bbox
    elif args.aoi:
        aoi_gdf = gpd.read_file(args.aoi)
        if aoi_gdf.crs is not None and aoi_gdf.crs.to_epsg() != 4326:
            aoi_gdf = aoi_gdf.to_crs(4326)
        minx, miny, maxx, maxy = aoi_gdf.total_bounds
    else:
        parser.error("one of --bbox or --aoi is required")

    gen_grid(minx, miny, maxx, maxy, args.out, args.layer)
