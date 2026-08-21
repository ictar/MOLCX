# GLAD — UMD/GLAD Global Annual Cropland

| | |
|---|---|
| Producer | UMD GLAD + WRI |
| Resolution | 30 m (0.00025°, 8-bit LZW GeoTIFF, WGS84) |
| Map years | 2015, 2019, 2024 (full series 2015–2024 available) |
| Tiles | 24 per year × 3 years = **72 rows** |
| Epochs filled | 2015, 2019, 2024 |
| Volume | ~500 MB per year |
| Product page | https://glad.umd.edu/dataset/annual-croplands |

## Status

**Done** — 24/24 tiles in each of the three years (72 total).

## How to download

CSV is durable (open HTTP, no auth). From the repo root:

```bash
python3 downloader/downloader.py -f "downloads/SEA/GLAD/GLAD_Annual_Cropland_Southeast_Asia_download_links.csv" -o downloads
```

## No registration needed — open HTTP

Tiles are served from an open Apache directory index; no account, no key, no cookie:

```
https://glad.umd.edu/datasets/annual-croplands/<YEAR>/<TILE>.tif
```

Verified 2026-08-04: `2019/10N_100E.tif` → HTTP 200, 16.5 MB, `Content-Type: image/tiff`.
(The product page mentions `storage.googleapis.com`; the live, working host is
`glad.umd.edu` as above. GEE mirror: `projects/glad/Cropland_Annual_2015_2024/<YEAR>`.)

## How the links CSV was built

`GLAD_Annual_Cropland_Southeast_Asia_download_links.csv` — the directory index for each of
2015 / 2019 / 2024 was fetched live (223 tiles each) and filtered to the SEA AOI
(lon 91.5–141.5°E, lat −11.5–29.5°N). Every URL in the CSV therefore corresponds to a tile
that was **observed in the real listing**, not inferred.

**Tile naming is NW corner, 10°×10°** — e.g. `10N_100E` spans 0–10°N, 100–110°E. Note this
is the opposite corner convention from ESA WorldCover (SW corner); do not reuse WorldCover
tile lists here. The 24 SEA tiles per year are:

```
00N_090E 00N_100E 00N_110E 00N_120E 00N_130E 00N_140E
10N_090E 10N_100E 10N_110E 10N_120E 10N_130E
10S_110E 10S_120E 10S_130E 10S_140E
20N_090E 20N_100E 20N_110E 20N_120E
30N_090E 30N_100E 30N_110E 30N_120E 30N_130E
```

## Legend

`GLAD_Annual_Cropland_legend.csv` — columns `Class Code,Color code,Label,Description`.
Binary product: **0 = non-cropland, 100 = cropland presence**, 255 = no data.

**Cropland is 100, not 1.** The product page states "Pixel values: 100 - cropland
presence", and all 72 downloaded tiles contain only {0, 100} — confirmed by survey, no
tile contains the value 1. Published GLAD legend tables that show `1 = Cropland` describe
the **older global cropland product**, a different dataset; do not apply them here.

Colors are **not** authoritative: these files carry no embedded colour table
(`colorinterp = gray`, NULL palette), and GLAD publishes no display colours for the annual
product. The values in the CSV are project display choices — cropland reuses the LCM-10
cropland magenta `#f096ff` for cross-dataset consistency. Change them freely.

**Not to be confused with GLAD GLCLUC** (land cover land use change, the 0–255 continuous
vegetation-height/cover ramp whose legend sits in
`downloads/CCI_HRLC_data_collection/GLAD GLCLUC/legend.xlsx`). That is a different product;
this folder is the annual cropland product only.
