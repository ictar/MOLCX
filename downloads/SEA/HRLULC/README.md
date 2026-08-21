# HRLULC — JAXA HRLULC Southeast Asia v25.09

| | |
|---|---|
| Producer | JAXA EORC |
| Resolution | 10 m (1°×1° tiles, 12000×12000 px) |
| Map year | 2023 (→ 2024 epoch) |
| Product page | https://www.eorc.jaxa.jp/ALOS/en/dataset/lulc/lulc_v2509_e.htm |

## Status

**Done** — 619 tiles in `downloads/Southeast_Asia/2024/JAXA_HRLULC_SEA_2023/`, 3.8 GB, plus the
product `README_2023SEA_v25.09.txt` and `2023SEA_v25.09_overview_legend.png`.
All verified: 12000×12000, EPSG:4326, uint8, values exactly 1–15.
Every extracted file was CRC32-checked against the archive (621/621 byte-identical)
before the 5.5 GB zip was deleted.

## How to get the data — register, download in browser, extract

1. Register at https://www.eorc.jaxa.jp/ALOS/en/lulc/registration.htm — JAXA emails a
   username / password.
2. Log in to https://www.eorc.jaxa.jp/ALOS/en/lulc/data/index_v25.09.htm and download
   **"GeoTiff format of 10m equivalent resolution version of Southeast Asia"**
   → `2023SEA_v25.09.zip` (~5.2 GB).
3. Extract the tiles to:
   `downloads/Southeast_Asia/2024/JAXA_HRLULC_SEA_2023/`

Take the **10 m** version. The 50/100/250/500 m options on that page are downsampled and
would break comparability with the other 10 m datasets (LCM-10, WorldCereal).

The "Download every 1 degree tile" links are **KML index files (1.5 KB)** — a Google
Earth grid for clicking through to tiles by hand, not the data. Ignore them: the whole SEA
product is one bundled archive, and the SEA AOI covers essentially all of it.

## Links CSV

`HRLULC_Southeast_Asia_download_links.csv` records the source URL for reference:

```
https://www.eorc.jaxa.jp/ALOS/lulc/data/2023SEA_v25.09.zip
```

Static path, no session token. It is **Basic-auth gated** (`401 ... Basic realm`
unauthenticated), so the batch downloader can only use it with credentials passed as a
header — hence the browser route above. To script it instead:

```powershell
$b64 = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("USER:PASS"))
$env:JAXA_LULC_HEADERS = "{""Authorization"": ""Basic $b64""}"
```

(the CSV's `request_headers` column already points at `JAXA_LULC_HEADERS`).

## Legend

`HRLULC_legend.csv` — 15 classes, taken from `README_2023SEA_v25.09.txt` **inside the
archive** (authoritative) and confirmed against pixel values, which are exactly 1–15.

An earlier version of this legend was transcribed from the product web page and had three
classes in the wrong slots — the page lists Mangrove among the forest types, but the
actual codes are 12 Rubber / 13 Oil Palm / 14 Mangrove Forest / 15 Bare. If you took a
copy of the legend before 2026-08-04, replace it.
