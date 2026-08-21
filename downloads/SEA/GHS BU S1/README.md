# GHS BU S1 — Global Human Settlement built-up, Sentinel-1

| | |
|---|---|
| Producer | EC JRC |
| Resolution | 20 m |
| Map year | 2016 (→ **2019** epoch) |
| Tiles | 387 |
| Volume | 153 MB |

## Status

**Done** — 387/387 tiles.

## How to download

CSV is durable. From the repo root:

```bash
python3 downloader/downloader.py -f "downloads/SEA/GHS BU S1/GHS_BU_S1_Southeast_Asia_download_links.csv" -o downloads
```

## Legend

`GHS_BU_legend.csv` — binary built-up.

## Note

**This is a 2016 map and it fills the 2019 epoch**, not 2015. An earlier version
of Table 2 placed it under 2015; that was a table error and has been corrected.
The data has always been in `2019/GHS_BU_S1_2016`.
