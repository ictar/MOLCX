# GL30 / GlobeLand30 — NGCC global land cover, 30 m

| | |
|---|---|
| Producer | NGCC (China) |
| Resolution | 30 m |
| Map years | 2000, 2010, 2020, 2025 |
| Epochs filled | 2000, 2010, 2019 (←2020), 2024 (←2025) |
| Tiles | 67 per epoch (268 total) |
| Volume | 3.2 GB |
| Portal | `cloudcenter.tianditu.gov.cn` |

## Status

**Done** — 268/268 tiles, verified 2026-07-30 (every raster opens, valid
georeferencing, class codes match the legend).

## Read this before trying to download

**`downloader.py` and a durable links CSV cannot work here.** Two independent
constraints, both confirmed the hard way:

- **China-gated.** The portal sits behind a Huawei CloudWAF that returns
  **HTTP 418 to non-China IPs even with a valid fresh cookie.** This is not a
  credentials problem and copying cookies cannot fix it.
- **Links expire in minutes.** The portal mints a single-use package per tile, so
  a pre-generated CSV is dead on arrival — this is what produced 67 empty files
  on the first attempt.

`download_tiles.py` therefore mints and downloads **one tile at a time**.

## How to download

1. Send this whole folder (~3.5 MB without data) to someone in China — it is
   self-contained. Or use a China VPN yourself.
2. They follow `朋友操作说明.md` inside it — written in Chinese for a
   non-expert: cookie capture, the command, and what to do when blocked.
3. One command per epoch, resumable, handles rate-limiting unattended:
   ```bash
   python download_tiles.py 2025
   ```
4. They send back the `Southeast_Asia/` folder.

**Archives arrive as `.rar`**, not zip. If they arrive unextracted:
`pip install unrar-cffi`. Each archive holds one `.tif` plus a boundary
shapefile, `.tfw`, `.prj` and a `_MAT.xls` class-statistics sheet — only the
`.tif` is kept.

## Legend

`GL30_legend.csv` / `.xlsx` — multi-class, values 10–100.

## Things that look like bugs but aren't

- **The epochs are 2000/2010/2020/2025, not 2019.** An earlier note claiming
  "2000/2010/2019" was wrong. 2025 is a newer epoch the current portal serves.
- **The 2025 grid file is byte-identical to 2020's**, so
  `GlobeLand30_2020.*.geojson` is reused for it. The tile grid is identical
  across all four epochs.

## Downstream gotchas

- **Two nodata values, and `nodata` is unset in the GeoTIFF tags.** 255 is the
  documented nodata, but **0 also appears and is not in the legend**. It is an
  artifact of the older epochs, decreasing over time: 2000 → all 67 tiles
  (~1.2% of pixels), 2010 → all 67, 2020 → 6 tiles (~0.5%), 2025 → none.
  **Preprocessing must mask both 0 and 255**, or 2000/2010 carry ~1% spurious
  "class 0" pixels into any change analysis.
- **17 UTM zones** across the AOI (EPSG:32646–32654 north, 32747–32754 south).
  Each tile is in its own zone, so reprojection to a common grid is required
  before mosaicking — unlike the lat/lon-gridded products here.
