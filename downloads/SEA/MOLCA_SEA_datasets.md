# MOLCA – Southeast Asia: Input Dataset Tables

## Table 1. Candidate HR LC datasets for MOLCA-SEA

| Name of LC map | Producer | Resolution | Year | Spatial coverage | Type | Status / Note |
|---|---|---|---|---|---|---|
| GFC | JRC | 10 m | 2020 | Global | Binary (forest) | Confirmed |
| GLC_FCS30/D | CAS AIR | 30 m | 1985–2022 (annual from 2000) | Global | Multi-class | Confirmed |
| GWL_FCS30/D | CAS AIR | 30 m | 2000–2022 (annual) | Global | Binary (wetland) | Confirmed |
| Dynamic World | WRI / Google | 10 m | from 27/06/2015 | Global | Multi-class | Confirmed |
| LULC Annual v2 | Impact Observatory / Microsoft / Esri | 10 m | 2017–2024 (annual) | Global | Multi-class | Confirmed |
| WorldCover | ESA | 10 m | 2020, 2021 | Global | Multi-class | Confirmed |
| GHS-BUILT-S R2023A | JRC | 10 m | 2018 | Global | Binary (built-up) | Confirmed |
| GL30 | NGCC | 30 m | 2000, 2010, 2020, 2025 | Global | Multi-class | Confirmed |
| FROM-GLC30 | Tsinghua University | 30 m | 2010, 2015, 2017 | Global | Multi-class | Confirmed |
| GUF | DLR | 12 m | 2011 | Global | Binary (built-up) | Confirmed |
| GHS BU S1 | JRC | 20 m | 2016 | Global | Binary (built-up) | Confirmed |
| GHS BU LDS | JRC | 38 m | 1990, 2000, 2014 | Global | Binary (built-up) | Confirmed |
| GSW Yearly History | JRC | 30 m | 1984–2021 (annual) | Global | Binary (water) | Confirmed |
| FNF | JAXA-EORC | 25 m | 2007–2010, 2015–2024 (annual) | Global | Binary (forest) | Confirmed |
| Tree canopy cover | Hansen/UMD/Google/USGS/NASA | 30 m | 2000 | Global | Binary (forest) | Confirmed |
| WSF | DLR | 10 m | 2015, 2019 | Global | Binary (built-up) | Confirmed |
| FROM-GLC10 | Tsinghua University | 10 m | 2017 | Global | Multi-class | Extra (not in Table 11) — keep |
| LCM-10 | Copernicus LMS (EEA/JRC) | 10 m | 2020 released (beta); 2021–2026 planned | Global | Multi-class | New — 2020 only for now; 11 FAO-LCCS classes; OA pending (beta) |
| WorldCereal | ESA WorldCereal Consortium | 10 m | 2021 | Global | Binary (temporary crops) | New — 2021 mapped to the 2019 epoch, nearest available |
| GLAD | UMD / GLAD + WRI | 30 m | 2015–2024 (annual) | Global | Binary (cropland) | New — Annual Cropland product; **not** GLAD GLCLUC |
| HRLULC | JAXA EORC | 10 m | 2023 (v25.09) | Regional — Southeast Asia | Multi-class (15) | New — regional product, purpose-built for SEA |

**Legend:** Confirmed = in CCI Phase-2 Table 11 global set and used by Bao (Philippines). Extra = kept, outside Table 11. New = candidate added during SEA exploration.

**Scope note (2026-08-19):** four datasets explored earlier were **dropped from
scope** and their downloaded data deleted — **Global Mangrove Watch** (5 epochs,
~684 MB), **NESEA-Rice10** (2.0 GB), **JRC TMF** and **GLAD GLCLUC** (never
downloaded). They are absent from Table 2 by intent, so their empty epochs are
not a coverage gap and should not be re-downloaded. Note that the `GLAD` row
above is the **Annual Cropland** product, a different dataset from the dropped
GLAD GLCLUC.

---

## Table 2. Temporal availability of existing HR LCs for Southeast Asia

√ = a map/dataset is available for that year. Products with a base year of 2020 are placed in the 2019 column following the closest-year convention.

| Map name | 1990 | 1995 | 2000 | 2005 | 2010 | 2015 | 2019 | 2024 |
|---|---|---|---|---|---|---|---|---|
| GFC | | | | | | | √ | |
| GLC_FCS30/D | √ | √ | √ | √ | √ | √ | √ | √ |
| GWL_FCS30/D | | | √ | √ | √ | √ | √ | √ |
| Dynamic World | | | | | | | √ | √ |
| LULC Annual v2 | | | | | | | √ | √ |
| WorldCover | | | | | | | √ | √ |
| GHS-BUILT-S R2023A | | | | | | | √ | |
| GL30 | | | √ | | √ | | √ | √ |
| FROM-GLC | | | | | √ | √ | √ | |
| GUF | | | | | √ | | | |
| GHS BU S1 | | | | | | | √ | |
| GHS BU LDS | √ | | √ | | | √ | | |
| GSW Yearly History | √ | √ | √ | √ | √ | √ | √ | √ |
| FNF | | | | √ | √ | √ | √ | |
| Tree canopy cover | | | √ | | | | | |
| WSF | | | | | | √ | √ | |
| LCM-10 | | | | | | | √ | |
| WorldCereal | | | | | | | √ | |
| GLAD | | | | | | √ | √ | √ |
| HRLULC | | | | | | | | √ |
| Total | 3 | 2 | 6 | 4 | 7 | 8 | 16 | 9 |

**Notes**

General, cross-cutting:
- Dynamic World is excluded from the 2015 epoch for SEA, to maintain consistency with the Amazon and Africa extensions: DW's late-June 2015 start date left insufficient observations for a reliable 2015 composite. It is retained for 2019 and 2024. (DW is excluded from all years only in Siberia, where the yearly composite is dominated by snow/ice.)
- FROM-GLC10, LCM-10, WorldCereal, GLAD (Annual Cropland) and HRLULC are additions beyond the CCI Phase-2 Table 11 set.
- The `FROM-GLC` row covers the whole family: FROM-GLC30 2010 → 2010, FROM-GLC30 2015 → 2015, FROM-GLC10 2017 → 2019. The 2019 √ on this row and the FROM-GLC10 entry in Table 1 are the same folder, `2019/FROM_GLC10_2017`.

---

## Table 3. Download status (as of 2026-08-19)

Table 2 above records **availability** — whether a map exists for an epoch. This table records **what is on disk**. The two differ, and the difference is the remaining work.

