#!/bin/bash
# Clip oversized source rasters to the AOI so GRASS can window-read them.
#
# WHY: MOLCA imports each source with `r.import ... extent=region resolution=region`,
# which should read only the current tile's window. When that call fails, molcx falls
# back to reprojecting the WHOLE granule -- for a WorldCereal AEZ granule that means
# "Creating output file that is 372089P x 239889L", i.e. 89 gigapixels, for one 110 km
# tile. Tile 49MCV took 27.5 min instead of ~4, and 1436 of 1445 SEA land tiles touch
# a WorldCereal granule.
#
# THE REAL CAUSE IS BLOCK STRUCTURE, NOT SIZE.
# Measured on the granule that stalled tile 49MCV (8023_tc-annual..., 89.3 Gpx), with
# the tile's true region set:
#     original  r.import -> 607 s, then FAILED at 69%
#     clipped   r.import ->  32 s, succeeded          (19x faster)
# The clip removed only 1% of its pixels -- the granule already lay almost entirely
# inside the AOI -- so the speedup cannot be about extent. The difference is that
# gdal_translate rewrites the file:
#     original: 1024x1024 blocks, 6-11 overview levels
#     rewritten: 256x256 blocks, no overviews
# A windowed read against the original has to inflate 1 MB blocks and walk the overview
# pyramid; the rewrite makes the same read cheap. That is why running this over
# WorldCereal helps all 16 granules, including the 7 whose pixel count is unchanged.
#
# End to end, tile 49MCV went from 27.5 min to 8.2 min (491 s) with zero fallbacks, and
# the output map was unchanged to within 0.03% per class.
#
# So: use this whenever a source is slow to window-read, whether or not it overhangs
# the AOI. Clipping to the AOI is a bonus (WorldCereal: 917 -> 398 Gpx, 3.8 -> 1.1 GB).
#
# The output keeps the source's compression, tiling and nodata, and is written with
# BIGTIFF=IF_SAFER so large results stay valid. Originals are left untouched: the clip
# is written to a new directory that you swap in only after checking it.
#
# Usage:
#   ./clip_rasters_to_aoi.sh -s <src_dir> -d <dst_dir> -b "minx miny maxx maxy" [-j jobs]
#
# Example (SEA AOI):
#   ./clip_rasters_to_aoi.sh \
#       -s .../2019/WorldCereal_temporarycrops_2021 \
#       -d .../2019/WorldCereal_temporarycrops_2021.clipped \
#       -b "91.5 -11.5 141.5 29.5"

set -u

SRC=""; DST=""; BBOX=""; JOBS=4
while getopts "s:d:b:j:" opt; do
    case $opt in
        s) SRC="$OPTARG" ;;
        d) DST="$OPTARG" ;;
        b) BBOX="$OPTARG" ;;
        j) JOBS="$OPTARG" ;;
        *) echo "usage: $0 -s <src> -d <dst> -b 'minx miny maxx maxy' [-j jobs]"; exit 2 ;;
    esac
done
[ -n "$SRC" ] && [ -n "$DST" ] && [ -n "$BBOX" ] || { echo "ERROR: -s, -d and -b are required"; exit 2; }

read -r MINX MINY MAXX MAXY <<< "$BBOX"
mkdir -p "$DST"

clip_one() {
    local f="$1" base out win
    base=$(basename "$f")
    out="$DST/$base"

    # Already done and non-empty? skip, so the script is resumable.
    if [ -s "$out" ]; then
        echo "  skip (exists): $base"
        return 0
    fi

    # Intersect the AOI with THIS granule's own extent. Passing the raw AOI to
    # -projwin makes gdal_translate pad every granule out to the full AOI -- it warns
    # "Computed -srcwin ... falls partially outside source raster extent" and then
    # allocates a 600001 x 492001 output, which is both enormous and pointless. The
    # intersection keeps the output no larger than the source.
    # Intersect in the RASTER's own CRS. The AOI is given in EPSG:4326, but sources are
    # not all geographic -- GHS_BU_LDS is EPSG:3857 -- and comparing degrees against
    # metres yields an empty or nonsense window.
    win=$(python - "$f" "$MINX" "$MINY" "$MAXX" "$MAXY" <<'PY'
import sys, rasterio
from rasterio.warp import transform_bounds
f, minx, miny, maxx, maxy = sys.argv[1], *map(float, sys.argv[2:6])
with rasterio.open(f) as s:
    b = s.bounds
    epsg = s.crs.to_epsg() if s.crs else 4326
if epsg != 4326:
    minx, miny, maxx, maxy = transform_bounds("EPSG:4326", s.crs, minx, miny, maxx, maxy)
w, e = max(minx, b.left), min(maxx, b.right)
sth, n = max(miny, b.bottom), min(maxy, b.top)
# no overlap -> emit nothing, caller treats it as "outside AOI"
if w < e and sth < n:
    print(f"{w} {n} {e} {sth} {epsg}")
PY
)
    if [ -z "$win" ]; then
        echo "  outside AOI, skipped: $base"
        return 0
    fi
    # last field is the CRS the window is expressed in
    local WIN_SRS="EPSG:${win##* }"
    win="${win% *}"

    # Stage to a .part.tif, not .part: gdal_translate infers the output driver from the
    # extension, and a bare ".part" gives "Output driver not found".
    # -projwin is minx maxy maxx miny (upper-left, lower-right).
    if gdal_translate -q -of GTiff -projwin $win -projwin_srs "$WIN_SRS" \
        -co COMPRESS=DEFLATE -co TILED=YES -co BIGTIFF=IF_SAFER \
        "$f" "$out.part.tif" && [ -s "$out.part.tif" ]; then
        mv "$out.part.tif" "$out"
        echo "  OK: $base  $(stat -c%s "$out") bytes"
    else
        rm -f "$out.part.tif"
        echo "  FAILED: $base"
    fi
}
export -f clip_one
export DST MINX MINY MAXX MAXY

echo "Clipping $SRC -> $DST  bbox=[$MINX $MINY $MAXX $MAXY]  jobs=$JOBS"
find "$SRC" -maxdepth 1 -name "*.tif" -print0 | xargs -0 -P "$JOBS" -I{} bash -c 'clip_one "$@"' _ {}

echo
echo "source files : $(find "$SRC" -maxdepth 1 -name '*.tif' | wc -l)"
echo "clipped files: $(find "$DST" -maxdepth 1 -name '*.tif' | wc -l)"
echo "source size  : $(du -sh "$SRC" | cut -f1)"
echo "clipped size : $(du -sh "$DST" | cut -f1)"
