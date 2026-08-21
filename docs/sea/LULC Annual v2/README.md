# LULC Annual v2 — Esri / Impact Observatory annual land use land cover

| | |
|---|---|
| Producer | Impact Observatory / Microsoft / Esri |
| Resolution | 10 m |
| Map years | 2019, 2024 (series runs 2017–2024) |
| Epochs filled | 2019, 2024 |
| Tiles | Sentinel-2 MGRS squares — 49 intersect the SEA bbox |
| Volume | 5.0 GB (2019), 4.1 GB (2024) |

## Status

**Done.** 2024 → 49/49. 2019 → 47/49 (see below).

## How to download

CSV is durable (plain Azure blob URLs). **Run on the login node** — Azure Blob
is blocked from compute nodes:

```bash
python3 downloader/downloader.py -f "downloads/SEA/LULC Annual v2/ESRI_Annual_LULC_Southeast_Asia_download_links.csv" -o downloads
```

## Legend

`ESRI_Annual_LULC_legend.csv` — multi-class.

## Things that look like bugs but aren't

**2019 is missing MGRS tiles 47L and 54N, and that is a source gap.** Both
return genuine 404s from the archive itself, and both exist fine for 2024. Do
not re-run trying to recover them — 47/49 is the complete 2019 result.