Data lives in `downloads/Southeast_Asia/<epoch>/<DATASET>_<source_year>/`: the parent folder is the project epoch, the folder name keeps the product's own year (e.g. `2019/WorldCover_2020` = the 2020 map filling the 2019 epoch). Per-folder expected counts are in `downloads/SEA/DOWNLOAD_MANIFEST.tsv`; helper files (link CSVs, legends, scripts) stay in `downloads/SEA/<Dataset>/` and never in the data tree. **How** to download each one is in that folder's own `README.md`.

**On disk: 54 dataset-epoch folders, 5,779 tifs, 146 GB.** Every manifest row was rebuilt from an actual file count on 2026-08-19, so the manifest and the tree agree by construction.

**Audited against Table 2 on 2026-08-19, both directions:** all **55** √ claims were checked for a matching non-empty folder, and every folder in the tree was checked for a matching √. Result: **54 of 55 satisfied, 0 orphan folders**, with GUF 2010 the sole gap. Two inconsistencies were found and fixed by that audit — the GHS BU S1 √ was still sitting under 2015 despite the 2026-08-02 correction moving it to 2019 (column totals were stale as a result: 2015 9→8, 2019 15→16), and an out-of-scope `2024/FNF4_2020` folder was on disk with no √ backing it.

**Leftover source archives deleted, 2026-08-19 — the tree dropped from 476 GB to 143 GB.** It held 336 GB of `.zip`/`.tar.gz`/`.zip.part` files that had already been extracted into the tifs beside them. GLC_FCS30D accounted for ~335 GB of it: each of its zips carries **all 8 epochs plus latitudes outside the AOI** (~7.6 GB uncompressed per band), and the same 6 zips were downloaded into **every** epoch folder — so one band's archive sat on disk 8 times while each copy yielded only one epoch's rasters. Every manifest row re-validated after deletion; no raster was touched. (The tree is now 147 GB after the FNF and WSF 2015 downloads that followed.)

**Outstanding work — Table 2 claims availability, disk does not have it:**

| Dataset | Epochs owed | Sourcing state |
|---|---|---|
| GUF | 2010 | **blocked, not scriptable** — email-only release from DLR; request prepared in `GUF/GUF_SEA_request.md`, needs a person to send it |

**GUF 2010 is now the only outstanding item in the whole collection.** Every other Table 2 epoch has data on disk.

**Cleanup, 2026-08-19.** Four out-of-scope datasets were removed from the tree along with their data: **Global Mangrove Watch** (5 epoch folders, ~684 MB), **NESEA-Rice10** (2.0 GB), and **JRC TMF** / **GLAD GLCLUC** (never downloaded). A duplicate **Tree canopy cover** folder was also deleted — `2019/Hansen_TreeCanopyCover_2000` held 24 tifs, a strict subset of the canonical `2000/TreeCanopyCover_2000` (30 tifs); Table 2 places this product in the **2000** epoch. Per-dataset download instructions moved from a single `DATASET_DOWNLOAD_INSTRUCTIONS.md` into one `README.md` per dataset folder, indexed by `downloads/SEA/README.md`.

**Correction made 2026-08-02:** Table 2 previously marked **GHS BU S1 under 2015**, but the product is a 2016 map and was downloaded into the **2019** epoch (`2019/GHS_BU_S1_2016`, per its own links CSV). The √ has been moved 2015→2019. Nothing on disk moved — only the table was wrong.

---

## Table 4. Map generation runs

| Run | Epoch | Resolution | Extent | Output |
|---|---|---|---|---|
| MOLCA historical HRLC30 | 2019 | 30 m | full SEA AOI (91.5–141.5 E, −11.5–29.5 N) | `$WORK/xtan0001/ESA_CCI_HRLC_Phase2/Historic_products_processing/MOLCA/Southeast_Asia_2019_UTM` |
| MOLCA historical HRLC30 | 2010 | 30 m | same | `.../MOLCA/Southeast_Asia_2010_UTM` |
| MOLCA historical HRLC30 | 2000 | 30 m | same | `.../MOLCA/Southeast_Asia_2000_UTM` |
| MOLCA historical HRLC30 | 2015 | 30 m | same | `.../MOLCA/Southeast_Asia_2015_UTM` |
| MOLCA historical HRLC30 | 2024 | 30 m | same | `.../MOLCA/Southeast_Asia_2024_UTM` |
| **MOLCA static HRLC10** | **2019** | **10 m** | **Philippines only** (114.278–126.605 E, 4.587–21.122 N) | `.../Static_products_processing/MOLCA/Philippines_2019_UTM` |
| **MOLCOPA historical** | **2019** | **30 m** | full SEA AOI | `.../Historic_products_processing/MOLCOPA/Southeast_Asia_2019_UTM` |
| **MOLCOPA historical** | **2010** | **30 m** | full SEA AOI | `.../Historic_products_processing/MOLCOPA/Southeast_Asia_2010_UTM` |
| **MOLCOPA historical** | **2024** | **30 m** | full SEA AOI | `.../Historic_products_processing/MOLCOPA/Southeast_Asia_2024_UTM` |

**All nine products complete as of 2026-08-23 — 54,944 rasters, every one verified readable (0 corrupt).**

| Product | Rasters | Size |
|---|---|---|
| MOLCA 2000 / 2010 / 2015 / 2019 / 2024 | 1,426 / 1,424 / 1,430 / 1,434 / 1,438 | 0.9–1.3 GB each |
| MOLCOPA 2010 / 2019 / 2024 | 15,873 / 15,895 / 15,873 | 13–23 GB each |
| MOLCA static, Philippines 2019 (10 m) | 151 | 373 MB |

MOLCOPA 2010 and 2024 each finish at 1,443 of 1,445 tiles: `53RLH` and `53RNH` carry only binary masks and no multi-class input, so there is nothing to compute. They are listed in each run's `no_agreement_tid_list.txt`, and MOLCA records the same two the same way. MOLCOPA 2019 is the exception at a full 1,445, because that epoch's seven multi-class products reach those eastern tiles.
| **MOLCOPA historical** | **2019** | **30 m** | full SEA AOI | `.../Historic_products_processing/MOLCOPA/Southeast_Asia_2019_UTM` |

**All five runnable epochs completed 2026-08-20, every output raster verified readable (0 corrupt across 7,152 tiles).**

