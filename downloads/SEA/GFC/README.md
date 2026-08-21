# GFC — JRC Global Forest Cover

| | |
|---|---|
| Producer | EC JRC |
| Resolution | 10 m |
| Map year | 2020 (→ 2019 epoch) |
| Tiles | 28 |
| Volume | 3.9 GB |

## Status

**Done** — 28/28 SEA tiles.

## How to download

CSV is durable (plain URLs, no auth, no expiry). From the repo root:

```bash
python3 downloader/downloader.py -f "downloads/SEA/GFC/GFC_Southeast_Asia_download_links.csv" -o downloads
```

## Legend

`GFC_legend.csv` — binary forest / non-forest.

## Note

Ocean-only tiles 404 in the source and are excluded from the CSV by design.
28 is the full count, not a truncated download.
