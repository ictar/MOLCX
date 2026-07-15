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
> Use `batch_compare_molca_ph1_esa_cci_benchmarking.py` if you want to benchmark the phase 1 ESA CCI
Automates the comparison process across multiple regions (Amazon, Siberia, Africa) and years.
- **Environment Toggle**: Use `export IS_BENCHMARKING=True` to switch the source data to `Cycle1_processing`.
- **Filtering**: Supports skipping specific regions or years via script variables.
- **Usage**:
  ```bash
  python3 comparator/batch_compare_molca_ph2_esa_cci_benchmarking.py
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
- **Inputs**: Scans for the output of `aggregate_benchmark_results.py` (`compiled_*.csv` files).
- **Outputs**:
  - `summary_region_*.xlsx`: Performance breakdown for each region.
  - `summary_year_*.xlsx`: Performance breakdown for each production year.
  - `summary_global_performance.xlsx`: The master report with global trends and static performance metrics.
- **Usage**:
  ```bash
  python3 comparator/super_aggregate_results.py --base_dirs "/path/to/region1" "/path/to/region2" --output_dir "./global_reports"
  ```

#### Land Cover Correlation Analysis: `plot_lc_metric_correlations.py`
Analyzes the relationship between Land Cover class occupancy (how much of a tile is covered by a class) and the resulting accuracy metrics (OA, Kappa, etc.).
- **Visuals**: Generates multi-panel scatter plots (PNG) and interactive matrices (HTML) showing correlations across regions and years.
- **Usage**:
  ```bash
  python3 comparator/plot_lc_metric_correlations.py --input_dir "/path/to/results" --group "compare_molca_esa_cci_ph2"
  ```

#### 🌻 Batch Script: `batch_aggregate_all.sh`
Automatically scans the repository for `Comparison` folders and runs the **aggregator, super-aggregator, and land cover correlation analysis**.
- **Usage**:
  ```bash
  ./comparator/batch_aggregate_all.sh
  ```

---

### Step 3: Interactive Visualization

Generates web-based maps for spatial inspection of performance metrics.

#### Core Tool: `generate_folium_map.py`
Creates an interactive Folium HTML map.
- **Popups**: Features embedded line charts (PA, UA, F1) and metrics tables for each MGRS tile.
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
  python3 comparator/super_aggregate_maps.py --base_dir "/path/to/scan" --output "master_dashboard.html"
  ```

#### 🌻 Batch Script: `batch_generate_maps.sh`
Recursively generates maps for all detected regions, automatically detecting the Sentinel-2 year from folder names.
- **Dashboard**: Now automatically triggers `super_aggregate_maps.py` at the end to create a master dashboard (`super_benchmark_dashboard.html`) in the root scan directory.
- **Usage**:
  ```bash
  ./comparator/batch_generate_maps.sh
  ```

---

### Step 4: GIS Data Export

Exports results to standard GIS formats for professional cartography and advanced spatial analysis.

#### Core Tool: `export_benchmark_to_gpkg.py`
Converts results to GeoPackage (`.gpkg`) format.
- **Layers**: Includes both "Long" (for QGIS Atlas) and "Wide" (for side-by-side comparison) attribute tables.
- **Usage**:
  ```bash
  python3 comparator/export_benchmark_to_gpkg.py --input_dir "/path/to/benchmark_tiles"
  ```

#### 🌻 Batch Script: `batch_export_gpkg.sh`
Automates the export process for all benchmarking regions in the repository.
- **Usage**:
  ```bash
  ./comparator/batch_export_gpkg.sh
  ```

---

## Location: `evaluation_aggregator/`

All scripts described in this section are located in the `evaluation_aggregator/` subdirectory.

---

### A. MOLCA: Grid-Based Classification Pipeline

This pipeline compiles raw point-wise validation records, MGRS grid cell vector geometries, and landscape ecology indices across historic datasets.

#### Core Tool: `aggregate_molca_results.py`
Processes inputs recursively, joining point validation metrics (OA, Kappa, F1) with vector shapes (`tile_stats.gpkg`) and raster statistics (SHDI, valid ratios).
- **Databases**:
  - `compiled_evaluation_tiles.csv`: Consolidates stats and geometry details for all parsed tiles.
  - `compiled_evaluation_overall.csv`: Master file for regional temporal trends and total area coverage.