| Epoch | Job | Runtime | Tiles | No-agreement | Multi-class inputs | No-data share |
|---|---|---|---|---|---|---|
| 2000 | 53212864 | 1 h 23 | 1,426 | 19 | 2 | 73.4% |
| 2010 | 53194584 | 1 h 02 | 1,424 | 21 | 3 (one at 67.5% cover) | 57.7% |
| 2015 | 53212862 | 0 h 50 | 1,430 | 15 | 2 | 29.0% |
| 2019 | 53031733 | 6 h 24 | 1,434 | 11 | 6 | 31.7% |
| 2024 | 53212863 | 2 h 49 | 1,438 | 7 | 6 | 26.5% |

In every epoch the tiles with no output are accounted for in `no_agreement_tid_list.txt` — none are failures. The pattern is consistent: **more multi-class maps, and better coverage from them, means fewer unresolved tiles.** 2024 has six and loses only 7. The no-data share tracks the same thing: 2000 and 2015 both have two multi-class maps, yet 2000 sits at 73.4% against 2015's 29.0% — GL30 2000 and GLC_FCS30D 2000 agree far less often than the 2015 pair. 2010 has three maps but one (FROM_GLC_2010) reaches only 67.5% of the AOI, leaving 455 tiles effectively on two and pushing it to 57.7%.

**Read the no-data share as a confidence measure, not a land-cover result.** It says how much of the AOI two independent products could be made to agree on, so it rises steeply as you go back in time and inputs thin out. The class proportions themselves stay comparable where they resolve: Forest is 24.5% in 2000 and 24.3% in 2024.

**2010 completed 2026-08-20 — SLURM job 53194584, 1 h 02 min, exit 0. 1,424 of 1,445 tiles, all verified readable (0 corrupt), 968 MB across 14 UTM zones.** The 21 tiles with no output are all in `no_agreement_tid_list.txt`, and their multi-class counts confirm the coverage analysis above exactly: **13 had only one multi-class map**, 6 had two, 2 had none.

Class distribution (60-tile sample): no-agreement 57.7%, Water 19.5%, Forest 18.0%, Cropland 3.4%, Grassland 0.7%, Built-up 0.26%.

**2010 shows far more no-agreement than 2019 (57.7% vs 31.7%), and that is the data, not the pipeline.** `FROM_GLC_2010` reaches only 67.5% of tiles, so 455 tiles fall back to two multi-class maps and agreement is correspondingly harder. On identical tiles the contrast is stark — `46NEN` is 93.5% no-data in 2010 against 2.6% in 2019 — and those are precisely the tiles FROM_GLC misses.

**Regenerating 2010 once GUF arrives:** drop the rasters into `2010/GUF_2010/`, move or delete `Southeast_Asia_2010_UTM`, and resubmit `molca_southeast_asia_2010_utm.slurm`. GUF is a binary built-up mask, so expect it to refine Built-up (0.26% today) **without changing the no-agreement share** — binary layers never contribute to the ≥2 multi-class quorum.

### Philippines static HRLC10, 2019

**Completed 2026-08-21 — SLURM job 53353811, 2 h 11 min, exit 0. 151 of 151 tiles, all verified readable (0 corrupt), 373 MB.** Each output is `MOLCA_<TID>_F.tif` at **10 m**, 10980×10980, in its own UTM zone (50–52), nodata 255.

**Every tile produced output — there is no `no_agreement_tid_list.txt`.** That is unique among the runs so far: the historical epochs each lost 7–21 tiles. Two reasons. The 2019 epoch carries six multi-class maps, the richest of any epoch; and the Philippines sits in the well-covered core of the SEA AOI rather than the thin eastern edge (past ~141.5 E) where those losses were concentrated.

The AOI is the **bounding box** of `PH_Adm0_Country.shp`, not its coastline — 114.27789–126.60497 E, 4.58729–21.12189 N, taken from a 3,640-polygon file in EPSG:32651. The S2 grid over that box is 373 tiles across zones 50–52, reduced to **151** by reusing the SEA land mask, which had already classified the same MGRS tiles by pixel inspection. Note the tile grid necessarily overhangs the bbox (113.39–127.29 E) because S2 tiles are 110 km squares that must fully cover the AOI; clipping them to the box would leave coastal gaps.

**Sizing, and a wrong turn worth recording.** A first single-tile test on a **login node** had `r.cross` SIGKILLed (-9, OOM) after 36 minutes, which suggested crossing 16 layers at 10 m was infeasible without trimming inputs. That was wrong. Repeated on a compute node the same tile completed in 50 min with a **peak RSS of 1.26 GB** — the failure was contention on a shared login node, not the algorithm. The full run at 24 workers peaked around 8.8 GB of the 211 GB available. **An OOM on a login node says nothing about a compute node.**

**Cross-validated against the 30 m historical map.** Over 40 tiles present in both products, every class agrees to within **0.02 percentage points**: Water 68.78/68.78, Forest 13.59/13.57, Cropland 1.01/1.01, Built-up 0.05/0.05, no-data 16.56/16.58. Two resolutions, two grids, two output trees, two config paths — the same answer. That is evidence the static configuration is correct, not merely that it runs.

Note the class shares differ from the SEA-wide 2019 figures (Water 68.8% here against 45.6%) purely because this is a different area: the Philippine tiles are far more maritime than the SEA average.

Two CINECA specifics that cost submissions here: memory is allocated **per CPU** (`DefMemPerCPU=4400M`), so a large `--mem` request is rejected outright unless the CPU count matches it — 48 CPUs is the cap and yields 211 GB. And a 10 m tile is 10980² = 121 Mpx, **9× the 13.4 Mpx of a 30 m tile**, so per-tile cost is roughly an order of magnitude above the historical runs.

### MOLCOPA, SEA 2019

**Completed 2026-08-22 — SLURM job 53582543, 7 h 35 min, exit 0. All 1,445 tiles, 15,895 rasters, 23 GB.** Every one of the 11 output types is present for every tile (1,445 each), and there is no `no_agreement_tid_list.txt` — nothing was lost.

MOLCOPA is the same pipeline as MOLCA over the same land-masked grid and the same 16 datasets; it differs in emitting **one raster per agreement threshold** rather than a single map: 9 thresholds plus `mcm_count` and the base map. Thresholds behave monotonically across the region (30-tile sample), which is the check that they are not silently duplicating each other:

| Threshold | Classified |
|---|---|
| Majority_3_0 | 87.1% |
| Majority_3_05 | 79.1% |
| Majority_3_067 / MixOAMajor / N-1 | 74.8 / 74.8 / 74.3% |
| Majority_3_08 | 72.0% |
| Majority_3_09 / N | 64.2% |

