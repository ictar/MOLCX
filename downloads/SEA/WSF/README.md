# WSF — DLR World Settlement Footprint

| | |
|---|---|
| Producer | DLR |
| Resolution | 10 m |
| Map years | 2015 (`WSF2015_v2`), 2019 (`WSF2019_v1`) |
| Epochs filled | 2015, 2019 |
| Tiles | 325 per epoch (2° grid, SW-corner naming) |
| Volume | 1.3 GB (2019) |

## Status

**Both epochs done.** 2019 → 325/325 tiles, 1.3 GB. 2015 → 325/325 tiles, 1.9 GB
(downloaded 2026-08-19; all rasters verified to open, EPSG:4326, uint8,
2.2 MB–38 MB per tile, zero failures).

## How to download

Both CSVs are durable (plain public URLs, no auth, no expiry). **Cap
concurrency** — DLR's host drops connections under load:

```bash
# 2019
MOLCAP_MAX_WORKERS=2 python3 downloader/downloader.py -f "downloads/SEA/WSF/WSF_Southeast_Asia_download_links.csv" -o downloads

# 2015
MOLCAP_MAX_WORKERS=2 python3 downloader/downloader.py -f "downloads/SEA/WSF/WSF2015_Southeast_Asia_download_links.csv" -o downloads
```

Output goes to `2019/WSF_2019/` and `2015/WSF_2015/` respectively.

## The two years are different products with different URL layouts

This is the one thing that makes WSF awkward: **WSF2015 is not "another year of
the same URLs."** It is a separate release (`v2` vs `v1`) with a different
directory structure, which is why the 2019 CSV could not simply be edited.

| | WSF2019 | WSF2015 |
|---|---|---|
| Layout | **flat** — all tifs in one directory | **one subdirectory per tile** |
| URL | `.../WSF2019/files/WSF2019_v1_<lon>_<lat>.tif` | `.../WSF2015/files/WSF2015_v2_<lon>_<lat>/WSF2015_v2_<lon>_<lat>.tif` |

Note the tile name is repeated in the 2015 path — once as the folder, once as
the file. Each 2015 tile folder also carries `_overview.png`, `_thumbnail.png`,
`.aux.xml` and `_stac.json` siblings; only the `.tif` is wanted.

Both use the same **2° grid named by SW corner**, so the SEA tile list is
identical between years: **325 tiles**, out of 546 candidate footprints in the
AOI box. The other 221 are ocean-only and are simply not published — that is a
source characteristic, not a gap.

A whole-globe COG bundle also exists at
`.../WSF2015/files/Global/wsf2015_global_cog.zip` — ignore it; the per-tile
route is far smaller for a regional AOI.

## How the 2015 CSV was built

The directory index at `https://download.geoservice.dlr.de/WSF2015/files/` is an
open Apache listing — 5,138 tile folders globally. It was fetched live, parsed
for `WSF2015_v2_<lon>_<lat>` names, and intersected with the SEA AOI
(lon 91.5–141.5°E, lat −11.5–29.5°N). **Every URL in the CSV corresponds to a
folder observed in the real listing**, not one inferred from a grid formula.

Verified 2026-08-19: sample tiles HEAD-check HTTP 200 (2.2–19.7 MB each), and a
live two-tile download through `downloader.py` produced valid rasters —
22487×22488, EPSG:4326, uint8, values {0, 255}.

To regenerate, re-fetch that index and re-filter; there is no auth or token to
refresh.

## Legend

`WSF_legend.csv` — binary built-up: **0 = non-built-up, 255 = built-up**.

## Related

DLR also produces [GUF](../GUF/), which fills the 2010 epoch and is
**email-only**. DLR will often recommend WSF as a GUF replacement; for this
project it is not one, since WSF does not reach back to 2010.
