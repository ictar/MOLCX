# WorldCereal — ESA WorldCereal 2021 v100, temporary crops

| | |
|---|---|
| Producer | ESA WorldCereal Consortium |
| Resolution | 10 m |
| Map year | 2021 (→ 2019 epoch, nearest available) |
| Tiles | 16 SEA AEZs |
| DOI | https://doi.org/10.5281/zenodo.7875105 |

## Status

**Done** — 16/16 SEA AEZ tiles in
`downloads/Southeast_Asia/2019/WorldCereal_temporarycrops_2021/`, 3.8 GB
(re-uploaded 2026-08-19).

Files are named `<aez_id>_tc-annual_temporarycrops_<start>_<end>_classification.tif`,
one per AEZ, with a season window that differs per AEZ — that is expected, since
each agro-ecological zone has its own crop calendar.

## How to download

Not a `downloader.py` dataset — the source publishes one global zip per
product/season, so `fetch_sea_aez.py` in this folder range-fetches only the SEA
AEZs out of it:

```bash
python3 downloads/SEA/WorldCereal/fetch_sea_aez.py
```

It is resumable (complete files are skipped) and retries dropped connections,
which Zenodo does often. It hard-fails rather than silently proceeding if it
cannot match all 16 AEZs. Output goes to
`downloads/Southeast_Asia/2019/WorldCereal_temporarycrops_2021/`.

**Only 2.81 GB is transferred, not 15.5 GB** — see below for how.

## Fetching only the SEA AEZs — `fetch_sea_aez.py`

The archive stores **one independently-deflated entry per AEZ** (106 total), with the
`aez_id` in each filename, and Zenodo honours HTTP Range requests. So individual entries
can be pulled without downloading the archive. `fetch_sea_aez.py` does this:

1. Range-reads the zip64 central directory from the tail of the file.
2. Selects the 16 AEZs whose polygon intersects the SEA AOI (lon 91.5–141.5°E,
   lat −11.5–29.5°N), computed from `WorldCereal_AEZ.geojson`.
3. Range-fetches each entry's compressed payload and inflates it with `zlib`,
   verifying the inflated size against the central directory.

| | Full archive | SEA-only |
|---|---|---|
| Transferred | 15.5 GB | **2.81 GB** |
| On disk | ~40 GB global | **3.99 GB** |

Resumable (complete files are skipped) and it retries dropped connections, which Zenodo
does often. It hard-fails rather than silently proceeding if it cannot match all 16 AEZs.

## Background: no per-tile SEA subset is published

Checked 2026-08-04:
- Zenodo record 7875105 publishes **one zip per product/season**, all global. The relevant
  one here is `WorldCereal_2021_tc-annual_temporarycrops_classification.zip` = **15.5 GB**
  (verified reachable, HTTP 200, content-length 15,500,797,967).
- `WorldCereal_AEZ.geojson` (106 AEZ polygons) carries only season metadata
  (`sos`/`eos` per crop type) — **no per-AEZ file paths**.
- Probed and rejected: `services.terrascope.be/download/WorldCereal/...` (404),
  `ewoc-data.s3...` (404), `esa-worldcereal.s3...` (NoSuchBucket).
- The only official region-subset path is the interactive web viewer
  https://hub.esa-worldcereal.org/ (draw an AOI, then download) — a manual, non-scriptable
  flow, so it cannot back a reusable links CSV.

**Decision:** the CSV pulls the global zip via `URL_UNARCHIVE`, then the SEA AOI is carved
out afterwards. Budget disk for it: 15.5 GB zip + extracted global tiles before carving.
The archive contains per-AEZ GeoTIFFs, so extraction can be filtered to the SEA AEZs
(intersect `WorldCereal_AEZ.geojson` with lon 91.5–141.5°E, lat −11.5–29.5°N) to avoid
writing the full global set to disk.

**Note on the epoch:** WorldCereal is a single-year (2021) product. It is mapped to the
2019 epoch here as the nearest available; there is no 2019 or 2024 WorldCereal edition.

## Legend

`WorldCereal_legend.csv` — columns `Class Code,Color code,Label,Description`.
Binary product: 0 = no temporary crops, 100 = temporary crops, 255 = no data.

Colours are the producer's own, taken from `temporarycrops.qml` inside the
`QGIS_stylefiles.zip` published with the Zenodo record — not invented. Note the QML also
sets alpha (0 → 89/255 semi-transparent, 255 → fully transparent), which the flat CSV
cannot express; re-use the .qml directly in QGIS if you need that.

Confidence layers (a separate 24.9 GB zip) are **not** included in the CSV; add a row if
they are needed.