**Run at 24 workers, not 48 — this matters and cost two failed runs to learn.** At 48 the job died twice with `BrokenProcessPool`, both times after ~801 tiles and both times on tile `50MKE`, preceded by workers logging `Incomplete GRASS session: Variable 'LOCATION_NAME' not set`. It is neither a bad tile nor memory: `50MKE` completes on its own in 10 minutes on a compute node, and peak RSS across the whole job was 25 GB of the 211 GB allocated (~0.5 GB per worker). MOLCA tolerates 48 workers, but MOLCOPA evaluates 9 thresholds per tile and so holds each temporary GRASS session open far longer; 48 concurrent sessions collide. Halving to 24 fixed it outright — zero `BrokenProcessPool`, zero session errors, and the run passed straight through `50MKE`.

Two dead ends recorded so they are not retried: the ~97 orphaned `*_Tile_*` locations in the GRASS database (22 GB) are debris from the abrupt exits rather than the cause — clearing them did not prevent the next failure. And a single-tile test of `50MKE` on a **login node** appears to fail, but only because of the 600 s CPU `ulimit` there; single-tile tests must be submitted to a compute node.

### MOLCOPA, SEA 2019

**Completed 2026-08-22 — SLURM job 53582543, 7 h 35 min, exit 0. All 1,445 tiles, 15,895 rasters (11 per tile), 23 GB, every one verified readable (0 corrupt).** No `no_agreement_tid_list.txt` was written: unlike the MOLCA epochs, which each lost 7–21 tiles, every tile here produced output.

MOLCOPA is the same pipeline as MOLCA — same driver, matcher, inputs and land-masked grid — but emits **one raster per agreement threshold** instead of a single map: 9 thresholds plus `mcm_count` and the base map. Naming follows the reference, `MOLCOPA_<TID>_label_<threshold>.tif`, and the suffix set is identical to `Africa_2024_UTM`.

The thresholds separate cleanly rather than duplicating each other. Over a 40-tile sample:

| Threshold | No-data | Classified |
|---|---|---|
| Majority_3_0 | 12.7% | 87.3% |
| Majority_3_05 | 20.3% | 79.7% |
| Majority_3_067 / MixOAMajor_3_067 | 24.1% | 75.9% |
| N-1 | 24.6% | 75.4% |
| Majority_3_08 | 26.6% | 73.4% |
| Majority_3_09 / N | 34.1% | 65.9% |

Coverage falls monotonically as the agreement requirement tightens, which is the intended behaviour: `Majority_3_0` accepts any plurality, `N` demands unanimity among the multi-class maps. `Majority_3_067` and `MixOAMajor_3_067` agreeing exactly is expected — they share M and T and differ only in tie-breaking, which rarely bites at this threshold.

**MOLCOPA crashes on a tile with zero multi-class maps; MOLCA skips it.** The SEA 2010 run reached 1,443 of 1,445 tiles then died with `IndexError: list index out of range` on `53RLH` and `53RNH` — two far-eastern tiles carrying only 2 binary datasets and no multi-class input at all. MOLCA records exactly those two in its own `no_agreement_tid_list.txt` and continues; MOLCOPA raises instead, and one raised future takes down the pool and the whole job. Because the epochs are chained `afterok`, that also cancelled the queued 2024 run — two unusable tiles cost the next epoch as well.

**Fixed in `molcx/molcopa.py` (commit `3d409b4`)** — a guard before the array allocation now returns cleanly when a tile has no multi-class input, mirroring MOLCA's `len(dss) < 2` check, so the tile is recorded as no-agreement instead of raising. Verified on both offending tiles: guard fires, job exits 0.

It cost two full runs before being fixed: 2010 died at 1,443/1,445 after 4h25m and 2024 at 1,443/1,445 after 7h17m, both on `53RLH` and `53RNH`. **Both epochs are complete at 1,443 tiles**; those two are genuinely unprocessable and are listed in each run's `no_agreement_tid_list.txt`. There is no need to re-run either epoch — the fix matters for future epochs and regions with similarly thin coverage.

**Run MOLCOPA at `num_workers: 24`, not 48.** Two attempts at 48 died with `BrokenProcessPool`, both at the same tile (50MKE) after 801 tiles, preceded by `Incomplete GRASS session: Variable 'LOCATION_NAME' not set`. It is session contention, not memory (peak 25 GB of 211, ~0.5 GB/worker) and not a bad tile — 50MKE completes alone on a compute node in 10 minutes. MOLCA tolerates 48 because it makes one pass per tile; MOLCOPA holds each per-tile GRASS session open across 9 threshold passes, so twice the concurrency collides. At 24 the run completed in one go.

Two dead ends recorded so they are not retried: the ~97 orphaned `*_Tile_*` GRASS locations (22 GB) left by the aborted runs are debris, not the cause — clearing them changed nothing. And a single-tile test on a **login node** fails spuriously because of the 600 s CPU `ulimit` there; single-tile tests must be submitted to a compute node.

### Which epochs can produce a map at all

MOLCA keeps a pixel only where **at least two multi-class maps agree** (`molcx/molca.py`: `if N < 2: continue`). Binary masks — GSW, FNF, WSF, GHS_BU_LDS, GWL_FCS30D, GLAD, WorldCereal — refine a class that multi-class maps already agreed on, but they never form the quorum. Counting only multi-class products per epoch:

| Epoch | Multi-class products | Binary | Runnable |
|---|---|---|---|
| 1990 | GLC_FCS30D | 2 | **no — empty output** |
| 1995 | GLC_FCS30D | 1 | **no — empty output** |
| 2000 | GL30, GLC_FCS30D | 4 | yes, thin |
| 2005 | GLC_FCS30D | 3 | **no — empty output** |
| 2010 | FROM_GLC, GL30, GLC_FCS30D | 3 | yes — best historical |
| 2015 | FROM_GLC30, GLC_FCS30D | 6 | yes |
| 2019 | 6 multi-class (see above) | 10 | yes |
| 2024 | DynamicWorld, ESRI, GL30, GLC_FCS30D, JAXA_HRLULC_SEA, WorldCover | 3 | yes — richest |

**1990, 1995 and 2005 are excluded from the submit chain.** Each carries exactly one multi-class product, so the quorum fails on every pixel and the job would run for hours writing nothing. They become viable only if another multi-class product is sourced for those years. Verified by running the pipeline's own `divide_dss_multi_binary` over the 1990 dataset list.

**GUF does not gate any epoch.** It is a binary built-up mask, so it refines Built-up without affecting the quorum — 2010 can be produced now and regenerated cleanly once GUF arrives.

