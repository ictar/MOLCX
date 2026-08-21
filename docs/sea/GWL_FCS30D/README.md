# GWL_FCS30D — Global Wetland with Fine Classification System, 30 m

| | |
|---|---|
| Producer | CAS AIR |
| Resolution | 30 m |
| Map years | 2000–2022 (annual) |
| Epochs filled | 2000, 2005, 2010, 2015, 2019, 2024→2022 |
| Tiles | 71 per epoch |
| Volume | ~262–268 MB per epoch |

## Status

**Done** — 71/71 tiles in all 6 epochs.

## How to download

CSV is durable. From the repo root:

```bash
python3 downloader/downloader.py -f "downloads/SEA/GWL_FCS30D/GWL_FCS30D_Southeast_Asia_download_links.csv" -o downloads
```

## Legend

`GWL_FCS30_legend.xlsx` — binary wetland.

## Note

Wetland-only binary companion to [GLC_FCS30D](../GLC_FCS30D/), same source
family and same 71-tile SEA grid. It starts at 2000, so **1990 and 1995 are
correctly empty** — the product does not cover them.
