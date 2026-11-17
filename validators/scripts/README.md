# Validators Scripts

This directory contains various executable scripts for validating, comparing, and benchmarking Land Use/Land Cover (LULC) maps. The workflow is organized into two main toolsets:
1. **Comparator (`comparator/`)**: Pixel-by-pixel comparisons against external LULC products (e.g., ESA CCI).
2. **Evaluation Aggregator (`evaluation_aggregator/`)**: Aggregation pipeline for point validation runs, temporal trend analysis, dynamic web dashboards, and automated data integrity testing.

---

## Table of Contents
- [Comparator Toolset (`comparator/`)](#location-comparator)
  - [Step 1: Benchmarking & Comparison](#step-1-benchmarking--comparison)
  - [Step 2: Results Aggregation](#step-2-results-aggregation)
  - [Step 3: Interactive Visualization](#step-3-interactive-visualization)
  - [Step 4: GIS Data Export](#step-4-gis-data-export)
- [Evaluation Aggregator Toolset (`evaluation_aggregator/`)](#location-evaluation_aggregator)
  - [Core Aggregation Pipeline](#core-aggregation-pipeline)
  - [Data Integrity Verification](#data-integrity-verification)

---

## Location: `comparator/`

All scripts described in this section are located in the `comparator/` subdirectory.

### Step 1: Benchmarking & Comparison

This step involves pixel-by-pixel comparison between different LULC products (e.g., MOLCA vs. ESA CCI) to generate raw metrics per tile.

#### Core Tool: `comparator.py`
The base engine for comparing two sets of rasters.
- Generates confusion matrices, IoU scores, and detailed classification reports for individual tiles.
- Supports legend reclassification via rule files.

#### 🌻 Batch Tool: `batch_compare_molca_ph2_esa_cci_benchmarking.py`
> `batch_compare_molca_ph1_esa_cci_benchmarking.py` benchmarks the phase 1 ESA CCI and only works on `Cycle1_processing`.
Compares the MOLCA products (`Historic_products_processing/MOLCA`, `Static_products_processing/MOLCA`) with ESA CCI HRLC ph2 (`products_ph2_cycle1_v1`) on the benchmark tiles, for every region and year (HRLC10 vs static MOLCA for 2019, HRLC30 vs historic MOLCA otherwise).
- **Output**: `<Region>_<Year>_UTM/Comparison/benchmark_tiles/compare_molca_esa_cci_ph2/`, next to the MOLCA products.
- **Tiles**: the benchmark tiles that have both a CCI HRLC tile folder and a MOLCA raster; missing ones are logged (e.g. Amazon 20NQJ / 22NEG / 23MLU have no CCI tile, 20KPF / 20KQF no MOLCA raster in 1990, 1995 and 2005).
- **Environment**: `IS_BENCHMARKING=true` switches the MOLCA source to `Cycle1_processing`; `MOLCA_COMPARE_WORKERS=4` runs 4 region / years in parallel (default 1). One tile takes about 20 s.
- **Log**: `comparator/logs/batch_compare_<timestamp>.log`.
- **Usage**:
  ```bash
  python3 comparator/batch_compare_molca_ph2_esa_cci_benchmarking.py [--skip-regions Amazon] [--skip-years 1990 1995]
  ```
- **Paths** (both batch compare scripts): `CCI_DATA_DIR` (CCI products and `reclassify_rules/`), `MOLCA_DATA_DIR`, `MOLCX_PROCESSING_ROOT` (folder holding `Historic_` / `Static_` / `Cycle1_processing`; default `$MOLCA_DATA_DIR/MOLCX_processing`; on CINECA there is no `MOLCX_processing` level) and `LEGEND_CSV` (default `$MOLCA_DATA_DIR/MOLCA_legend.csv`). Defaults: the CCI HRLC volume.
- **Resume after a timeout or `scancel`** (both scripts, via `comparator.py`): every tile starts by deleting its old outputs and ends by writing an empty `<TID>.done` next to them, so a tile cut half-way has no marker. On the next run the tiles with a marker are skipped and the others are redone from scratch; `--overwrite` recomputes every tile. Results written before this mechanism have no marker and are recomputed once.
- **Ignored vs failed tiles**: `ignored_tids.txt` lists the tiles not compared because an input is missing or ambiguous (with the reason, e.g. `no CCI raster`); `failed_tids.txt` lists the tiles that had both inputs but raised an error (with the error; traceback in the log). A failed tile no longer stops the other tiles; `comparator.py` exits with code 1 only when a tile failed. Both files describe the last run and are logged by the batch scripts as `N tiles ignored (missing inputs)` / `M tiles failed (errors)`. `comparator.py --skip_done` gives the same resume behaviour when it is run directly.
- **Tiles in parallel** (both scripts, via `comparator.py --tile_workers N`, default `$COMPARATOR_TILE_WORKERS` or 1): N tiles of one region / year are compared at the same time, each in a fresh process (`spawn`), with the same outputs as one by one. A process that dies (e.g. `exit code -9`, killed when out of memory) makes only its own tile failed (`worker process died` in `failed_tids.txt`, no marker, redone on the next run). Printed lines start with `[TID]`. The total number of processes is `MOLCA_COMPARE_WORKERS` (or `MOLCOPA_COMPARE_WORKERS`) x N, and the memory grows with it. `COMPARATOR_SAVE_SVG=0` saves only the PNG of the per-tile comparison figure, not the SVG.
- **Comparison set and tiles** (both scripts): outputs go to `<Region>_<Year>_UTM/Comparison/$COMPARISON_SET/` (env var, default `benchmark_tiles`; use another name, e.g. `cci_ph2_cycle2`, for comparisons that are not the benchmarking, so the two never mix). `--all-tiles` compares every tile that has both a MOLCA / MOLCOPA raster (found by file name in `Tiffs/`) and a CCI raster, instead of the benchmark tile list.
- **CCI product version** (both scripts): `CCI_PRODUCTS_DIR` (default `$CCI_DATA_DIR/products_ph2_cycle1_v1`), `CCI_DIR_TEMPLATE` (folder of one region/year, placeholders `{products}` `{res}` `{area}` `{year}`; default `{products}/{res}/{area}/{year}`; cycle 2 static: `{products}/{area}/static/v2.1/geotiff/{res}/tiles/{year}`) and `CCI_RECLASS_RULE` (default `$CCI_DATA_DIR/reclassify_rules/CCI_phase2_to_molca.csv`). A tile is compared when a CCI raster of it is found at any depth below that folder.

#### 🌻 Batch Tool: `batch_compare_molcopa_ph2_esa_cci_benchmarking.py`
Same comparison for the MOLCOPA strategies; one output folder per strategy, `compare_molcx_<strategy>_esa_cci_ph2/`.
- **Options**: `--strategies` (default: all 9, e.g. `--strategies MixOAMajor_3_067`), `--skip-years` (default: every year except 2019; the flag without a value runs every year), `--skip-regions` (default: Amazon Siberia; the flag without a value runs every region). `MOLCOPA_COMPARE_WORKERS` runs strategies in parallel (default 1); `IS_BENCHMARKING` and the path variables as above.
- **Usage**:
  ```bash
  python3 comparator/batch_compare_molcopa_ph2_esa_cci_benchmarking.py --skip-regions --skip-years 1990 1995 --strategies MixOAMajor_3_067
  ```

#### 🌻 CINECA job: `benchmark_cci_molca_mix.slurm`
Compares CCI HRLC with MOLCA (= MOLCOPA `N`) and the MOLCOPA mix map (`MixOAMajor_3_067`) on Leonardo, on every tile with both rasters (`TILES=all`, default; `TILES=benchmark` for the benchmark tiles), in the comparison set `COMPARISON_SET` (default `cci_ph2_cycle2`, not `benchmark_tiles`). Data from `$WORK/$USER/ESA_CCI_HRLC_Phase2`, CCI HRLC from `CCI_products/products_ph2_cycle2_v1` (cycle 2 static layout), legend from `config/MOLCA_legend.csv`. Only Siberia 2019 of cycle 2 is available for now, so by default only Siberia 2019 is compared (`SKIP_REGIONS="Amazon Africa"`, every year but 2019 skipped). Steps (`STEPS`, default all six):
1. `compare`: the two batch compare scripts above, one after the other (MOLCOPA with `--strategies $MOLCOPA_STRATEGY`). `compare_molca` / `compare_molcopa` run only one of them, so the two can be submitted as separate jobs that run at the same time (each with its own resources and time limit; after a timeout only the failed one is resubmitted);
2. `molca`: `batch_aggregate_all.sh MOLCA` (multi-year MOLCA figures in `comparison_summary/MOLCA/$COMPARISON_SET/`);
3. `molcopa`: `REFERENCE_STRATEGY=$MOLCOPA_STRATEGY batch_aggregate_all.sh MOLCOPA` (per region/year `aggregated_results/`, summaries, strategy ranking, Mix-only pack and figures in `comparison_summary/MOLCOPA/$COMPARISON_SET/`);
4. `combined`: one pack with **MOLCA and Mix as two strategies** (`build_cci_benchmark_pack.py --strategies MOLCA MixOAMajor_3_067 --map_name MOLCOPA`), then `verify_cci_benchmark_pack.py` and `plot_cci_benchmark.py`, in `comparison_summary/MOLCA_vs_MixOAMajor_3_067/$COMPARISON_SET/cci_benchmark_pack/`. Columns and figure labels say "MOLCOPA" for the reference map; the strategy axis shows `MOLCA` and `MixOAMajor (0.67)`. In years without MOLCOPA only MOLCA is shown.
5. `maps`: `batch_generate_maps.sh` with `PRODUCTS="MOLCA MOLCOPA"`: a folium map per region / year and product, and one dashboard with both, `comparison_summary/MOLCA_vs_MixOAMajor_3_067/$COMPARISON_SET/super_dashboard.html`;
6. `gpkg`: `batch_export_gpkg.sh` with `PRODUCTS="MOLCA MOLCOPA"`: a GeoPackage per region / year and product, and the combined one with MOLCA and Mix side by side and the QGIS styles, `comparison_summary/MOLCA_vs_MixOAMajor_3_067/$COMPARISON_SET/benchmark_results.gpkg`, plus the static tile maps in `tile_maps/` next to it.
   `maps` and `gpkg` need `folium`, `mgrs` and `geopandas` in the conda environment (`pip install folium mgrs`); the job checks this first.
- **Resume**: after a timeout or `scancel`, resubmit the same job; finished tiles (`<TID>.done`) are skipped. `OVERWRITE=1` recomputes every tile. Before `molca` / `molcopa` / `combined` / `maps` / `gpkg`, the job stops and lists the tiles of `COMPARISON_SET` that have outputs but no `<TID>.done` (partial results); `CHECK_COMPLETE=0` skips this check.
- **Threads**: the job sets `OMP_NUM_THREADS=1` (and the BLAS / GDAL equivalents) and `MPLBACKEND=Agg`, so each tile process uses one core. Check the memory with `seff <jobid>` after a first run and adapt `TILE_WORKERS` (or add `#SBATCH --mem`).
- **Options** (`sbatch --export=ALL,...`): `SKIP_YEARS`, `SKIP_REGIONS` (empty value = skip nothing), `STEPS`, `OVERWRITE`, `CHECK_COMPLETE`, `TILE_WORKERS` (tiles at the same time, default 8), `WORKERS` (region / years at the same time, default 1; `WORKERS x TILE_WORKERS` should not exceed `--cpus-per-task`, now 32), `SAVE_SVG` (default 1; 0 = PNG only), `MOLCOPA_STRATEGY` (default `MixOAMajor_3_067`), `COMPARISON_SET`, `TILES`, `CCI_PRODUCTS_DIR`, `CCI_DIR_TEMPLATE`, `CCI_RECLASS_RULE`.
- **Usage** (from `validators/scripts/`):
  ```bash
  sbatch comparator/benchmark_cci_molca_mix.slurm                                          # Siberia 2019
  sbatch --export=ALL,SKIP_REGIONS=,SKIP_YEARS= comparator/benchmark_cci_molca_mix.slurm   # all regions and years
  sbatch --export=ALL,STEPS="combined" comparator/benchmark_cci_molca_mix.slurm  # only rebuild the pack and figures
  # the two compares as two jobs at the same time, then the aggregation once both succeeded
  J1=$(sbatch --parsable --export=ALL,STEPS=compare_molca comparator/benchmark_cci_molca_mix.slurm)
  J2=$(sbatch --parsable --export=ALL,STEPS=compare_molcopa comparator/benchmark_cci_molca_mix.slurm)
  sbatch --dependency=afterok:$J1:$J2 --export=ALL,STEPS="molca molcopa combined" comparator/benchmark_cci_molca_mix.slurm
  ```

---

### Step 2: Results Aggregation

Aggregates individual tile CSV results into unified Excel workbooks and provides statistical plots.

#### Core Tool: `aggregate_benchmark_results.py`
Compiles results into vertical (by comparison) and horizontal (by tile) formats.
- **Visuals**: Generates OA trend charts and multi-layer Radar charts for class-wise performance.
- **Verification**: Use `--verify` to ensure data consistency between raw CSVs and the final report.
- **Usage**:
  ```bash
  python3 comparator/aggregate_benchmark_results.py --input_dir "/path/to/benchmark_tiles" --verify
  ```

#### Global Super-Aggregation: `super_aggregate_results.py`
Aggregates results **across** multiple regions and years (e.g., Africa + Amazon + Siberia) to provide a global performance overview.
- **Inputs**: Scans for the output of `aggregate_benchmark_results.py` (`compiled_*.csv` files, including `compiled_all_counts.csv`).
- **Added columns** (in every metrics sheet):
  - `Strategy`: readable MOLCOPA strategy name parsed from `Comparison_Group` (e.g. `compare_molcx_Majority_3_09_esa_cci_ph2` → `Majority_3_09`).
  - `Coverage_Pct`: fraction of MOLCOPA pixels in the tile that are not No Data, derived from the class pixel counts.
- **Outputs**:
  - `summary_by_region/summary_region_*.xlsx`, `summary_by_year/summary_year_*.xlsx`, `summary_by_tile/summary_tile_*.xlsx`: per-region / per-year / per-tile breakdowns.
  - `summary_global_performance.xlsx`: the master report, with sheets:
    - `Trend_Metrics_Across_Years`, `Trend_IoU_Across_Years`: mean metrics per year and strategy.
    - `Global_Metrics`, `Global_IoUs`, `Global_PA/UA/F1/Support`: one row per strategy, all regions/years/tiles combined.
    - `Strategy_Ranking`: decision-level summary, strategies ranked by mean `Overall_Accuracy` with `Coverage_Pct`, sample count `N` and `Rank`.
    - `Strategy_Ranking_By_Region`: the same ranking within each region.
- **Usage**:
  ```bash
  python3 comparator/super_aggregate_results.py --base_dirs "/path/to/region1" "/path/to/region2" --output_dir "./global_reports"
  ```

#### Strategy Ranking Plots: `plot_strategy_ranking.py`
Plots the `Strategy_Ranking` / `Strategy_Ranking_By_Region` sheets of `summary_global_performance.xlsx`.
- **Outputs** (default: `plots/` next to the summary file):
  - `strategy_ranking_bar_<Region>.png`: per-region ranking by `Overall_Accuracy`, each bar annotated with coverage.
  - `strategy_ranking_bar.png`: the same ranking over all regions. All bar charts share the x-axis range, so they can be compared directly.
  - `strategy_accuracy_vs_coverage.png`: accuracy vs. coverage trade-off; small markers = mean per region (shape = region), large black-edged markers = overall mean per strategy.
- **Usage**:
  ```bash
  python3 comparator/plot_strategy_ranking.py --summary_xlsx "/path/to/super_aggregated_results/summary_global_performance.xlsx"
  ```

#### CCI HRLC Benchmarking Data Pack: `build_cci_benchmark_pack.py`
Builds report-ready ESA CCI HRLC benchmarking tables directly from the per-tile `*_confusion_matrix.csv` files written by `comparator.py` (rows = reference map, columns = CCI HRLC, pixel counts).
- **Reference map** (`--map_name`, default `MOLCOPA`): MOLCOPA (one comparison folder per strategy) or MOLCA (one folder, `compare_molca_esa_cci_ph2`, strategy `MOLCA`). It names the reference columns below: `MOLCOPA_*` for MOLCOPA, `MOLCA_*` for MOLCA. `--reference_strategy` defaults to the only strategy when there is one (MOLCA), else `Majority_3_09`.
- **Pooled metrics**: scope-level metrics are computed on the pixel-summed confusion matrix of all tiles in the scope (Region-Year / Region / Year / All), not by averaging per-tile values. The unweighted tile mean is kept as `OA_TileMean` for comparison.
- **CSV outputs** (all strategies, long format for filtering/pivoting):
  - `tile_confusion_long.csv`: atomic data, one row per strategy × region × year × tile × MOLCOPA class × CCI class.
  - `tile_metrics.csv`: OA, Kappa and Pontius disagreement per tile, plus `Tile_Pixels`, `MOLCOPA_Valid_Pixels`, `Common_Valid_Ratio` (read from `count_comparison_*.csv`) and `Comparison_Figure`, the path of the per-tile map figure written by `comparator.py`.
  - `pooled_confusion_long.csv`, `pooled_metrics.csv`: pooled confusion matrices and OA / Kappa / disagreement per scope and strategy. `pooled_metrics.csv` also has `MOLCOPA_Valid_Ratio` (MOLCOPA coverage of the benchmark tiles) and `Common_Valid_Ratio` (share labelled in both maps).
  - `pooled_class_metrics.csv`: per-class CCI user's / producer's accuracy, F1, IoU and class-area shares (CCI vs. MOLCOPA).
- **Excel report** `cci_benchmark_report_<strategy>.xlsx` for one reference strategy: `README` (definitions), `Overview`, `Class_Accuracy`, `Strategy_Sensitivity` (how CCI's OA changes with the reference strategy) and `CM_*` pooled confusion matrices with totals. With the area estimation: `EM_<Region>_<Year>` (error matrix of area proportions with UA / PA / F1 / OA and their SEs), `Area_<Region>_<Year>` (mapped and estimated class areas) and `Tile_OA_Area` / `Tile_Class_Area` (per tile).
- **Area estimation** (Olofsson et al. 2014, `validators/area_estimation.py`): CCI HRLC is the map (strata = CCI classes, rows), the reference map gives the reference class (columns). Per tile (`Level = Tile`) and per region-year (`Level = Region-Year`, `TID = All`):
  - `area_error_matrix_long.csv`: error matrix of estimated area proportions `p_ij` (share of the common valid area), with pixel counts and area (ha).
  - `area_accuracy_overall.csv`: OA, area (ha), number of tiles and pixel size.
  - `area_class_metrics.csv`: per class UA, PA, F1, map share `p_map`, reference share `p_ref`, mapped area `Area_map_ha` and sample-based area estimate `Area_est_ha` (= area × `p_ref`).
  - Every value has two standard errors and the 95% CI half-width (`_CI95_` = 1.96 SE). `_SE_pixel`: pixels as a stratified random sample (Olofsson eqs. 5–7 and 10, the same linearized estimator for F1 and `p_ij`); the comparison is a census of the tiles and neighbouring pixels are correlated, so it is formal only and close to 0. `_SE_cluster`: the benchmark tiles as sampling units (ratio estimator over the tiles, linearized variance, no finite-population correction), region-year only and from 2 tiles; the tiles are not a probability sample, so it describes the variation between tiles.
  - Areas use the pixel size of every tile: 109.8 km / √(tile pixels), 10 or 30 m; otherwise from the year (2019: 10 m, else 30 m), with a warning.
  - All values are agreement with the reference map on the common valid area of the benchmark tiles, not accuracy against reference data or areas of the whole region.
- **Formulas** (rows $i$ = CCI class = stratum, columns $j$ = reference class, $q$ classes):
  - **Inputs.** For one unit (a tile, or a region-year):
    - $n_{ij}$: pixels of CCI class $i$ and reference class $j$, with $n_{i\cdot}=\sum_j n_{ij}$ and $n=\sum_i n_{i\cdot}$;
    - $A_{m,i}$: mapped area of CCI class $i$ (pixels × pixel area); $A=\sum_i A_{m,i}$: common valid area (ha);
    - $W_i = A_{m,i}/A$: weight of stratum $i$.
  - **Error matrix of estimated area proportions** (Olofsson et al. 2014, eq. 4):

    $$\hat p_{ij} = W_i\,\frac{n_{ij}}{n_{i\cdot}},\qquad \hat p_{i\cdot}=\sum_j \hat p_{ij}=W_i,\qquad \hat p_{\cdot j}=\sum_i \hat p_{ij}$$

    With a census (all pixels compared), $W_i = n_{i\cdot}/n$, so $\hat p_{ij}=n_{ij}/n$.
  - **Point estimates:**

    | Metric | Formula |
    |---|---|
    | Overall accuracy | $\hat O=\sum_{k} \hat p_{kk}$ |
    | User's accuracy | $\hat U_k=\hat p_{kk}/\hat p_{k\cdot}$ |
    | Producer's accuracy | $\hat P_k=\hat p_{kk}/\hat p_{\cdot k}$ |
    | F1 | $\hat F_k = \dfrac{2\hat p_{kk}}{\hat p_{k\cdot}+\hat p_{\cdot k}} = \dfrac{2\hat U_k\hat P_k}{\hat U_k+\hat P_k}$ |
    | Map share | $p_{map,k}=\hat p_{k\cdot}$ |
    | Reference share | $p_{ref,k}=\hat p_{\cdot k}$ |
    | Mapped area | $A_{m,k}$ |
    | Estimated area | $\hat A_k = A\,\hat p_{\cdot k}$ |

  - **`SE_pixel`: pixels as a stratified random sample (strata = CCI classes).** Each formula is one function in `area_estimation.py`; equation numbers are those of Olofsson et al. (2014).
    - Notation: $\hat u_{ij}=n_{ij}/n_{i\cdot}$ is the share of cell $(i,j)$ within stratum $i$, and $\hat U_k=\hat u_{kk}$.
    - Every sum has the same building block, `binomial_term`: $\hat u(1-\hat u)/(n_{i\cdot}-1)$, the variance of a share estimated from the $n_{i\cdot}$ pixels of one stratum.

    | Metric (function) | Variance |
    |---|---|
    | $\hat p_{ij}$ (`var_cell`) | $W_i^2\,\dfrac{\hat u_{ij}(1-\hat u_{ij})}{n_{i\cdot}-1}$ (only stratum $i$ contributes) |
    | $\hat O$ (`overall_accuracy`, eq. 5) | $\displaystyle\sum_i W_i^2\,\frac{\hat U_i(1-\hat U_i)}{n_{i\cdot}-1}$ |
    | $\hat U_k$ (`users_accuracy`, eq. 6) | $\dfrac{\hat U_k(1-\hat U_k)}{n_{k\cdot}-1}$ |
    | $\hat p_{\cdot k}$ (`reference_proportion`, eq. 10) | $\displaystyle\sum_i W_i^2\,\frac{\hat u_{ik}(1-\hat u_{ik})}{n_{i\cdot}-1}$ |
    | $\hat P_k$ (`producers_accuracy`, eq. 7) | $\displaystyle\frac{1}{\hat p_{\cdot k}^2}\left[W_k^2(1-\hat P_k)^2\frac{\hat U_k(1-\hat U_k)}{n_{k\cdot}-1}+\hat P_k^2\sum_{i\ne k}W_i^2\frac{\hat u_{ik}(1-\hat u_{ik})}{n_{i\cdot}-1}\right]$ |
    | $\hat F_k$ (`f1_score`) | $\displaystyle\frac{1}{(\hat p_{k\cdot}+\hat p_{\cdot k})^2}\left[W_k^2(2-\hat F_k)^2\frac{\hat U_k(1-\hat U_k)}{n_{k\cdot}-1}+\hat F_k^2\sum_{i\ne k}W_i^2\frac{\hat u_{ik}(1-\hat u_{ik})}{n_{i\cdot}-1}\right]$ |
    | $\hat A_k$ (eq. 11) | $\mathrm{SE}(\hat A_k)=A\cdot\mathrm{SE}(\hat p_{\cdot k})$ |
    | $p_{map,k}$, $A_{m,k}$ | known (they define the strata), so SE = 0 |

    - **PA.** Eq. 7 in the paper uses the mapped areas $N_{i\cdot}=A\,W_i$ and $\hat N_{\cdot k}=A\,\hat p_{\cdot k}$. $A$ cancels, which gives the form above.
    - **F1.** The paper has no F1 variance. It is derived the same way as eq. 7, by linearizing the ratio:
      - a pixel of stratum $k$ counts $2-\hat F_k$ if it is correct and $-\hat F_k$ otherwise;
      - a pixel of another stratum counts $-\hat F_k$ if its reference class is $k$, and 0 otherwise;
      - each stratum adds $W_i^2$ × the variance of these values / $n_{i\cdot}$.
    - **Small strata.** A stratum with $n_{i\cdot}\le 1$ adds 0. The UA of such a class has SE = NaN.
    - **Undefined metrics.** PA ($\hat p_{\cdot k}=0$) and F1 ($\hat p_{k\cdot}+\hat p_{\cdot k}=0$) are NaN when not defined.
  - **`SE_cluster`: tiles $t=1..T$ of a region-year as the sampling units (`cluster_estimates`).**
    - **Tile totals.** With $a_{t,ij}$ the area (ha) of cell $(i,j)$ in tile $t$:
      - $A_t$: tile area;
      - $a_{t,k\cdot}$: mapped area of $k$;
      - $a_{t,\cdot k}$: reference area of $k$;
      - $a_{t,kk}$: agreed area of $k$.
    - **Each metric is a ratio of these totals** $\hat R=\sum_t y_t/\sum_t x_t$:

    | Metric | $y_t$ | $x_t$ |
    |---|---|---|
    | $\hat p_{ij}$ | $a_{t,ij}$ | $A_t$ |
    | $\hat O$ | $\sum_k a_{t,kk}$ | $A_t$ |
    | $\hat U_k$ | $a_{t,kk}$ | $a_{t,k\cdot}$ |
    | $\hat P_k$ | $a_{t,kk}$ | $a_{t,\cdot k}$ |
    | $\hat F_k$ | $2a_{t,kk}$ | $a_{t,k\cdot}+a_{t,\cdot k}$ |
    | $p_{map,k}$ | $a_{t,k\cdot}$ | $A_t$ |
    | $\hat p_{\cdot k}$ | $a_{t,\cdot k}$ | $A_t$ |

    - **Variance** (`ratio_var_cluster`; with replacement, no finite-population correction, needs $T\ge 2$):

    $$\hat V(\hat R)=\frac{T}{T-1}\,\frac{\sum_t (y_t-\hat R\,x_t)^2}{\left(\sum_t x_t\right)^2}$$

    - **Map share.** It is estimated from the tiles too, so $p_{map}$ and $A_m$ have an SE here.
  - **Areas and intervals:** $\mathrm{SE}(\hat A_k)=A\cdot\mathrm{SE}(\hat p_{\cdot k})$ (and likewise for $A_m$). 95% CI: $\pm 1.96\,\mathrm{SE}$, stored as the `_CI95_` half-width.
  - **Pixel area:** pixel size $s=109\,800\ \mathrm{m}/\sqrt{\text{tile pixels}}$, rounded to 10 or 30 m; area of a pixel $=s^2/10^4$ ha.
  - **Reference:** Olofsson, P., Foody, G. M., Herold, M., Stehman, S. V., Woodcock, C. E., Wulder, M. A. (2014). Good practices for estimating area and assessing accuracy of land change. *Remote Sensing of Environment*, 148, 42–57.
- **Usage**:
  ```bash
  python3 comparator/build_cci_benchmark_pack.py \
    --base_dirs "/path/to/Historic_products_processing/MOLCOPA" "/path/to/Static_products_processing/MOLCOPA" \
    --legend "/path/to/MOLCA_legend.csv" \
    --reference_strategy Majority_3_09 \
    --out_dir "/path/to/cci_benchmark_pack"
  # MOLCA: --base_dirs .../Historic_products_processing/MOLCA .../Static_products_processing/MOLCA --map_name MOLCA
  # MOLCA + MOLCOPA mix as two strategies: --base_dirs <the MOLCA and MOLCOPA dirs> --map_name MOLCOPA \
  #     --strategies MOLCA MixOAMajor_3_067 --reference_strategy MixOAMajor_3_067
  ```
- `--strategies` keeps only the listed strategies (default: all); `--comparison_set` reads `Comparison/<set>/` (default `benchmark_tiles`); `verify_cci_benchmark_pack.py` takes the same flags. The verification also recomputes the area estimates from the raw matrices (p_ij, OA / UA / PA / F1, area sums, OA pixel SE with Olofsson eq. 5, OA cluster SE).

#### Pack Integrity Check: `verify_cci_benchmark_pack.py`
Independent check of the pack against the raw `comparator.py` outputs. It does not use the pack builder's code; every number is recomputed from the raw files.
- **Per tile**:
  - OA and Kappa from `*_all_metrics_summary.csv` (sklearn, pixel level) = OA and Kappa recomputed from the raw `*_confusion_matrix.csv` = `tile_metrics.csv`;
  - common valid pixels, tile pixels and MOLCOPA valid pixels = raw matrix / `count_comparison_*.csv`.
- **Per region / year / strategy**: the raw matrices are re-summed, and the pooled OA, Kappa, valid pixels, MOLCOPA coverage, tile count, tile-mean OA and per-class CCI UA / PA / share difference must equal `pooled_metrics.csv` and `pooled_class_metrics.csv`.
- **Per tile confusion**: every non-zero cell of the raw matrices equals `tile_confusion_long.csv` (used by the tile figures).
- **Optional (`--summary_dir`)**: every row of `summary_region_*.xlsx` from `super_aggregate_results.py` has the raw OA and Kappa.
- **Output**: prints PASS/FAIL per check with example keys for failures. Exit code 1 if anything fails.
- **Usage** (`--map_name MOLCA` for a MOLCA pack):
  ```bash
  python3 comparator/verify_cci_benchmark_pack.py \
    --base_dirs "/path/to/Historic_products_processing/MOLCOPA" "/path/to/Static_products_processing/MOLCOPA" \
    --pack_dir "/path/to/cci_benchmark_pack" [--map_name MOLCA] [--summary_dir "/path/to/super_aggregated_results/summary_by_region"]
  ```

#### CCI HRLC Benchmarking Figures: `plot_cci_benchmark.py`
Figures (PNG + SVG, in `<pack_dir>/figures`) for benchmarking CCI HRLC with MOLCOPA as the reference.
- **Reading the numbers**: all values are *agreement* with MOLCOPA, not accuracy. They are computed on pixels labelled in both maps and pooled over the benchmark tiles.
- **2019 vs 2024**: 2019 compares CCI HRLC10 with static MOLCOPA (10 m); 2024 compares HRLC30 with historic MOLCOPA (30 m). These are different products, so differences between the years are not changes over time.
- **Figures**:
  - `agreement_vs_coverage_<Region>` / `_all_regions`: OA and kappa per strategy (separate panels) against `MOLCOPA_Valid_Ratio`, colour = year; the Majority family is joined; strategy labels are on the OA panel.
  - `cci_class_ua_pa_heatmap_<Region>_<Year>` / `_all_regions_<Year>`: CCI UA and PA per class × 9 strategies. `–` means not defined (UA: CCI has no pixels of the class; PA: MOLCOPA has none).
  - `cci_class_share_diff_heatmap_<Region>_<Year>`: CCI share − MOLCOPA share of the common area, in percentage points (red: CCI maps more of the class, blue: less).
  - `cci_main_confusions_<Region>_<Year>`: the 8 largest disagreement pairs ("Forest as Shrubland" = MOLCOPA Forest pixels that CCI labels Shrubland) × 9 strategies, as a share of the MOLCOPA class.
  - Good and bad tiles:
    - Tiles are scored per region and year by three means over the 9 strategies: OA, kappa and class F1. Tiles whose mean common area is below 5% are not ranked.
    - Class F1 is the mean F1 (2·TP / (MOLCOPA pixels + CCI pixels) of the class) over the classes with at least 1% of the common valid pixels in either map, each class weighted equally. It shows class-level agreement that OA hides when one class dominates.
    - Dominant class: the class with the largest MOLCOPA share of the tile's common pixels (mean over strategies). When one class dominates, OA can be high while kappa is low, e.g. Africa 2019 36NYP (Forest 98%, OA 0.96, kappa 0.20).
    - The best 2 and worst 2 by each score are selected and listed in `<pack_dir>/selected_tiles.csv`, with reasons, the three scores, the dominant class and its share, and the paths of the 9 `comparator.py` map figures.
    - Cross-year pairing: a tile selected in one year is also plotted for the other year of its region, with "not selected in <year>" in the title. In `selected_tiles.csv` these rows have `Selected = False` and `Selected_In_Other_Year` gives the other year's reasons.
    - `tile_ranking_<Region>_<Year>`: all tiles, with the OA range over the strategies, mean OA, mean kappa, mean class F1 and the dominant class; the selected tiles are marked.
    - `tile_<TID>_<Region>_<Year>`: one 2×2 figure per selected tile: the tile's OA, kappa and class F1 per strategy against the region's pooled values; the class composition (MOLCOPA and CCI bars per strategy); the class share difference; and the tile's main confusions.
- **Usage**: `python3 comparator/plot_cci_benchmark.py --pack_dir "/path/to/cci_benchmark_pack" [--out_dir ...]`

#### MOLCA vs CCI HRLC Figures: `plot_molca_cci_benchmark.py`
Figures (PNG + SVG, in `<pack_dir>/figures`) for a pack built with `--map_name MOLCA`. MOLCA is one map with many years, so the years are on one axis (instead of the strategies). Values are agreement with MOLCA on pixels labelled in both maps, pooled over the benchmark tiles. 2019 (CCI HRLC10 vs static MOLCA, 10 m) is drawn apart from the other years (HRLC30 vs historic MOLCA, 30 m). The plotted values of every figure are saved in `<pack_dir>/figures/data/`:
- `agreement_by_year_<Region>` / `_all_regions`: OA and kappa per year (top; per region on one 0–1 axis, OA solid / kappa dashed) and the MOLCA valid ratio of the benchmark tiles (bottom). Data: `agreement_by_year.csv` (also Pontius disagreement, tile-mean OA, pixel counts).
- `cci_class_ua_pa_heatmap_<Region>` / `_all_regions`: CCI UA and PA per class × year. Data: `cci_class_ua_pa.csv` (also F1, IoU, pixels).
- `cci_class_share_diff_heatmap_<Region>` / `_all_regions`: CCI share − MOLCA share of the common area per class × year, percentage points. Data: `cci_class_share_diff.csv`.
- `cci_main_confusions_<Region>`: the 8 largest disagreement pairs (summed over the years) × year, as a share of the MOLCA class. Data: `cci_main_confusions.csv` (with pixel counts).
- `tile_agreement_by_year_<Region>` / `_all_regions`: OA of every benchmark tile per year and the median. Data: `tile_agreement.csv` (per TID, with the path of the `comparator.py` map figure).
- `tile_agreement_heatmap_<Region>`: per tile (rows, best mean OA of the historic years at the top) and year: OA, kappa and the common valid ratio; OA / kappa cells with less than 5% of the tile labelled in both maps are greyed. Data: `tile_agreement.csv`.
- `tile_dominant_class_<Region>`: dominant class (largest share of the pixels labelled in both maps) per year (rows) and tile (columns), MOLCA on top and CCI below; cells in the MOLCA legend colours with the class abbreviation and share (%); CCI cells whose dominant class differs from MOLCA are outlined; tiles in TID order. Data: `tile_dominant_class_<MOLCA|CCI>_<Region>.csv` (rows = year, columns = TID, value = class) and `tile_dominant_class.csv` (long, with the share).
- `tiles/tile_<TID>_<Region>`: one figure per tile across the years: OA and kappa (with the region's pooled OA as reference), MOLCA valid ratio and common valid ratio, MOLCA and CCI class composition of the common pixels (map legend colours, as in the `comparator.py` maps) and the tile's 6 main confusions. Data: `tile_agreement.csv`, `tile_class_composition.csv`, `tile_main_confusions.csv`.
- **Usage**: `python3 comparator/plot_molca_cci_benchmark.py --pack_dir "/path/to/cci_benchmark_pack" [--out_dir ...]`

#### Land Cover Correlation Analysis: `plot_lc_metric_correlations.py`
Analyzes the relationship between Land Cover class occupancy (how much of a tile is covered by a class) and the resulting accuracy metrics (OA, Kappa, etc.).
- **Visuals**: Generates multi-panel scatter plots (PNG) and interactive matrices (HTML) showing correlations across regions and years.
- **Usage**:
  ```bash
  python3 comparator/plot_lc_metric_correlations.py --input_dir "/path/to/results" --group "compare_molca_esa_cci_ph2"
  ```

#### 🌻 Batch Script: `batch_aggregate_all.sh`
Runs the whole aggregation for one product, MOLCOPA (default) or MOLCA. Scans `Historic_products_processing/<PRODUCT>` and `Static_products_processing/<PRODUCT>` for `*_UTM/Comparison` folders and runs, in order:
1. `aggregate_benchmark_results.py` for each region/year (output stays in place: `<Region>_<Year>_UTM/Comparison/benchmark_tiles/aggregated_results/`);
2. `super_aggregate_results.py`;
3. `plot_strategy_ranking.py` (MOLCOPA only: it ranks strategies);
4. `build_cci_benchmark_pack.py --map_name <PRODUCT>` (reference strategy: `N` for MOLCOPA, `MOLCA` for MOLCA; classes ordered by `LEGEND_CSV`);
5. `verify_cci_benchmark_pack.py --map_name <PRODUCT>` on the new pack (also checks `summary_by_region/`); only if it passes:
6. `plot_cci_benchmark.py` (MOLCOPA) or `plot_molca_cci_benchmark.py` (MOLCA) on the new pack;
7. `plot_lc_metric_correlations.py`, once per scan directory.

- **Configuration**: the product is the first argument; `PYTHON` (a python with pandas, default `python3`) `COMPARISON_SET` (default `benchmark_tiles`: reads `Comparison/<set>/`, writes `comparison_summary/<PRODUCT>/<set>`; `super_aggregate_results.py` and `plot_lc_metric_correlations.py` get `--comparison_set` so other sets are not mixed in), `REFERENCE_STRATEGY` (reference strategy of the pack's Excel report; default `N` for MOLCOPA, `MOLCA` for MOLCA; set it when `N` was not compared, e.g. `MixOAMajor_3_067`), `PROCESSING_ROOT` (default: `MOLCX_processing` on the CCI HRLC volume) and `LEGEND_CSV` (default: on the CCI HRLC volume) can be set in the environment; the Python scripts are found next to the shell script. Output goes to `$PROCESSING_ROOT/comparison_summary/<PRODUCT>/benchmark_tiles`.
- **Output location**: all cross-region results (steps 2–7) are written under `$OUTPUT_ROOT/super_aggregated_results/`, not into the source data directories:
  ```
  $OUTPUT_ROOT/super_aggregated_results/
  ├── summary_global_performance.xlsx, summary_by_region/, summary_by_year/, summary_by_tile/, super_compiled_*.csv
  ├── plots/                  # strategy ranking bars (per region + overall), accuracy-vs-coverage scatter
  ├── cci_benchmark_pack/     # CCI HRLC benchmarking CSVs, cci_benchmark_report_<strategy>.xlsx, selected_tiles.csv, figures/
  └── lc_correlation/
      └── <parent>_<scan_dir>/  # e.g. Historic_products_processing_MOLCOPA: lc_indice_correlation.csv + lc_indice_correlation_plots/
  ```
  The correlation results get one subfolder per scan directory because `plot_lc_metric_correlations.py` writes its CSV one level above `--output_dir`; a shared folder would let the scan directories overwrite each other.
- **Usage**:
  ```bash
  ./comparator/batch_aggregate_all.sh            # MOLCOPA
  ./comparator/batch_aggregate_all.sh MOLCA
  PYTHON=~/miniconda3/bin/python ./comparator/batch_aggregate_all.sh MOLCA
  ```

---

### Step 3: Interactive Visualization

Generates web-based maps for spatial inspection of performance metrics.

#### Core Tool: `generate_folium_map.py`
Creates an interactive Folium HTML map.
- **Popups**: compact (340 px): one row per map with OA / Kappa / MCC; one class table sorted by the share of the reference pixels with PA / UA / F1 per map (only F1 when there are more than two maps), cells coloured like the map; below it one chart with, per class, one F1 bar per map and PA (down triangle) / UA (up triangle) markers on it. Strategy names are shortened (`MixOAMajor_3_067` -> `Mix 0.67`, `Majority_3_05` -> `Maj 0.5`); hover a map or class for the full name / pixel count. `--no_popup_chart` leaves the chart out (tables only, smaller HTML).
- **Layers**: Organized using `GroupedLayerControl` for cleaner navigation between metrics.
- **Usage**:
  ```bash
  python3 comparator/generate_folium_map.py --input_dir "/path/to/benchmark_tiles" --year 2019
  ```

#### Global Map Dashboard: `super_aggregate_maps.py`
Aggregates multiple regional Folium maps into a single, unified interactive dashboard with a sidebar menu.
- **Features**: Live search by region/year, zero-latency switching via `srcdoc`, and a premium dark-mode interface.
- **Usage**:
  ```bash
  python3 comparator/super_aggregate_maps.py --base_dirs "/path/to/scan1" "/path/to/scan2" --output "master_dashboard.html"
  ```

#### 🌻 Batch Script: `batch_generate_maps.sh`
Recursively generates maps for all detected regions, automatically detecting the Sentinel-2 year from folder names.
- **Dashboard**: Now automatically triggers `super_aggregate_maps.py` at the end to create a master dashboard, by default `$PROCESSING_ROOT/comparison_summary/<PRODUCTS>/<COMPARISON_SET>/super_dashboard.html` (override with `OUTPUT_DASHBOARD`). Only the maps of `COMPARISON_SET` enter the dashboard (`super_aggregate_maps.py --comparison_set`). With several products, each entry is labelled with its product (e.g. `Siberia · MOLCA`, `Siberia · MOLCOPA`). The dashboard links the per-region maps by relative path: copy it together with their `aggregated_results/` folders.
- **Configuration** (environment): `COMPARISON_SET` (sub-folder of `Comparison/`, default `benchmark_tiles`), `PRODUCTS` (default `MOLCOPA`, e.g. `"MOLCA MOLCOPA"`), `PROCESSING_ROOT` (default: the CCI HRLC volume), `OUTPUT_DASHBOARD`, `PYTHON` (default `python3`).
- **Usage**:
  ```bash
  ./comparator/batch_generate_maps.sh
  COMPARISON_SET=cci_ph2_cycle2 PRODUCTS="MOLCA MOLCOPA" ./comparator/batch_generate_maps.sh
  ```

---

### Step 4: GIS Data Export

Exports results to standard GIS formats for professional cartography and advanced spatial analysis.

#### Core Tool: `export_benchmark_to_gpkg.py`
Converts results to GeoPackage (`.gpkg`) format.
- **Layers**:
  - `all_results`: one row per tile and comparison, with `Processing` (Static / Historic), `Product`, `Region`, `Year`, `Comparison`, `TileID`, the overall metrics of `*_all_metrics_summary.csv` (mIoU skipped), `OA_area` / `OA_area_SE` (area-based OA and its standard error), `Pixel_Size_m`, `Valid_Pixels`, `Common_Area_ha`, `Footprint`;
  - `results_comparison_wide`: one row per tile (and processing / region / year), one column per metric and comparison, e.g. `Overall_Accuracy_molca_esa_cci_ph2` next to `Overall_Accuracy_molcx_MixOAMajor_3_067_esa_cci_ph2`;
  - `class_results`: one row per tile, comparison and class: `UA`, `PA`, `F1`, `p_map`, `p_ref`, `Area_map_ha`, `Area_est_ha`, each with `<metric>_SE`, plus `CCI_Pixels` / `Reference_Pixels` (Olofsson et al. 2014 with CCI = map, as in the pack; UA / PA / F1 equal the pixel-count values of `*_classification_report.csv`).
- **Tile footprint**: the extent of the tile's raster in `<Region>_<Year>_UTM/Tiffs/` (the real Sentinel-2 tile in its UTM CRS, densified every 1 km and reprojected to WGS-84, so the grid rotation is kept); the pixel size is read from it too. Without a raster: the boundary of the 100 km MGRS square (`Footprint = mgrs`; the Sentinel-2 tile is 109.8 km). Neighbouring tiles overlap (about 10 km on each side, more across UTM zones); the layers keep these real footprints. In the QGIS styles, labels that would collide are hidden and appear when zooming in (the static tile maps draw a mosaic without overlaps, see below).
- **Extra pixels of a MOLCOPA map** (comparison `<map>_only`, e.g. `molcx_MixOAMajor_3_067_only_esa_cci_ph2`, shown as `Mix 0.67 only`): a MOLCOPA map is a superset of MOLCA and identical to it where MOLCA has a value, so the confusion matrix of the pixels only the MOLCOPA map labels is the MOLCOPA matrix minus the MOLCA matrix of the same tile. Its metrics (`indices.metrics_from_confusion_matrix`, identical to the comparator's sklearn values) and area estimates are added to every layer for each tile with both comparisons; a tile whose difference has negative counts (not a superset there) is listed in `<output>.skipped.csv`. The QGIS difference styles and the difference panels of the tile maps leave it out (other pixels than MOLCA); in the tile maps it replaces the map's difference panel (MOLCA | Mix 0.67 | Mix 0.67 only).
- **Skipped tiles**: when a `compare_*` folder has `.done` markers, only the tiles with a marker are exported (folders without any marker, from before the resume mechanism, are exported entirely). Tiles without a marker, with an unreadable CSV, without a tile id or without a footprint are listed with the reason in `<output>.skipped.csv` and counted in the log.
- **Several folders**: `--input_dir` takes several comparison set folders (e.g. the MOLCA and the MOLCOPA one) and writes them into one file; `--output` is then required. The same tile and comparison twice is an error.
- **Output and exit code**: all layers are built first and written to a new file that replaces the old one, so no layer of an older run survives; on an error the old file is left untouched. Exit code 1 when an input folder is missing, nothing could be exported, or the layers could not be built or written.
- **QGIS styles (in the GPKG)**: the export stores named styles in the GeoPackage (`layer_styles` table); QGIS applies the default one when a layer is added, and the others are under Layer Properties > Style (or right click > Styles). Every style fills the tiles by the metric and prints its value on the cell (white halo):
  - `all_results`: `OA · <map>`, `Kappa · <map>`, `MCC · <map>`, `OA (area) · <map>`; each draws only that map's rows (the value is `CASE WHEN "Comparison" = '<map>' THEN <metric> END`, the other rows are NULL and not drawn), so no filter is needed. Default: `OA · MOLCA`;
  - `results_comparison_wide`: `ΔOA <map> − MOLCA` (default, diverging: blue = the map agrees more with CCI than MOLCA, red = less, grey = within ±0.005) and `OA · <map>`;
  - `class_results`: `F1 <class> · <map>`, classes by reference area; default: F1 of the largest class of MOLCA.
  Colours: ColorBrewer Spectral (red = low, yellow = middle, blue = high) with fixed breaks (< 0.5, then every 0.05 up to 1), the same in every style and in the static tile maps, so maps are comparable. Set the project CRS to UTM (e.g. EPSG:32642 / 32643) or an equal-area projection; the layers are in EPSG:4326. Breaks and colours are defined once in `comparator/tile_metric_style.py`. North arrow and scale bar are not part of a layer style: in QGIS add them with View > Decorations > North Arrow / Scale Bar (map canvas), or in a Print Layout (Add Item > North Arrow / Scale Bar) for an exported figure.

#### Core Tool: `plot_tile_metric_map.py`
Static tile maps from the GeoPackage (`all_results`): per region / year and metric one figure with one panel per map (MOLCA, MOLCOPA strategies), tiles coloured by the metric with the value printed on each cell, plus a difference panel per map against MOLCA (`map − MOLCA`, diverging); when the GeoPackage has the map's extra pixels (`<map> only`) that panel is shown instead of the difference. Same colours as the QGIS styles; local Lambert equal-area projection centred on the tiles (grid north = true north at the centre); scale bar and north arrow below the first panel (all panels share the scale). Overlapping MGRS footprints are drawn as a mosaic without overlaps (each footprint clipped to the Voronoi cell of its centroid); the panel width grows with the number of tiles across (up to 9 in); differences are printed with 2 decimals; text is white on dark cells; narrow cells (UTM zone seams) get a smaller font, and a value that still does not fit is not printed (counted in a note, all values are in the CSV). Values are not printed above 1200 tiles or when the cells are too small. `--crs` (batch: `TILE_MAP_CRS`) sets the projection: by default the equal-area projection centred on the tiles shows the true shapes, so a region spanning many degrees of longitude at high latitude looks fan-shaped (converging meridians); `--crs EPSG:4326` draws it as QGIS does with the layers' CRS (rectangular, stretched east–west by 1/cos(latitude), e.g. ×2 at 60° N; no scale bar since the scale is not constant). Saves `tile_map_<metric>_<Region>_<Year>.png` and the plotted values as `.csv` next to it.
- **Usage**:
  ```bash
  python3 comparator/plot_tile_metric_map.py --gpkg benchmark_results.gpkg --metrics Overall_Accuracy Kappa --out_dir tile_maps
  ```
- Run automatically by `batch_export_gpkg.sh` on the combined GPKG (`TILE_MAP_METRICS`, default `"Overall_Accuracy Kappa"`, `none` = skip), output in `<combined GPKG folder>/tile_maps/`.
- **Usage**:
  ```bash
  python3 comparator/export_benchmark_to_gpkg.py --input_dir "/path/to/benchmark_tiles"
  python3 comparator/export_benchmark_to_gpkg.py --input_dir <MOLCA>/Siberia_2019_UTM/Comparison/cci_ph2_cycle2 \
      <MOLCOPA>/Siberia_2019_UTM/Comparison/cci_ph2_cycle2 --output combined.gpkg
  ```

#### 🌻 Batch Script: `batch_export_gpkg.sh`
Automates the export process for every `<Region>_<Year>_UTM/Comparison/<COMPARISON_SET>` folder of the product trees `$PROCESSING_ROOT/{Historic,Static}_products_processing/<product>` (output: `<COMPARISON_SET>/aggregated_results/benchmark_results.gpkg`), then writes all of them into one combined file.
- **Configuration** (environment): `COMPARISON_SET` (default `benchmark_tiles`), `PRODUCTS` (default `MOLCOPA`, e.g. `"MOLCA MOLCOPA"`), `PROCESSING_ROOT` (default: the CCI HRLC volume), `COMBINED_GPKG` (default `$PROCESSING_ROOT/comparison_summary/<PRODUCTS>/<COMPARISON_SET>/benchmark_results.gpkg`; `none` = no combined file), `TILE_MAP_METRICS` (static tile maps of the combined file, default `"Overall_Accuracy Kappa"`; `none` = skip), `PYTHON` (default `python3`). Exit code 1 when an export failed.
- **Usage**:
  ```bash
  ./comparator/batch_export_gpkg.sh
  COMPARISON_SET=cci_ph2_cycle2 PRODUCTS="MOLCA MOLCOPA" ./comparator/batch_export_gpkg.sh
  ```

---

## Location: `evaluation_aggregator/`

All scripts described in this section are located in the `evaluation_aggregator/` subdirectory.

---

### A. MOLCA: Grid-Based Classification Pipeline

This pipeline compiles raw point-wise validation records, MGRS grid cell vector geometries, and landscape ecology indices across historic datasets.

#### Core Tool: `aggregate_molca_results.py`
Processes inputs recursively, joining point validation metrics (OA, Kappa, F1) with vector shapes (`tile_stats.gpkg`) and raster statistics (SHDI, valid ratios).
- **Inputs**: pass folders that hold each region / year once (e.g. `Historic_products_processing/MOLCA` and `Static_products_processing/MOLCA`). The script stops if the same `<Region>_<Year>_UTM` is found twice, e.g. when `Cycle1_processing` is scanned too.
- **Class names**: names in the inputs are matched to the legend labels (`config/MOLCA_legend.csv`) ignoring case, underscores and hyphens (`Lichens_and_Mosses` → `Lichens and mosses`); an unknown name stops the script.
- **Databases**:
  - `compiled_evaluation_tiles.csv`: one row per tile: OA, Kappa, samples, SHDI / SIDI / SHEI, valid / nodata ratio and per class PA, UA, F1, samples and `ratio_<Class>` (class pixels / all tile pixels; 0 for classes absent from the dataset).
  - `compiled_evaluation_overall.csv`: one row per region / year: `product` (from the processing folder, e.g. `Historic`, `Static`), OA, Kappa, total samples, `overall_valid_ratio` (mean tile valid ratio), per class PA, UA, F1, samples, `area_ha_<Class>` and `ratio_<Class>` (class pixels / valid pixels).
  - `compiled_evaluation_valid_ratio.csv`: one row per region / year: `pixel_size_m` (30 m historic, 10 m static), number of tiles, total / valid / nodata pixels, `valid_ratio` (valid / all pixels; tiles have the same size, so this equals the tile mean), the tile valid ratio quantiles `tile_valid_ratio_{min,p10,p25,p50,p75,p90,max}` and `tiles_valid_ratio_below_10pct`.
  - `compiled_evaluation_class_distribution.csv`: one row per region / year / class plus a `NoData` row: `pixels`, `area_ha`, `ratio_of_total` (class pixels / all pixels; with NoData sums to 1) and `ratio_of_valid` (class pixels / valid pixels; empty for NoData).
  - Undefined metrics are empty, not 0: PA and F1 without reference samples of the class, UA without pixels mapped as the class, Kappa when reference and map are both a single class (tiles with 1–2 samples).
- **Figures (`figures/`, PNG + SVG)**, generated at the end of every run by `plot_molca_accuracy.py` (from `compiled_evaluation_overall.csv`) and `plot_molca_valid_ratio.py` (from the valid ratio, class distribution and tile CSVs), with the MOLCOPA figure style. The plotted values of every figure family are saved in `figures/data/` (named below):
  - `accuracy_by_year_<Region>` / `_all_regions`: OA and kappa per year with 95% intervals; per region on one 0–1 axis (OA solid, kappa dashed, labelled on the lines), for all regions in two panels (colour = region). Years of the main (historic) product are joined; the static 2019 product is a hollow marker, not joined, since resolution and validation samples differ. Data: `accuracy_by_year.csv` (value, interval, samples).
  - `class_pa_ua_heatmap_<Region>` / `_all_regions`: PA and UA per class × year; cells on fewer than 30 samples are greyed. Data: `class_pa_ua.csv` (value, samples it rests on, greyed flag).
  - `class_samples_heatmap_<Region>` / `_all_regions`: reference samples per class × year. Data: `class_samples.csv`.
  - `valid_ratio_by_year_<Region>` / `_all_regions`: valid pixel ratio per year: every tile (dots), the tile spread (box p25–p75, whiskers p10–p90, line median) and the overall ratio (diamond). Data: `valid_ratio_by_year.csv` (overall and box statistics), `valid_ratio_tiles.csv` (the dots).
  - `class_distribution_total_<Region>` / `_all_regions`: class share of all pixels per year, with NoData; `class_distribution_valid_<Region>` / `_all_regions`: class share of the valid pixels. Data: `class_distribution.csv`.
  - Standalone: `python3 evaluation_aggregator/plot_molca_accuracy.py --in_dir "/path/to/evaluation_summary/MOLCA" [--out_dir ...]`, same for `plot_molca_valid_ratio.py`.
- **Tile plots (`plots/`)**: `accuracy_vs_landscape_diversity.png` (tile OA vs SHDI) and `class_f1_vs_class_ratio.png` (tile class F1 vs class ratio).
- **Interactive Web Dashboard (`evaluation_dashboard.html`)**:
  - Fully responsive layout featuring a **draggable vertical splitter divider** between Leaflet map and Sidebar.
  - Built-in **z-index isolated widescreen modal zoom views** for statistical charts.
  - Real-time **metric toggles and synchronization** (F1-score, PA, UA, or OA vs. occupancy ratio).
- **Usage**:
  ```bash
  python3 evaluation_aggregator/aggregate_molca_results.py \
    --input_dirs "/path/to/Historic_products_processing/MOLCA" "/path/to/Static_products_processing/MOLCA" \
    --out_dir "/path/to/evaluation_summary/MOLCA"
  ```

#### Integrity Check: `verify_molca_data_integrity.py`
Independent check of the compiled outputs against the raw `Validation` / `Stats` files. It does not import the aggregator: every number is recomputed from the raw files, with its own class-name matching.
- **Datasets**: every raw `<Region>_<Year>_UTM` folder appears once in the compiled CSV and nothing else does; a region / year found in two input folders fails.
- **Per region / year**: OA and Kappa recomputed from `total_confusion_matrix.csv` = `total_all_metrics_summary.csv` = compiled; the tile matrices sum to the total matrix; class PA / UA / F1 / samples, class area and ratio, and the valid ratio = raw; all class columns use legend labels.
- **Per tile (all tiles)**: tile ids = `tile_stats.gpkg`; every tile with a confusion matrix is compiled; N, OA, Kappa and class PA / UA / F1 / samples recomputed from the tile matrix; SHDI / SIDI / SHEI, valid / nodata ratio and class ratios = raw; class ratios sum to the valid ratio.
- **Valid ratio and class distribution**: pixel totals, valid ratio, tile quantiles and pixel size = `tile_stats.gpkg`; class pixels, area and share of the valid pixels = `overall_pixel_counts_per_class.csv` (a second raw source besides the gpkg tile counts); NoData = gpkg; the shares of all pixels sum to 1.
- **Dashboard** (`--dashboard_html`, default `<summary>/evaluation_dashboard.html`, skipped if missing): the embedded data is strict JSON and its overall and tile values equal the compiled CSVs (to 4 decimals).
- **Output**: PASS/FAIL per check with example keys for failures. Exit code 1 if anything fails.
- **Usage** (defaults to the CSVs in `/Volumes/CCI HRLC/.../evaluation_summary/MOLCA` when the volume is mounted):
  ```bash
  python3 evaluation_aggregator/verify_molca_data_integrity.py \
    --input_dirs "/path/to/Historic_products_processing/MOLCA" "/path/to/Static_products_processing/MOLCA" \
    [--compiled_tiles ... --compiled_overall ... --compiled_valid_ratio ... --compiled_class_distribution ... --dashboard_html ...]
  ```

---

### B. MOLCOPA: Threshold-Based Confidence Pipeline

This pipeline aggregates evaluation runs that use varying confidence/probability threshold settings (e.g., `N`, `N-1`, `Majority` thresholds), analyzing the operational trade-off between classification accuracy and spatial coverage.

#### Core Tool: `aggregate_molcopa_results.py`
Scans output reports recursively across validation sets (e.g., `SRSVal`, `Trento`) and collects threshold metrics and NoData/masked pixel ratios.
- **Databases** (every table has `threshold`, the raw strategy name, and `threshold_label`, a display name without underscores, e.g. `Majority_3_067` → `Majority (0.67)`, `MixOAMajor_3_067` → `MixOAMajor (0.67)`, `N-1` → `N-1`):
  - `compiled_molcopa_overall.csv`: point-validation metrics per region / year / validation set / threshold: `supports`, OA, Kappa, class F1/PA/UA, and two different coverage measures:
    - `sample_coverage`: share of validation points that receive a label (from `threshold_metrics.csv`; empty for products without validation, `validation_set = No_Validation`);
    - `pixel_valid_ratio`: share of map pixels that are not NoData (same value as `valid_ratio` in the NoData summary).
  - `compiled_molcopa_class_areas.csv`: per region / year / threshold / class, computed from `Stats/valid_data_stats/nodata_analysis.csv` (whole map, independent of the validation set):
    - `pixels`, `area_ha`: the pixel size of each tile is derived from its pixel count and the 109.8 km MGRS tile side (10 m for the static 2019 products, 30 m for the historic ones);
    - `ratio_of_total`: class pixels / all pixels (sums over classes to the valid pixel ratio);
    - `ratio_of_valid`: class pixels / valid pixels (class composition of the mapped area).
  - `compiled_molcopa_nodata_summary.csv`: one row per region / year / threshold with the overall `valid_pixels`, `nodata_pixels`, `nodata_ratio` and `valid_ratio`, followed by three columns per class:
    - `pixels_<Class>`: class pixel count;
    - `ratio_of_total_<Class>`: class pixels / all pixels (sums over classes to `valid_ratio`);
    - `ratio_of_valid_<Class>`: class pixels / valid pixels (sums to 1).

    These are the same numbers as `compiled_molcopa_class_areas.csv`, in wide format (classes as columns) instead of one row per class.
- **Interactive Web Dashboard (`molcopa_dashboard.html`)**:
  - **Threshold Slider Simulation**: Allows users to drag a slider to simulate the effect of threshold choices on spatial coverage and classification correctness. Thresholds are ordered per dataset from the loosest (highest valid pixel ratio) to the strictest, and shown with their display names.
  - **Stats Cards**: OA, Kappa, valid support (with the sample coverage) and the valid pixel ratio of the active threshold.
  - **Dual-Layer Leaflet Map**: 
    - *Points View*: Validation scatter markers (downsampled to 10,000 max points with Canvas renderer) colored dynamically by correctness: 🟢 Correct, 🔴 Incorrect, ⚪ Masked (NoData).
    - *Grids View*: MGRS grid boundaries colored dynamically by their local NoData ratio (light to dark red) under the active threshold; grey when a tile has no statistics. (Automatically defaults to Grids View and disables Points View if point validation data is absent).
  - **Trade-off Curves**: Dual-axis line chart of overall accuracy and valid pixel ratio across the ordered thresholds.
- **Figures (`figures/`, PNG + SVG with editable text)**, generated at the end of every run by `plot_molcopa_valid_ratio.py`:
  - `valid_ratio_dumbbell_<Region>` and `valid_ratio_dumbbell_all_regions`: overall valid pixel ratio per strategy, one dot per year, each dot labelled with its value (lower value on the left, higher on the right; the top row also names the year) (year labels include the pixel size derived from the class areas, e.g. `2019 (10 m)`); strategies ordered by family, each from loose to strict.
  - `class_retention_heatmap_<Region>` and `class_retention_heatmap_all_regions`: rows = classes (only those reaching 1% of the valid area), columns = strategies, one panel per year; each cell = class pixels under the strategy as % of the same class under `Majority (0)`. Values above 100 are possible for strategies outside the Majority family; the colour is capped at 100.
  - Raw class distribution, two bases (`total` = share of all pixels, with a `NoData` row/segment; `valid` = share of the valid pixels), each as:
    - `class_share_heatmap_{total,valid}_<Region>` / `_all_regions`: same layout as the retention heatmap, values in % with two decimals;
    - `class_share_bars_{total,valid}_<Region>` / `_all_regions`: one stacked bar per strategy, one panel per year; segments ≥10% carry their value.
    Every class with at least one pixel in the region is shown individually (no `Other` grouping). In all heatmaps `0` is a true zero; non-zero values below the cell precision are written in scientific notation (in %, e.g. `4.7e-3`). Class colours in the bars come from the validated categorical palette, not the land-cover legend, because the legend colours are not distinguishable enough when stacked next to each other; Built-up (dark grey) and Permanent ice and snow (light blue) get neutral steps because the palette has eight hues. `--min_class_share` only filters the retention heatmaps.
  - Standalone (e.g. with another base strategy or class threshold):
    ```bash
    python3 evaluation_aggregator/plot_molcopa_valid_ratio.py --in_dir "/path/to/evaluation_summary/MOLCOPA" \
      [--out_dir ...] [--base_threshold Majority_3_0] [--min_class_share 0.01]
    ```
- **Point-validation figures (`figures/`, PNG + SVG)**, generated at the end of every run by `plot_molcopa_accuracy.py` from `compiled_molcopa_overall.csv`. Only region/years with a validation set are plotted (currently 2019); file names end with the year.
  - `accuracy_vs_coverage_<Region>_<Year>` / `_all_regions_<Year>`: overall accuracy and Cohen's kappa against `pixel_valid_ratio`, as separate panels (per region: OA | kappa; all regions: an OA row and a kappa row), one colour per validation set. 95% intervals: Wilson for OA; for kappa the approximate SE `sqrt(OA(1-OA) / (n(1-pe)^2))`, with `pe = (OA - kappa) / (1 - kappa)` and `n = supports`. The Majority family is joined in threshold order (circles); N, N-1 and MixOAMajor are diamonds. Strategies within 0.5 pp in coverage and OA share one label.
  - `class_pa_ua_heatmap_<Region>_<Set>_<Year>` (one landscape figure per region and validation set, PA | UA side by side, sized for one slide) and `class_pa_ua_heatmap_<Set>_all_regions_<Year>`: PA and UA per class and strategy in %. Cells resting on fewer than 30 samples are greyed: for PA the reference samples, for UA the samples mapped as the class (derived from PA, UA and the reference count). `–` means no reference samples.
  - `class_samples_heatmap_<Region>_<Year>` / `_all_regions_<Year>`: reference samples per class and strategy. The text is the count; the colour is the class's share of the strategy's samples. Counts below 30 are greyed.
  - `class_samples_bars_<Region>_<Year>` / `_all_regions_<Year>`: the same samples as stacked bars. Bar length = samples still labelled under the strategy, with the total `n` at the end. Class colours are as in `class_share_bars_*`. The x-axis is per panel because the validation sets differ in size.
  - Standalone: `python3 evaluation_aggregator/plot_molcopa_accuracy.py --in_dir "/path/to/evaluation_summary/MOLCOPA" [--out_dir ...]`
- **Usage**:
  ```bash
  python3 evaluation_aggregator/aggregate_molcopa_results.py \
    --input_dirs "/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Static_products_processing/MOLCOPA" \
                 "/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Historic_products_processing/MOLCOPA" \
    --out_dir "/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/evaluation_summary/MOLCOPA"
  ```

#### Automated Test Suite: `verify_molcopa_data_integrity.py`
Guarantees compiled MOLCOPA databases and HTML points coordinate lists are free of errors and discrepancies compared to raw reports.
- **Smart Defaults**: Dynamically checks if the external Volume `/Volumes/CCI HRLC/.../evaluation_summary/MOLCOPA` is mounted and uses it as the default folder.
- **Verification Coverage**:
  - Confirms compiled overall accuracy, Kappa, support size, and sample coverage match raw files.
  - Checks NoData pixel totals at each threshold.
  - Checks class pixels and areas against `nodata_analysis.csv`, and cross-checks them against the per-validation-set `threshold_class_areas.csv` reports where those exist.
  - Validates points coordinates and downsampling counts in the dashboard (asserting 0 points for products without validation data).
- **Usage**:
  ```bash
  python3 evaluation_aggregator/verify_molcopa_data_integrity.py \
    --input_dirs "/path/to/molcopa_processing_results"
  ```

#### Reference Strategy Selection, main method: `select_molcopa_strategy_mcda.py`
Pareto front + multi-criteria decision analysis (MCDA) on the two criteria **raster coverage** and **accuracy**, for choosing the MOLCOPA strategy that complements N; N is always kept.
- **Accuracy**: OA; macro-F1 as a cross-check.
- **Inputs**: the evaluation must be run with `--test-size 1`. The script reproduces the default 70 / 30 split of `evaluate_molcopa_threshold.py` on `samples_full_with_pred.geojson` (see `case_table` below) and needs these samples for the same-map test and the bootstrap.
- **Principle**: agreement with CCI is never used.
- **Candidates**: N is always kept, so it cannot be chosen. The candidates to complement it are the strategies that are on the Pareto front, are not N (nor the same map as N), and have more raster coverage than N. N still takes part in the Pareto screening and sets the range of the normalisation. The script stops with an error if a case has no candidate.
- **Workflow**: the standard MCDA steps (Belton & Stewart 2002; Malczewski & Rinner 2015). Open-access reference: Dodgson et al. (2009), *Multi-criteria analysis: a manual*, DCLG, Figure 5.1 ([PDF](https://assets.publishing.service.gov.uk/government/uploads/system/uploads/attachment_data/file/7612/1132618.pdf)).
- **Outputs**: every step writes a numbered CSV and a figure (PNG + SVG) in `<out_dir>/mcda/`. Steps that depend on the accuracy metric write the OA version without a suffix and the macro-F1 version with `_f1`. A case is one region × one validation set. `00_case_table_<case>.csv` and `00_case_samples_<case>.csv` hold the inputs of each case. Every strategy has the same colour in every figure (MixOAMajor (0.67) blue, Majority (0) orange, Majority (0.8) green, N dark grey).

| Step | What it does (reference) | Outputs in `mcda/` |
|---|---|---|
| 1 Decision matrix | strategies × criteria per case; strategies giving the same map are merged (same raster coverage within 0.1 pp **and** identical predictions on every validation sample) and inherit the results of the strategy they are merged into | `01_decision_matrix` |
| 2 Pareto screening | non-dominated strategies, and who dominates the others (Miettinen 1999) | `02_pareto` (one panel per case), `02_pareto_overlay` (all fronts on one plot, for slides) |
| 3 Normalisation | min–max over each case's front: 0 = worst, 1 = best on the front (Jahan & Edwards 2015); the front is taken from step 2 | `03_normalised` |
| 4 Weighting | the weight w on coverage is swept over [0, 1] in steps of 0.01 (accuracy weight 1 − w); the bootstrap uses steps of 0.05 | `04_weights.csv` |
| 5 Aggregation | SAW utility (Triantaphyllou 2000; Marler & Arora 2010; only the convex part of the front can win, Das & Dennis 1997) and TOPSIS (Hwang & Yoon 1981) per w and case; the winner at each w is the candidate with the highest utility | `05_utilities` (SAW), `05_utilities_topsis`, `05_iso_utility` (SAW iso-utility lines for w = 0.25 / 0.5 / 0.75 in the normalised plane) |
| 6 Ranking | ranks of the candidates at equal weights (w = 0.5), per case and for all regions; every region weighted equally, its weight shared by its validation sets; equal utilities share a rank. The figure is a rank table, SAW and TOPSIS | `06_ranking` |
| 7 Sensitivity | weight stability intervals (Mareschal 1988) and rank acceptability, the share of w at each rank, for all regions (SMAA, Lahdelma et al. 1998); the rank acceptability figure writes out the winning frequency (rank 1) and the top-3 acceptability | `07_weight_intervals.csv`, `07_rank_acceptability.csv`, `07_sensitivity` (both panels), `07_weight_stability`, `07_rank_acceptability` (one panel each, for slides) |
| 8 Robustness | global utility per w, leave-one-region-out (Roberts et al. 2017), bootstrap of the validation samples (Efron & Tibshirani 1993). The bootstrap draws the validation points of every case at random with replacement (n of n, not stratified, the same draw for all strategies, fixed seed), recomputes accuracy, front and utilities (all regions, SAW), and keeps coverage fixed; it also gives the 95 % percentile confidence interval of the validation accuracy of every strategy per case. Two figures: `08_robustness` (utility per w, winner per w for all regions and leave-one-region-out) and `08_bootstrap` (share of bootstrap replicates won per w, and the accuracy with its CI of every strategy, one small panel per case) | `08_global_utility.csv`, `08_robustness`, `08_bootstrap` (CSV + figure), `08_accuracy_ci.csv` |
| 9 Recommendation | winner of each decision rule (below), side by side, for all regions and each leave-one-region-out run | `09_rules` (all methods and accuracy metrics), `09_rules_saw`, `09_rules_saw_f1`, `09_rules_topsis`, `09_rules_topsis_f1` (one method and one accuracy metric each) |

- **Decision rules** (step 9):
  - **primary**: equal weights (w = 0.5), with the stability interval of the winner and, for SAW and all regions, the share of bootstrap replicates it wins;
  - widest weight range (SMAA rank-1): the candidate that wins the most weights;
  - widest weight range, except the two ends: the same without the winners at w = 0 and w = 1 ("no compromise" if no other candidate wins);
  - most often in the top 3 (SMAA): the candidate ranked in the top 3 at the most weights.

  The two ends of the front win the extreme weights by construction (w = 0: the most accurate candidate; w = 1: the most coverage), so the plain "widest range" rule favours them. Read it together with the other rules.
- **Consistency**:
  - the front of every case is computed by one function (`pareto_front`, shared with the knee script) and the winners once, in step 5; the later steps reuse them;
  - ties go to N first, then the order of the strategies (`ordered_thresholds`); ranks share ties;
  - the bootstrap recomputes the front and the normalisation in each replicate, because they depend on the accuracies.
- **Usage**: `python evaluation_aggregator/select_molcopa_strategy_mcda.py --input_dirs ... --out_dir ... [--label_col ...] [--n_bootstrap 1000]`

#### Reference Strategy Selection, knee rule (separate method): `select_molcopa_strategy.py`
Chooses the MOLCOPA strategy that complements N with the knee rule, as a separate method. The MCDA script above does not use the knee; it only reuses this script's input functions (`find_cases`, `case_table`, `pareto_front`, `resample_metric`). N is always kept: it is the most accurate strategy, but its coverage is too small.
- **Principles**:
  - The choice uses **only MOLCOPA's own accuracy against the point samples, its raster coverage and its class composition**. It never uses the agreement with CCI, which would be circular.
  - The strategy is chosen on the **validation** split; MOLCOPA accuracy is reported on the **test** split.
  - Where the evaluation was run without a split (`--test-size 1`: only `test` rows in `threshold_metrics.csv`), the script reproduces the default split of `evaluate_molcopa_threshold.py` on `samples_full_with_pred.geojson`: stratified 70 / 30, `random_state` 42. A class with a single sample makes the split random.
  - Before the split, the OA over all samples must equal the `test` rows. This check also finds the reference label column, e.g. `molca_code` for SRSVal and `molca_class` for Trento.
- **Rule** (no accuracy threshold needed), per case (region × validation set, `--year`, default 2019):
  1. Strategies giving the same map are merged: same raster coverage within 0.1 pp, same validation OA and sample count. Examples: Majority (0.67) = Majority (0.7); Majority (0.9) = N.
  2. Dominated strategies are dropped: another one has at least the same coverage and OA, and is better in one of them.
  3. The **knee** is the **non-dominated strategy farthest above the line from N to Majority (0) in the coverage–OA plane**: the maximum distance to the chord between the two extreme strategies (Das 1999), the core of Kneedle (Satopää et al. 2011). Cases where no strategy lies above the line have no knee. The script warns when N or Majority (0) is not at an end of the front: N uses M=2 and the Majority family M=3, so N can fall off the front.
  4. M\* is the strategy that is the knee in most cases. A tie goes to the larger mean coverage.
  5. Robustness: the validation samples (`val_with_pred_thr_*.geojson`) are bootstrapped and steps 2–4 are redone, giving the share of replicates that choose each strategy. Before resampling, the sample files must reproduce the OA in `threshold_metrics.csv`. Cases whose files do not reproduce it, or that have no files, keep their knee.
- **Cross-check with macro-F1** (columns and figures with the suffix `_f1`): steps 2–5 are repeated with macro-F1 instead of OA. Macro-F1 is the mean F1 over the case's classes that have at least 20 validation samples under Majority (0), each class weighted equally; for a given strategy, a class counts only while it still has reference samples. This tests whether the OA choice is carried by the dominant classes.
- **Diagnostics** (they do not decide):
  - `class_tvd_to_base`: how far the class shares of the mapped area are from those of Majority (0);
  - the lowest MOLCOPA UA among the main classes (≥ 5% of the Majority (0) area). It is flagged when the class has fewer than 20 reference samples.
- **External results**: `--extra_metrics` adds cases from tables such as `results/MOLCOPA/extra_metrics/Philippines_2019.tsv`. They are flagged with `*` because their sample split is unknown, and `knee_wins_internal_cases` leaves them out.
- **Outputs**:
  - `strategy_selection_cases.csv`: one row per case × strategy;
  - `strategy_selection_summary.csv`: knee wins, bootstrap share and the chosen strategy;
  - `strategy_selection_curves`: accuracy–coverage per case, with the knee circled;
  - `strategy_selection_votes`;
  - `strategy_selection_curves_f1` and `strategy_selection_votes_f1`: the macro-F1 cross-check.
  - Figures are written as PNG + SVG.
- **Usage**:
  ```bash
  python evaluation_aggregator/select_molcopa_strategy.py \
    --input_dirs "/path/to/Static_products_processing/MOLCOPA" \
    --out_dir "/path/to/evaluation_summary/MOLCOPA/strategy_selection" \
    [--extra_metrics results/MOLCOPA/extra_metrics/*.tsv] [--label_col <sample label column>] [--n_bootstrap 1000]
  ```

---

### C. Unified Entrypoint Dashboard (`index.html`)

A master index page serving as the unified entrance portal for both grid-based and threshold-based evaluation pipelines, styled with a premium light-themed glassmorphism card interface.

- **Location**: `/path/to/evaluation_summary/index.html`
- **Features**:
  - **Dual-Portal Gateways**: Direct launcher links for `MOLCA/evaluation_dashboard.html` and `MOLCOPA/molcopa_dashboard.html`.
  - **Direct Dataset Downloads**: One-click download endpoints for all compiled CSV databases across both pipelines.

---

### D. MOLCOPA / MOLCA Input Analysis (no Sentinel-2): `analyze_molcx_inputs.py`
Consistency checks, labels and NoData, and votes of the MOLCOPA and MOLCA rasters. These are sections 1–3 of the MRF input analysis; the spectral sections need Sentinel-2 and are not included. Results are per product × region × year and per product × all regions × year: regions are pooled within a year, and years are never pooled.
- **Inputs** (`--input_dirs`): `{Static,Historic}_products_processing/{MOLCOPA,MOLCA}`, scanned for `<Region>_<Year>_UTM/Tiffs`. The product and the processing are read from the path.
  - MOLCOPA: `MOLCOPA_<tid>.tif` (v_ik), `MOLCOPA_<tid>_mcm_count.tif` (m_i), `MOLCOPA_<tid>_label_<strategy>.tif`.
  - MOLCA: `MOLCA_<tid>_F.tif` (label only).
- **Stages** (`--stage`, default `all`):
  - `tiles`: one npz of statistics per tile in `<out_dir>/tiles/<product>/<Region>_<Year>/<tid>.npz`. Tiles run in parallel (`--workers`), and the rasters are read in row blocks. A tile whose npz exists is skipped, so an interrupted run can be resubmitted. `--regions`, `--years`, `--tiles` and `--max_tiles_per_dataset` restrict the run (for local tests).
  - `aggregate`: sums the npz files and writes the CSVs and figures.
- **Definitions**:
  - Anchors are the pixels where `label_N` has a value.
  - NoData types are mutually exclusive, and anchors plus the types make up all pixels:
    - `no_map`: m = 0;
    - `all_removed`: m > 0 and S = 0;
    - `single_map`: m = 1;
    - `one_class_left`: m ≥ 2, votes for one class, S < 1;
    - `disagree`: votes for two or more classes.
  - MOLCA has a single `nodata` type.
- **Rule checks** (MOLCOPA; all rates should be 1):
  - c = m·v is an integer;
  - each label band has a value exactly where its strategy rule holds. The rule is that of `get_label_class` in integer votes, with M and T parsed from the strategy name;
  - each label is the most voted class, with ties broken by band order;
  - `label_N` equals the static MOLCA tile of the same region and year.
- **CSV outputs**: `tile_summary.csv` (one row per tile), `rule_checks.csv`, `nodata_composition.csv`, `class_counts.csv`, `votes_hist.csv`, `margin_hist.csv` (top − second votes on NoData with votes), `margin_by_votes.csv`, `vote_patterns.csv` (top 50 vote vectors on NoData), `patch_size_hist.csv` (4-connected NoData patches, pixel-weighted, cut at tile borders), `distance_hist.csv`, `distance_summary.csv` (distance of NoData pixels to the nearest anchor in metres, per NoData type).
- **Figures** (`figures/`, PNG + SVG, plotted values in `figures/data/`). Each is `<name>_<Product>_<Region>_<Year>` and `<name>_<Product>_all_regions_<Year>` (one panel per region plus the pooled one):
  - `nodata_composition`: per region, the pooled bar and then one bar per tile;
  - `class_anchor_vs_majority_on_nodata`;
  - `total_votes`, `vote_margin`, `margin_by_votes`, `vote_patterns`: MOLCOPA only;
  - `nodata_patch_size`, `distance_to_anchor`;
  - `example_tiles`: thumbnails of the tile with the median NoData ratio and the tile with the most NoData;
  - `rule_checks_MOLCOPA_all_regions_<Year>`.
  - Across the years: `nodata_composition_overview_<Product>` and `nodata_ratio_tiles_<Product>`.
- **Notebook**: [`validators/notebooks/molcx_input_analysis.ipynb`](../notebooks/molcx_input_analysis.ipynb) reads these outputs. Set `OUT_DIR`, `PRODUCT` and `YEAR` in the parameter cell. It has Chinese explanations; for each section it shows all regions first, then each region.
- **Self test**: `python3 evaluation_aggregator/analyze_molcx_inputs.py --self_test` builds synthetic tiles with `get_label_class` from `molcx/molcopa.py` and checks the following against brute-force counts:
  - all rule checks are 1;
  - anchors plus the NoData types equal the pixels;
  - the vote patterns and the histogram totals match;
  - the regions sum to all regions.
- **CINECA**: `sbatch evaluation_aggregator/analyze_molcx_inputs.slurm` (`WORKERS=16` by default; a 10 m tile needs about 6 GB per worker).
- **Usage**:
  ```bash
  python3 evaluation_aggregator/analyze_molcx_inputs.py \
    --input_dirs "/path/to/Static_products_processing/MOLCOPA" "/path/to/Historic_products_processing/MOLCOPA" \
                 "/path/to/Static_products_processing/MOLCA" "/path/to/Historic_products_processing/MOLCA" \
    --out_dir "/path/to/evaluation_summary/molcx_input_analysis" --workers 16 [--max_tiles_per_dataset 2]
  ```
