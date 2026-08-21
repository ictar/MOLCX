# FROM-GLC30 — Finer Resolution Observation and Monitoring, 30 m

> **Note on this repo copy.** The `WRS2_ascending_0/` and `WRS2_descending_0/` shapefiles
> that `2010/generate_sea_links.py` reads are **not included here** — they are 35 MB of
> USGS reference data, re-downloadable from
> <https://www.usgs.gov/landsat-missions/landsat-shapefiles-and-kml-files>, and the CSV
> they produce (`2010/FROM_GLC30_2010_Southeast_Asia_download_links.csv`) is already
> committed. You only need them to regenerate that CSV for a different AOI.
> The full set is on the work filesystem at `downloads/SEA/FROM-GLC30/`.



Two vintages, one per subfolder: **`2010/`** and **`2015/`**. They fill
different epochs rather than competing for one, so both are kept.

| | 2010 | 2015 |
|---|---|---|
| Producer | Tsinghua University / PCL | Tsinghua University / PCL |
| Resolution | 30 m (Landsat-5) | 30 m |
| Epoch filled | 2010 | 2015 |
| Structure | WRS-2 scene archive, UTM per scene | 10°×10° lat/lon grid |
| On disk | 211 scenes, 12 GB | 27 tiles, 1.4 GB |
| Portal | [`id=4`](https://data-starcloud.pcl.ac.cn/iearthdata/map?id=4&r_id=4) | [`id=3`](https://data-starcloud.pcl.ac.cn/iearthdata/map?id=3&r_id=3) |

## Status

**Both done.** 2010 → 211/211 scenes, full coverage. 2015 → 27/36 grid cells,
which is complete (see below).

## How to download

Both use [shared mechanism B](../README.md#shared-mechanism-b--downloadresource-link-generation).
Everything needed is already in each subfolder. If the auth in that subfolder's
`FROM_GLC_Headers.md` is still valid (~7 days):

```bash
# 2010
cd downloads/SEA/FROM-GLC30/2010
python3 generate_sea_links.py
cd /leonardo/home/userexternal/xtan0001/MOLCX
python3 downloader/downloader.py -f "downloads/SEA/FROM-GLC30/2010/FROM_GLC30_2010_Southeast_Asia_download_links.csv" -o downloads
```

```bash
# 2015
cd downloads/SEA/FROM-GLC30/2015
python3 generate_sea_links.py
cd /leonardo/home/userexternal/xtan0001/MOLCX
python3 downloader/downloader.py -f "downloads/SEA/FROM-GLC30/2015/FROM_GLC30_2015_Southeast_Asia_download_links.csv" -o downloads
```

If auth expired, redo mechanism B's steps 1–3 in that subfolder first. Each
subfolder's `generate_sea_links.py` reads its own `FROM_GLC_Headers.md`, so the
two vintages hold independent auth.

**Run the downloader immediately** — minted URLs expire ~1 hour later.

## Things that look like bugs but aren't

- **2015 gives 27 tiles, not 36.** Nine of the 36 grid cells covering the SEA
  bbox are genuinely absent from the source: `090E10S, 090E20S, 100E20S`
  (southern Indonesia/Java) and `130E10N, 130E20N, 130E30N, 140E10N, 140E20N,
  140E30N` (Philippines area). Confirmed against the full source listing, not
  just a failed export. **If you instead see 23**, that is a different problem —
  check `get_matching_tiles`'s latitude loop bound, which once excluded the
  southernmost row via an off-by-one (fixed 2026-07-24).
- **The 2010 portal card is titled "Global Land Cover-Hierarchy"**, not
  "30-m Resolution Global Land Cover 2010". Searching the portal UI for a "2010"
  label will not find it.
- **2010 ships as per-scene `.tif.tar.gz`, UTM-projected per scene** — not a
  lat/lon grid like every other product here. Reprojecting and mosaicking to the
  common SEA grid is a separate downstream step.

## Not used: FROMGLC30_V002

A fourth product ("Global 30-m Annual Land Cover Dynamics 2000–2024",
[`id=66`](https://data-starcloud.pcl.ac.cn/iearthdata/map?id=66&r_id=66)) would
cover 2000–2024 annually from one source. **Deliberately not used** — no
published paper or documentation for it could be found, unlike every other
FROM-GLC vintage. Filling an epoch from an unverifiable-provenance product
trades a known gap for an unknown one. Revisit only if documentation surfaces.

## Source layout

- **2010**: `resourceId="4"`, WRS-2 path/row scenes; `WRS2_descending_0/` in the
  subfolder is the scene index.
- **2015**: `{lon:03d}E{lat:02d}{N|S}.tif`, 10°×10° bottom-left corner,
  `resourceId="3"`, `objectKey` prefix `Land_cover/fromglc2015release/`.

## Legend

Shared with FROM-GLC10 — pixel values 10/20/30/40/50/60/80/90 match exactly
across all three vintages, so they are treated as one product family.
Citation for 2010: Yu, L., Wang, J., Li, X. et al. (2014), *A multi-resolution
global land cover dataset through multisource data aggregation*, Science China
Earth Sciences 57(10), 2317–2329, https://doi.org/10.1007/s11430-014-4919-z.