**Coverage within an epoch matters as much as the dataset count.** In 2010, `FROM_GLC_2010` reaches only **975 of 1445 tiles (67.5%)** — its granules are large and do not blanket the AOI. This is a source characteristic, not a download gap (211/211 files present, matching the manifest). The consequence is visible in the output: tiles with all three multi-class maps resolve well, while tiles falling back to two show far more no-agreement. Same tile, 2010 vs 2019: `46NEN` 93.5% vs 2.6%, `46PDA` 99.6% vs 6.3%. Per-tile multi-class counts for 2010 are 3 maps on 975 tiles, 2 maps on 455, and **1 map on 13 tiles — those 13 will produce no output.**

---

**Completed 2026-08-20 — SLURM job 53031733, 6 h 24 min on one 48-core `dcgp_usr_prod` node, exit 0.**
**1,434 of 1,445 land tiles produced, all 1,434 verified readable (0 corrupt), 1.2 GB of GeoTIFFs plus 12 GB of per-tile stats.** Each output is `MOLCA_<TID>_F.tif`, 30 m, in its own UTM zone (14 zones spanned), nodata 255.

The **11 tiles with no output are recorded in `no_agreement_tid_list.txt`, not failures**: `53RLH 53RNH 53RQH 54QWM 54RUN 54RVN 54RVP 54RWM 54RWN 54RWP 54RWQ`. They sit on the far-eastern edge past ~141.5 E where only 4–8 of the 16 datasets reach, so no pixel achieved the ≥2 multi-class agreement quorum. The job log carries **0 tracebacks**, and only 33 import fallbacks across 1,445 tiles (2.3%) after the WorldCereal re-tiling.

Aggregate class distribution over a 60-tile sample: Water 45.6%, no-agreement 31.7%, Forest 19.7%, Cropland 2.9%, Built-up 0.11%, Grassland 0.05%, Bareland 0.02%, remainder <0.01%. The high water share is expected for an archipelagic AOI — the land mask removes ocean-*only* tiles, but coastal tiles retain their sea pixels.

**16 datasets contribute to the 2019 map**, i.e. every folder in `2019/`. GUF is absent (see Table 3) and this is harmless: `binary_ds` in the config is a *type hint* matched against the datasets actually found on disk, not a required-input list, so naming GUF there with no GUF folder is a no-op. Built-up for 2019 is carried by WSF, GHS BU S1 and GHS-BUILT-S R2023A.

**The AOI is defined solely by the Sentinel-2 tile grid** given as `matcher.s2_grid_path` — the pipeline has no bounding-box config key. No SEA grid existed and no global S2 grid was on disk to clip, so `tools/gen_s2_grid_from_bbox.py` generates one from MGRS: **3,254 tiles across UTM zones 46–54**, at `$WORK/xtan0001/ESA_CCI_HRLC_Phase2/CCI_regions/Sentinel-2_UTM_Tiling_Grid_Southeast_Asia_Historical_within.gpkg`. Its geometry was validated against the shipped ESA grids at **IoU ≈ 0.999** in both hemispheres. Note the grid does **not** self-prune to land: several inputs (GSW, GLC_FCS30D) are continent-spanning rasters whose *footprints* cover open ocean even where pixels are nodata, so all 3,254 tiles match ≥2 datasets and are real work.

**Three reclassification rules were added for this run** (`molcx/harmonized_rec_rules/`), all verified against actual pixel values rather than documentation:

| Rule | Why | Legend |
|---|---|---|
| `FROM_GLC10.txt` | The folder is `FROM_GLC10_2017`, which resolves to `FROM_GLC10` — but the repo shipped `FROM_GLC_2017.txt`. Pure **naming mismatch**: sampled values `{10,20,30,40,50,60,80,90}` are fully covered by the existing rule, so it is a copy. Copied rather than renaming the 7.1 GB data folder. | as FROM_GLC |
| `GLAD_Annual_Cropland.txt` | New | `100 = 8 Cropland`, `0 = -8 Non_Cropland` |
| `WorldCereal_temporarycrops.txt` | New | `100 = 8 Cropland`, `0 = -8 Non_Cropland`; **255 nodata masked** by its own preprocessing recipe |

Both cropland layers are added to `base.binary_ds` so they are typed as binary and do not count toward the ≥2 multi-class agreement quorum.

**`Copernicus_LCFM_LCM-10.txt` is deliberately left as the expert authored it.** Its classes 10 (Tree cover), 60 (Mangroves) and 80 (Bare/sparse) are **intentionally unmapped** and therefore drop to NULL, even though class 10 is the single largest land category in the product (**37.9%** of sampled pixels) and WorldCover's equivalent class 10 *is* mapped to Forest. The reason is semantic: LCM-10's definitions for these classes differ from the corresponding classes in the other products, so mixing them would not be a like-for-like agreement. **Consequence to keep in mind when reading the 2019 map: LCM-10 contributes no Forest, Wetland-from-mangrove or Bareland evidence** — its forest pixels are absent from the agreement count, not counted as disagreement. Do not "fix" this rule.

**2019 is generated with the *historical* 30 m template, not the static one.** `tools/gen_files_for_cineca.py` picks its template by `year not in ["2019"]` rather than by `--molca_type`, so generating a historical config for 2019 with that tool silently emits the **static 10 m** template. The SEA config is hand-written to avoid this.

**Single-tile validation, 2026-08-19 — tile 51PTS (coastal Luzon) passed.** Output `MOLCA_51PTS_F.tif` is EPSG:32651, 30 m, 3660×3660, uint8, nodata 255, with only valid MOLCA legend codes: Water 25.7%, Forest 16.9%, Cropland 8.7%, Built-up 3.6%, Grassland <0.1%, no-agreement 45.2% (high but plausible for a coastal tile). **All 16 datasets contributed**, including the three whose rules were added for this run. Config and SLURM for the test are the `*_TEST` variants in `usecases/molca_config/Southeast_Asia/cineca/`, writing to a separate `Southeast_Asia_2019_UTM_TEST` directory.

**Pipeline gotcha found by that test — `handle_number_of_tiles` as a list does not restrict scheduling.** `generator.py::_parallel_tiles_utm` only honours the `int` form before submitting work (line ~749); a **list** is filtered inside the worker (`_process_tile_utm`, line ~590), so every other tile is still spawned as a process, returns `ok=False`, and is appended to **both** `existing_tid_list.txt` and `no_agreement_tid_list.txt`. After the one-tile test both files held 4,692 entries. Consequences: a list-restricted run is not actually cheap, and because `ok=False` is indistinguishable from genuine no-agreement, **those two files must never be carried into a production output dir** — with `skip_existing: true` a resumed run would skip tiles that were never produced. The `*_TEST` config writes to its own directory for exactly this reason.

