# GSW Yearly History — JRC Global Surface Water

| | |
|---|---|
| Producer | EC JRC (Global Surface Water Explorer) |
| Resolution | 30 m |
| Map years | 1984–2021 (annual) |
| Epochs filled | all 8 (1990, 1995, 2000, 2005, 2010, 2015, 2019, 2024→2021) |
| Tiles | 30 per epoch (240 total) |
| Volume | ~400–460 MB per epoch |

## Status

**Done** — 30/30 tiles in every one of the 8 epochs.

## How to download

CSV is durable (plain JRC URLs, not signed). **Run on the login node** — the JRC
host is not reachable from compute nodes:

```bash
python3 downloader/downloader.py -f "downloads/SEA/GSW Yearly History/GSW_Yearly_Southeast_Asia_download_links.csv" -o downloads
```

## Legend

`GSW_legend.csv` — binary water.

## Things that look like bugs but aren't

**30 tiles is the full SEA count.** GSW publishes only tiles that actually
contain water, not a complete global grid, so the tile count is much lower than
a gridded product covering the same bbox. 30 was confirmed for every year
checked.
