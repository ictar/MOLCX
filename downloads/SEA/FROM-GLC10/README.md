# FROM-GLC10 — Finer Resolution Observation and Monitoring, 10 m

| | |
|---|---|
| Producer | Tsinghua University / PCL |
| Resolution | 10 m |
| Map year | 2017 (→ 2019 epoch) |
| Tiles | 468 (2°×2°, bottom-left corner naming) |
| Volume | 7.1 GB |
| Portal | https://data-starcloud.pcl.ac.cn/iearthdata/map?id=1&r_id=1 |

## Status

**Done** — 468/468 SEA-intersecting tiles, full coverage, no known gaps.

## How to download

Uses [shared mechanism B](../README.md#shared-mechanism-b--downloadresource-link-generation)
— links are signed and expire, so they must be minted fresh.

If the auth in `FROM_GLC_Headers.md` is still valid (~7 days), just run:

```bash
cd downloads/SEA/FROM-GLC10
python3 generate_sea_links.py
cd /leonardo/home/userexternal/xtan0001/MOLCX
python3 downloader/downloader.py -f "downloads/SEA/FROM-GLC10/FROM_GLC10_Southeast_Asia_download_links.csv" -o downloads
```

If it has expired, redo mechanism B's steps 1–3 first (capture → convert →
paste into `FROM_GLC_Headers.md` with the Cookie line uncommented). No script
edits are needed — `generate_sea_links.py` reads that file directly.

**Run the downloader immediately after generating** — the minted URLs expire
~1 hour later.

## Source layout

Tiles are named `fromglc10v01_{lat}_{lon}.tif` on a 2°×2° grid,
`resourceId="1"`, `objectKey` prefix `Land_cover/fromglc10_2017v01/`.

## Legend

`FROM_GLC_2017_legend.csv`. Pixel values 10/20/30/40/50/60/80/90 are identical
across all three FROM-GLC vintages, so this legend also applies to
[FROM-GLC30](../FROM-GLC30/).