**Data-integrity finding, 2024 epoch — `JAXA_HRLULC_SEA_2023` was substantially corrupt: 284 of 619 tiles (46%)** failed to read with `TIFFReadEncodedStrip() failed`. **The files were the right size on disk and opened cleanly under `rasterio.open()`** — only an actual strip read exposed the truncation, which is why a header check or a size check against the manifest would have passed. Re-downloaded 2026-08-19 (see the HRLULC README). Its legend does match the published table (values 1–15), so `JAXA_HRLULC_SEA.txt` was written from it — noting Shrubland, Lichens_and_Mosses and Permanent_ice_and_snow have no JAXA equivalent, and that the rule must carry the `_SEA` suffix to match the folder's stripped name.

**Validate by reading pixels, not by counting files.** Both integrity failures seen in this collection (truncated downloads, LCM-10 `aws-chunked` framing) produce files that pass a size/count audit. `downloads/SEA/HRLULC/validate_tiles.py` does a real strip read and can be pointed at any tile directory.

### Collection-wide integrity audit, 2026-08-19

Every raster in the tree was opened and a window of band 1 actually decoded. **The truncation was not confined to HRLULC** — it hit the largest files in five datasets, whose transfers ran longest:

| Dataset | Epoch | Corrupt | Resolution |
|---|---|---|---|
| JAXA HRLULC | 2024 | 284 / 619 | re-downloaded, **619/619 clean** |
| GFC | 2019 | 15 / 28 | re-fetched, **28/28 clean** |
| GHS_BU_R2023A | 2019 | 11 / 35 | re-fetched, **all clean** |
| GLAD Annual Cropland | 2019 | 1 / 24 | re-fetched, **clean** |
| GHS_BU_LDS | 1990/2000/2015 | 1 / 1 each | re-fetched, **p1 + p2 both installed** |

**Root cause: a bug in the downloader, not the sources.** The version that fetched this collection wrote the response stream straight to the final filename with no `Content-Length` check, printed "Download complete" unconditionally, and then guarded re-runs with `if not os.path.exists(save_path)` — so a connection that dropped mid-stream left a partial raster under the real name that every later run skipped forever. The proof is in the sizes: every truncation is an exact multiple of the 8192-byte chunk (185073664 = 22592 × 8192, 184811520 = 22560 × 8192, 55836672 = 6816 × 8192). Files do not naturally end on chunk boundaries. Fixed in commit `9812547` — downloads now stage to `.part`, resume via `Range`, verify against `Content-Length`, and only then `os.replace()` into position.

**GHS_BU_LDS was also incomplete independently of the corruption.** Each source zip contains **two rasters, `_p1` and `_p2`**, but only `_p2` had ever been installed — and it was the truncated one. Both halves are now present for all three epochs. The old files also carried doubled names (`..._v1_0_GHS_BUILT_LDS1990_..._p2.tif`), a symptom of the same `URL_UNARCHIVE` path.

**Everything else verified clean**, including all 16 datasets of the 2019 epoch used for the first map: LCM-10 (176), DynamicWorld (375), ESRI (47), FNF4 (82), FROM_GLC10 (468), GHS_BU_S1 (387), GL30 (67), GLC_FCS30D (71), GSW (30), GWL_FCS30D (71), WorldCereal (16), WorldCover (176), WSF (325).

Two tooling notes for anyone repeating this audit: `gdalinfo -b` does **not** exist in the GDAL build here — using it makes every file appear corrupt, since the command exits non-zero printing usage. And a plain `src.read(1)` on `GLC_FCS30D` (23 bands, 18554²) will OOM the login node; read a bounded `Window` instead.

---


Per-dataset facts, in `downloads/SEA/` folder order. **How to download each one
is in that folder's own `README.md`** — this section is only what each dataset
*is*, and what would mislead someone reading the rasters.