- **Static Plots**:
  - `temporal_trend_{region}_{class}.png`: Compares OA/Kappa over time against individual land cover class ratios.
  - `temporal_trend_{region}_Valid_Ratio.png`: Displays validation metrics alongside the overall valid data ratio (e.g., cloud-free density) per region.
  - `class_f1_vs_class_ratio.png`: Dynamic scatter comparing classification accuracy with land cover presence.
- **Interactive Web Dashboard (`evaluation_dashboard.html`)**:
  - Fully responsive layout featuring a **draggable vertical splitter divider** between Leaflet map and Sidebar.
  - Built-in **z-index isolated widescreen modal zoom views** for statistical charts.
  - Real-time **metric toggles and synchronization** (F1-score, PA, UA, or OA vs. occupancy ratio).
- **Usage**:
  ```bash
  python3 evaluation_aggregator/aggregate_molca_results.py \
    --input_dirs "/path/to/processing_results" \
    --out_dir "/path/to/evaluation_summary/MOLCA"
  ```

#### Automated Test Suite: `verify_molca_data_integrity.py`
Provides unit and integration verification testing to guarantee compiled outputs mirror raw input tables 100%.
- **Smart Defaults**: Dynamically checks if the external Volume `/Volumes/CCI HRLC/.../evaluation_summary/MOLCA` is mounted and uses it as the default folder.
- **Verification Coverage**:
  - Matches regional summaries against raw confusion files (gracefully handling years without validation records).
  - Performs direct mathematical matrix checks on a random subset of tiles.
  - Validates overall grid cell geometry coverage and counts.
- **Usage**:
  ```bash
  python3 evaluation_aggregator/verify_molca_data_integrity.py \
    --input_dirs "/path/to/processing_results"
  ```

---

### B. MOLCOPA: Threshold-Based Confidence Pipeline

This pipeline aggregates evaluation runs that use varying confidence/probability threshold settings (e.g., `N`, `N-1`, `Majority` thresholds), analyzing the operational trade-off between classification accuracy and spatial coverage.

#### Core Tool: `aggregate_molcopa_results.py`
Scans output reports recursively across validation sets (e.g., `SRSVal`, `Trento`) and collects threshold metrics and NoData/masked pixel ratios.
- **Databases**:
  - `compiled_molcopa_overall.csv`: Compiled metrics (supports, coverage, OA, Kappa, class F1/PA/UA) across thresholds.
  - `compiled_molcopa_class_areas.csv`: Land cover class pixel counts and area sizes (ha) under thresholds.
  - `compiled_molcopa_nodata_summary.csv`: Region-level valid and masked pixel ratios per threshold.
- **Interactive Web Dashboard (`molcopa_dashboard.html`)**:
  - **Threshold Slider Simulation**: Allows users to drag a slider to simulate the effect of threshold choices on spatial coverage and classification correctness.
  - **Dual-Layer Leaflet Map**: 
    - *Points View*: Validation scatter markers (downsampled to 10,000 max points with Canvas renderer) colored dynamically by correctness: 🟢 Correct, 🔴 Incorrect, ⚪ Masked (NoData).
    - *Grids View*: MGRS grid boundaries colored dynamically by their local NoData ratio (light to dark red) under the active threshold. (Automatically defaults to Grids View and disables Points View if point validation data is absent).
  - **Trade-off Curves**: Dual-axis line charts showing overall accuracy vs. coverage curves and total NoData ratio trend lines.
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
  - Confirms compiled overall accuracy, Kappa, support size, and coverage match raw files.
  - Checks NoData pixel totals and class area sizes at each threshold.
  - Validates points coordinates and downsampling counts in the dashboard (asserting 0 points for products without validation data).
- **Usage**:
  ```bash
  python3 evaluation_aggregator/verify_molcopa_data_integrity.py \
    --input_dirs "/path/to/molcopa_processing_results"
  ```

---

### C. Unified Entrypoint Dashboard (`index.html`)

A master index page serving as the unified entrance portal for both grid-based and threshold-based evaluation pipelines, styled with a premium light-themed glassmorphism card interface.

- **Location**: `/path/to/evaluation_summary/index.html`
- **Features**:
  - **Dual-Portal Gateways**: Direct launcher links for `MOLCA/evaluation_dashboard.html` and `MOLCOPA/molcopa_dashboard.html`.
  - **Direct Dataset Downloads**: One-click download endpoints for all compiled CSV databases across both pipelines.
