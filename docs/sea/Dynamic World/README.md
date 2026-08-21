# Dynamic World — near-real-time 10 m land cover

| | |
|---|---|
| Producer | WRI / Google |
| Resolution | 10 m |
| Map years | 2019, 2024 (collection starts 27/06/2015) |
| Epochs filled | 2019, 2024 |
| Source | GEE collection `GOOGLE/DYNAMICWORLD/V1` |

## Status

**Done.** 2019 → 375 tif + 33 `.empty` (3.1 GB); 2024 → 372 tif + 32 `.empty`
(3.1 GB).

## How to download

Needs [shared mechanism A (GEE OAuth)](../README.md#shared-mechanism-a--gee-oauth)
first. Then, from the repo root:

```bash
MOLCAP_MAX_WORKERS=10 python3 downloader/downloader.py \
  -f "downloads/SEA/Dynamic World/DynamicWorld_Southeast_Asia_download_links_2x2deg.csv" \
  -o downloads -k ""
```

This takes **multiple days** — run it detached, not in a foreground shell.
`run_resumable.sh` restarts a downloader that has already exited; it never kills
a live one, so it is safe to leave running.

To regenerate the CSV (e.g. after changing the AOI or epochs):
`python3 generate_2x2_grid.py`.

Credentials for three Google accounts are in this folder
(`credentials_account1/2/3`) — see mechanism A for how to select one.

## Why 2°×2° tiles

The whole SEA bbox cannot be composited in one GEE export — it needs ~115,000
Sentinel-2 scenes, and an attempt ran 8+ hours to ~30% before failing. Larger
sub-region tiles do not help either: one region-year burned 413,204 EECU-s to
reach 42% of stage 0, against a 3.6M monthly allowance, because
`ee.Reducer.mode()` over ~26k images is far less efficient than many small
reductions where `filterBounds` cuts the collection first.

A 2°×2° land tile completes for ~7,000–8,700 EECU-s. Total compute is roughly
conserved across tile sizes, but small tiles fail cheaply (~45 min lost, not
hours) and give real progress visibility on a multi-day unattended run.

Adjacent tiles are hard-clipped to their own AOI (`clip(aoi)` + `region=aoi`),
so there is no pixel duplication across borders — only redundant scene
reprocessing near shared edges, which costs GEE compute, not correctness.

## Things that look like bugs but aren't

- **`.tif.empty` markers are expected output.** A tile GEE reports as having no
  source imagery gets a zero-byte `<name>.tif.empty` marker instead of a raster.
  Per-epoch completion is `tif + .empty`. **Do not delete them** — they are what
  makes a re-run skip these tiles instead of retrying forever.
- **375/525 and 372/525 are complete, not gaps.** Only 26.9% of the SEA bbox is
  land. Footprints touching no land (tested against `USDOS/LSIB_SIMPLE/2017`)
  were deliberately never requested, since a mode composite over open ocean
  returns nothing but costs full compute. **Audit against
  `missing_land_tiles.txt`** — the land-touching footprints that were exported —
  not against 525.
- **Raising `MOLCAP_MAX_WORKERS` past ~10 may do nothing.** Concurrency is
  capped per GCP project (~2–3 concurrent exports), so extra workers only deepen
  the PENDING queue. Splitting across projects is what actually adds throughput.
- **If a stray `downloader.py` appears** pointing at this CSV without you having
  started it, it is an orphan from the old `watchdog.sh` (since deleted). Kill
  its parent shell too, not just the Python process.

## Legend

`DW_legend.csv` — 9 classes (water, trees, grass, flooded vegetation, crops,
shrub & scrub, built, bare, snow & ice).
