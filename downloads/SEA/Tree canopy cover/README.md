# Tree canopy cover — Hansen / UMD / Google / USGS / NASA Global Forest Change

| | |
|---|---|
| Producer | Hansen, UMD, Google, USGS, NASA |
| Resolution | 30 m |
| Map year | 2000 (→ **2000** epoch) |
| Version | GFC-2024-v1.12 |
| Tiles | 30 (10°×10°) |
| Size | 5.4 GB |
| Product page | https://storage.googleapis.com/earthenginepartners-hansen/GFC-2024-v1.12/download.html |

## Status

**Done** — 30/30 tiles in `downloads/Southeast_Asia/2000/TreeCanopyCover_2000/`,
5.4 GB. All verified: 40000×40000, EPSG:4326, 1 arc-second (0.00025°), uint8,
values within 0–100.

## How to download

CSV is durable — plain public GCS URLs, no registration, no key. From the repo
root:

```bash
python3 downloader/downloader.py -f "downloads/SEA/Tree canopy cover/Hansen_TreeCanopyCover_Southeast_Asia_download_links.csv" -o downloads
```

Takes about 45 seconds. Regenerate the CSV with `generate_sea_links.py` in this
folder if the version ever needs changing.

URL pattern:

```
https://storage.googleapis.com/earthenginepartners-hansen/GFC-2024-v1.12/
  Hansen_GFC-2024-v1.12_treecover2000_<TILE>.tif
```

**Tile naming is NW corner, 10°×10°** — `10N_100E` spans 0–10°N, 100–110°E. Same grid as
[GLAD](../GLAD/), so that tile list was reused. This is the opposite convention from ESA
WorldCover (SW corner); do not mix the lists.

## Things that look like bugs but aren't

- **8 of the 30 tiles are ~12.7 MB** while land tiles are hundreds of MB. Those
  are the all-ocean granules Hansen publishes "for completeness". Expected, not
  truncated.
- **The version in the URL affects the filename only.** `treecover2000` is the
  fixed year-2000 baseline and is **byte-identical across GFC v1.8, v1.11, v1.12
  and v1.13** (same MD5, same 319,865,459 bytes for granule `00N_110E`). Only the
  loss/gain layers are recomputed per release, so there is no need to chase the
  newest version.

## This band is continuous, not binary

Table 1 lists this dataset as "Binary (forest)". **It is not.** `treecover2000`
is *percentage canopy closure* for vegetation taller than 5 m, encoded 0–100 per
pixel — the only continuous raster in this collection. Confirmed in the
downloaded data: sampled tiles span the full 0–100 range.

Consequences:

- The legend CSV cannot be a class table. `Hansen_TreeCanopyCover_legend.csv` documents
  the value meaning instead, and says so explicitly.
- To use this as a forest/non-forest layer for MOLCA harmonization, **a threshold must be
  chosen** — 30% canopy closure is the usual convention (and the one FAO-aligned products
  tend to assume), but 10% and 25% are also in common use. This is a decision for the
  legend-mapping step, not something to bake in silently here.
- There is no nodata value set on these rasters (`nodata = None`); 0 means genuinely 0%
  canopy, including over water.

## Not the same as the `GFC` folder

`downloads/SEA/GFC/` holds **JRC Global Forest Cover 2020**, a different product from a
different producer. Both are forest layers; keep them distinct. This one is named
`Hansen_TreeCanopyCover` throughout to avoid the collision.

## Other bands in the same release

Only `treecover2000` was needed here. The same URL pattern serves other bands if they are
ever wanted — `lossyear`, `gain`, `datamask`, `first`, `last` — by substituting the band
name in the filename.

## Citation

Hansen, M. C. et al. (2013), *High-Resolution Global Maps of 21st-Century Forest
Cover Change*, Science 342, 850–853, https://doi.org/10.1126/science.1244693.

The provider requires the credit line: **"Hansen/UMD/Google/USGS/NASA"**.