- **Dynamic World** (WRI/Google, 10 m): fills 2019 and 2024; see the general note above for the 2015 exclusion. Not a fixed-tile product — the GEE collection has no native grid (unlike Sentinel-2's MGRS), so tile counts follow however the AOI is sliced, not a product boundary. Exported on a 2°×2° grid, land-filtered. **2019 → 375 tif + 33 `.empty`; 2024 → 372 tif + 32 `.empty`, 6.5 GB total.**
  - **Per-epoch totals of 408/525 and 404/525 are complete, not gaps.** Only 26.9% of the SEA bbox is land (spatial join against `USDOS/LSIB_SIMPLE/2017`); footprints touching no land were deliberately never requested, since a mode composite over open ocean returns nothing but costs full compute. Audit against **`missing_land_tiles.txt`**, not against 525.
  - **`.tif.empty` markers are expected output, not failures.** A tile GEE reports as having no source imagery gets a zero-byte marker instead of a raster — distinct from the skipped-ocean footprints, since an `.empty` tile *was* requested and GEE confirmed no imagery exists there. Per-epoch completion is `tif + .empty`. **Do not delete the markers**; they are what makes a re-run skip these tiles instead of retrying forever.
- **FNF** (JAXA-EORC, 25 m): **complete for all 4 in-scope epochs** — 2005→`FNF_2007` (94), 2010→`FNF_2010` (97), 2015→`FNF_2015` (87), 2019→`FNF4_2019` (82). Tiles are 5°×5°, named `{FNF|FNF4}_<map_year>_{N|S}<lat>E<lon>.tif`. **Per-epoch counts legitimately differ** — ocean-only tiles are skipped at export, so the land-tile count varies by year; 82 is not a truncated 97.
  - **2024 is out of scope and its data was deleted (2026-08-19).** Table 2 makes no FNF claim for 2024, but `export_fnf_gee.py`'s `EPOCHS` table still maps 2024→FNF4 2020, so an unwanted 81-tile `2024/FNF4_2020` folder had been exported and fetched; it was removed. **Running `submit` with no epoch argument will recreate it** — pass an explicit epoch instead. GEE's FNF4 stops at 2020, so a 2024 epoch could only ever hold a four-year-old map.
  - **Exports sat unfetched in Google Drive for months.** Until 2026-08-19 three epochs showed as empty on disk and 2024 held only 15 tiles, and this was recorded as "not downloaded, CSV needs tiling first" — **that was wrong**. The GEE exports had already succeeded via `export_fnf_gee.py`, which does its own 5° tiling; only the Drive→local fetch step had not been run. 359 tiles were waiting. **For any GEE-exported dataset, check Drive before concluding an epoch was never exported.**
  - The **collection ID changes between epochs**: `JAXA/ALOS/PALSAR/YEARLY/FNF` for 2007/2010/2015, `FNF4` for 2019/2020 — reflected in the folder names. The 2024 epoch uses **FNF4 2020**, not a 2024 map: GEE's FNF stops at 2017 and FNF4 at 2020, and JAXA pulled the direct downloads pending a 2026 re-release.
  - **Legend is 4-class** (`FNF_legend.csv`): 0 = no data/ocean, 1 = dense forest (>90% crown), 2 = non-dense forest (10–90%), 3 = non-forest, 4 = water. Confirmed against the rasters. A `FNF_legend_2class.csv` (1=forest, 2=non-forest, 3=water) also sat in the folder and did **not** match these files; it was **deleted 2026-08-19** to stop it being applied by mistake. Derive a 2-class map from the 4-class values (1+2 → forest) if one is needed.
  - `FNF_Southeast_Asia_download_links.csv` is **not** the download path — it holds 5 whole-bbox rows left over from a batch-downloader attempt, kept only for its epoch → source-year mapping.
- **FROM-GLC family** (Tsinghua/PCL): three vintages used side by side, each filling a different epoch rather than competing — FROM-GLC30 2010 (30 m, Landsat-5) → 2010, FROM-GLC30 2015 (30 m) → 2015, FROM-GLC10 2017 (10 m) → 2019. Resolution therefore differs by epoch by design, not as a downgrade anywhere. All three share the same legend (pixel values 10/20/30/40/50/60/80/90 match exactly across vintages), so they are treated as one product family.
  - A fourth product, **FROMGLC30_V002** (portal `id=66`), would cover 2000–2024 annually from one source but is **deliberately not used** — no published paper or documentation for it could be found, unlike every other vintage. Filling an epoch from unverifiable provenance trades a known gap for an unknown one. Revisit only if documentation surfaces.
  - **FROM-GLC10 2017**: 468/468 SEA-intersecting tiles, 7.1 GB, full coverage, no known gaps. Tiles `fromglc10v01_{lat}_{lon}.tif`, 2°×2°.
  - **FROM-GLC30 2015**: 27/36 grid cells, 1.4 GB. **9 of the 36 are genuinely absent from the source** (confirmed against the full file listing, not a failed export): `090E10S, 090E20S, 100E20S` (southern Indonesia/Java) and `130E10N, 130E20N, 130E30N, 140E10N, 140E20N, 140E30N` (Philippines area). Tiles `{lon:03d}E{lat:02d}{N|S}.tif`, 10°×10°.
  - **FROM-GLC30 2010**: 211/211 scenes, 12 GB, full coverage. Structurally different from the other two — a **Landsat-5 scene archive** (one `.tif.tar.gz` per WRS-2 path/row, UTM-projected per scene) rather than a lat/lon grid, so reprojecting and mosaicking to the common SEA grid is a separate downstream step, not done yet. **Portal naming gotcha:** the catalog title is **"Global Land Cover-Hierarchy"**, not a "2010"-labelled card. Citation: Yu, L., Wang, J., Li, X. et al. (2014), Science China Earth Sciences 57(10), 2317–2329, https://doi.org/10.1007/s11430-014-4919-z.
- **GFC** (JRC, 10 m): fills 2019 (source year 2020). 28/28 SEA tiles, 3.9 GB, complete.
- **GHS-BUILT-S R2023A / GHS BU S1 / GHS BU LDS** (JRC): three separate built-up products at different resolutions and years (10 m/2018, 20 m/2016, 38 m/1990–2014) — kept distinct because they are different product generations, not epochs of one product. All complete: R2023A 2018 → 35 tiles (3.4 GB, 2019 epoch); BU S1 2016 → 387 tiles (153 MB, **2019** epoch, not 2015); BU LDS → 1990, 2000, and 2014→2015.
  - **BU LDS ships a global mosaic split into two halves per epoch, `_p1` and `_p2`**, not a tile grid. `p1` covers lon −180…−5.6 (western hemisphere) and is irrelevant to SEA; `p2` covers the east and is the half this AOI needs. An earlier copy had only the truncated `p2` at 185 MB, so the folder looked plausible while holding half a corrupt file — see the integrity audit above.
  - **The delivered rasters are unusable for windowed reads as-is: 328–345 Gpx in EPSG:3857 with 4096×4096 blocks.** Left alone they made the 2015 run manage 56 tiles in 2 hours (against 2010's 1424 in one, 2010 having no BU LDS at all). Clipped to the SEA AOI with `tools/clip_rasters_to_aoi.sh` they become **18 Gpx, 256×256 blocks, ~40–53 MB**, and the same run reached 263 tiles in 13 minutes. The clipped copies are what now sits in the data tree; the originals are parked outside it at `_ghs_lds_orig_slow`.
  - Note this product is **EPSG:3857**, unlike almost everything else here — clipping tools that assume 4326 will compute an empty window against it.
- **GL30 / GlobeLand30** (NGCC, 30 m): **268/268 tiles (67 per epoch × 4), 3.2 GB, no gaps**, verified 2026-07-30. Epochs published by the portal are **2000, 2010, 2020, 2025** — not 2019. The tile grid is identical across all four epochs (the 2025 grid file is byte-identical to 2020's).
  - **Two nodata values, and `nodata` is unset in the GeoTIFF tags.** 255 is documented; **0 also appears and is not in the legend** (which runs 10–100). It is an artifact of the older epochs, decreasing over time: 2000 → all 67 tiles (~1.2% of pixels), 2010 → all 67, 2020 → 6 tiles (~0.5%), 2025 → none. **Preprocessing must mask both 0 and 255**, or 2000/2010 carry ~1% spurious "class 0" pixels into any change analysis.
  - **17 UTM zones** across the AOI (EPSG:32646–32654 north, 32747–32754 south) — each tile is in its own zone, so reprojection to a common grid is required before mosaicking, unlike the lat/lon-gridded products here.
  - **China-gated source.** The portal returns HTTP 418 to non-China IPs even with a valid cookie, so this epoch set was downloaded by a collaborator in China. Archives arrive as `.rar`, not zip.
- **GLAD** (UMD/GLAD + WRI, 30 m): the **Annual Cropland** product — *not* GLAD GLCLUC, which was dropped. 24 tiles per year × 2015/2019/2024 = 72, ~500 MB per year, complete. **Cropland is 100, not 1** (0 = non-cropland, 255 = nodata); published legend tables showing `1 = Cropland` describe the older global cropland product. **Tile naming is NW corner** — the opposite convention from WorldCover's SW corner, so tile lists are not interchangeable between them.
- **GLC_FCS30D** (CAS AIR, 30 m): source is Zenodo record 8239305, **6 ten-degree longitude bands (E90–E95 … E140–E145), each zip covering ALL 8 epochs** — not one archive per year. 71 tifs per epoch, 568 total. The largest dataset here at ~390 GB.
- **GSW Yearly History** (JRC): **only publishes tiles that actually contain water**, not a full global grid — so 30 tiles is the complete SEA count for every year, and the low number is not a truncated download. All 8 epochs complete, 30/30 each (240 tifs).
- **GUF** (DLR, 12 m, ref. year 2011): fills 2010. **Cannot be downloaded — there is no public endpoint.** DLR exposes GUF only as WMS *view* layers, which cannot return source rasters; release is by emailing a signed licence agreement and order form. This is why the GUF folder has no links CSV — a process gap, not an oversight.
  - **Write to `wsf@dlr.de`, not `guf@dlr.de`.** The GUF mailbox only returns an auto-reply announcing that GUF has been superseded by WSF. That reply also asks for the AOI as **upper-left and bottom-right corners** rather than a W/E/S/N list.
  - **WSF is not a substitute, despite DLR recommending it.** WSF covers 2015 and 2019 only; **GUF is the sole built-up product covering the 2010 epoch** — every other settlement layer misses it. If DLR declines, 2010 built-up should be recorded as a genuine coverage gap, not an outstanding download.
  - **Two resolutions, different licence tiers:** 0.4 arcsec (~12 m) is granted for **scientific** use, 2.8 arcsec (~84 m) for non-commercial. Table 1 specifies 12 m.
  - **NoData is 128** (255 = built-up, 0 = non-built-up) — preprocessing must mask 128 explicitly, or nodata survives as a mid-range value.
  - Precedent: Phase 1 (Amazon 2010) and Phase 2 were obtained this way by Politecnico di Milano. Those forms name a different licensee, so SEA needs its own.
- **GWL_FCS30D** (CAS AIR, 30 m): wetland-only binary companion to GLC_FCS30D, same source family and same 71-tile SEA grid. Covers 2000–2024, so **1990 and 1995 are correctly empty** — the product does not reach them.
- **HRLULC** (JAXA EORC, 10 m): regional product purpose-built for Southeast Asia, v25.09, map year 2023 → 2024 epoch. 619 tiles (1°×1°, 12000×12000 px), 3.8 GB, values 1–15. Delivered as one bundled ~5.2 GB zip behind Basic auth and a registration, not per-tile URLs.
- **LCM-10** (Copernicus LMS/LCFM, 10 m): only the **2020** layer is released (beta, validation ongoing), so it fills 2019 only; 2021–2026 are planned but unavailable, hence no 2024. 11 FAO-LCCS classes. 176 SEA tiles (3°×3° COGs), 6.4 GB.
  - **51 of the 176 objects are stored on Copernicus S3 with `aws-chunked` framing baked into the payload** — corrupt upstream, not in transit, so re-downloading does not help. They are ~85 bytes larger than the size S3 reports and will not open in GDAL. `repair_aws_chunked.py` strips the framing. **The batch downloader cannot detect this** — it reports success whenever bytes are written, so always validate CDSE-S3 output by opening the rasters.
- **LULC Annual v2** (Esri/Impact Observatory, 10 m): tiles are Sentinel-2 MGRS squares — 49 intersect the SEA bbox. **2019 is missing 2 tiles (47L, 54N)** — genuine 404s in the source archive, both present for 2024. 47/49 is the complete 2019 result, not a download error.
- **Tree canopy cover** (Hansen/UMD/Google/USGS/NASA, 30 m): fills the **2000** epoch. 10°×10° granules named by their **top-left** corner. **30/30 SEA tiles, 5.4 GB, complete.**
  - **It is a continuous 0–100 percentage raster, not a class map** — the only such dataset in this collection, despite Table 1's "Binary (forest)" type. Deriving forest/non-forest requires choosing a threshold downstream (30% is the common convention), and **that choice must be recorded**, since it silently determines the forest area. No nodata is set; 0 means genuinely 0% canopy, including over water.
  - **Ocean-only granules are published "for completeness"** and are recognisable by size (~12.7 MB vs. hundreds of MB). 8 of the 30 SEA tiles are that size — valid downloads, not failures.
  - **Version is irrelevant for this layer.** `treecover2000` is byte-identical across GFC v1.8, v1.11, v1.12 and v1.13 (same MD5). Only the loss/gain layers are recomputed per release.
  - Citation: Hansen, M. C. et al. (2013), Science 342, 850–853, https://doi.org/10.1126/science.1244693. Required credit line: "Hansen/UMD/Google/USGS/NASA".
- **WorldCereal** (ESA, 10 m): temporary-crops layer, map year 2021 → 2019 epoch (nearest available). Zenodo record 7875105 publishes **one global zip per product/season**, with no per-tile SEA subset — `fetch_sea_aez.py` range-fetches only the 16 SEA AEZs out of it, transferring 2.81 GB instead of 15.5 GB. **On disk: 16 AEZ tiles** (Table 3's audit counts it as satisfied).
  - **NoData is 255**, with 100 = temporary crops and 0 = none. The 255 must be masked explicitly or it survives as a value — the `WorldCereal_temporarycrops` preprocessing recipe added for the 2019 MOLCA run does this.
- **WorldCover** (ESA, 10 m): two epochs, 2020 → 2019 and 2021 → 2024. 176 tiles each, complete (5.7 GB / 5.5 GB). **Tile naming is SW corner** — the opposite of GLAD and Tree canopy cover.
- **WSF** (DLR, 10 m): **both epochs complete** — 2019 → 325/325 tiles (1.3 GB), 2015 → 325/325 tiles (1.9 GB), downloaded 2026-08-19 with zero failures. All 2015 rasters verified to open: 22488×22488, EPSG:4326, uint8, values {0,255}, 2.2 MB–38 MB per tile.
  - **The two years are different products, not two years of one URL pattern.** WSF2019 (`v1`) serves a **flat** directory of tifs; WSF2015 (`v2`) puts **each tile in its own subdirectory**, repeating the tile name as both folder and file (`.../WSF2015_v2_<lon>_<lat>/WSF2015_v2_<lon>_<lat>.tif`), alongside `_overview.png` / `_thumbnail.png` / `_stac.json` siblings. This is why the 2019 CSV could not simply be edited for 2015.
  - Both use the same **2° grid named by SW corner**, so the SEA tile list is identical: **325 tiles** out of 546 candidate footprints in the AOI box. The other 221 are ocean-only and are not published — a source characteristic, not a gap. No auth is needed; the directory index is an open Apache listing.
