# GHS-BUILT-S R2023A — Global Human Settlement built-up surface

| | |
|---|---|
| Producer | EC JRC |
| Resolution | 10 m |
| Map year | 2018 (→ 2019 epoch) |
| Tiles | 35 |
| Volume | 3.4 GB |

## Status

**Done** — 35/35 tiles.

## How to download

CSV is durable. From the repo root:

```bash
python3 downloader/downloader.py -f "downloads/SEA/GHS-BUILT-S R2023A/GHS_BU_R2023A_Southeast_Asia_download_links.csv" -o downloads
```

## Legend

`GHS_BU_GLOBE_R2023A_legend.csv` — binary built-up.

## Note

This is one of **three separate JRC built-up products** in this collection, kept
distinct because they are different product generations, not epochs of one
product: R2023A (10 m, 2018), [GHS BU S1](../GHS%20BU%20S1/) (20 m, 2016), and
[GHS BU LDS](../GHS%20BU%20LDS/) (38 m, 1990–2014).
