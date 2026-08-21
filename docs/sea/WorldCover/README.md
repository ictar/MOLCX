# WorldCover — ESA global land cover, 10 m

| | |
|---|---|
| Producer | ESA |
| Resolution | 10 m |
| Map years | 2020, 2021 |
| Epochs filled | 2019 (←2020), 2024 (←2021) |
| Tiles | 176 per epoch |
| Volume | 5.7 GB (2020), 5.5 GB (2021) |

## Status

**Done** — 176/176 tiles in both epochs.

## How to download

Both CSVs are durable. **Two files, one per epoch — run both** from the repo
root:

```bash
python3 downloader/downloader.py -f "downloads/SEA/WorldCover/WorldCover_Southeast_Asia_2020_download_links.csv" -o downloads
python3 downloader/downloader.py -f "downloads/SEA/WorldCover/WorldCover_Southeast_Asia_2021_download_links.csv" -o downloads
```

## Legend

`ESA_WC_legend.csv` — 11 classes.

## Note

**Tile naming is the SW corner.** [GLAD](../GLAD/) uses the NW corner for
similar-looking names — do not reuse a tile list across the two.
