# GHS BU LDS — Global Human Settlement built-up, Landsat data series

| | |
|---|---|
| Producer | EC JRC |
| Resolution | 38 m |
| Map years | 1990, 2000, 2014 |
| Epochs filled | 1990, 2000, 2015 |
| Tiles | **1 per epoch** (single mosaic, not a grid) |
| Volume | 177 MB per epoch |

## Status

**Done** — all three epochs, 1 file each.

## How to download

CSV is durable. From the repo root:

```bash
python3 downloader/downloader.py -f "downloads/SEA/GHS BU LDS/GHS_BU_LDS_Southeast_Asia_download_links.csv" -o downloads
```

## Legend

`GHS_BU_legend.csv` — binary built-up.

## Things that look like bugs but aren't

**An expected count of 1 is correct.** This product ships a **single mosaic file
per epoch**, not a tile grid. A folder with one `.tif` in it is a complete
download here, not a truncated one.
