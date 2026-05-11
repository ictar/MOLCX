# Validators Scripts

This directory contains various executable scripts for validating, comparing, and benchmarking Land Use/Land Cover (LULC) maps. The workflow is organized into four main steps: Comparison, Aggregation, Interactive Visualization, and GIS Export.

## Table of Contents
- [Step 1: Benchmarking & Comparison](#step-1-benchmarking--comparison)
- [Step 2: Results Aggregation](#step-2-results-aggregation)
- [Step 3: Interactive Visualization](#step-3-interactive-visualization)
- [Step 4: GIS Data Export](#step-4-gis-data-export)

---

## Location: `comparator/`

All scripts described below are located in the `comparator/` subdirectory.

### Step 1: Benchmarking & Comparison

This step involves pixel-by-pixel comparison between different LULC products (e.g., MOLCA vs. ESA CCI) to generate raw metrics per tile.

#### Core Tool: `comparator.py`
The base engine for comparing two sets of rasters.
- Generates confusion matrices, IoU scores, and detailed classification reports for individual tiles.
- Supports legend reclassification via rule files.

#### Batch Tool: `batch_compare_molca_ph2_esa_cci_benchmarking.py`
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

#### Batch Script: `batch_aggregate_all.sh`
Automatically scans the repository for `Comparison` folders and runs the aggregator.
- **Usage**:
  ```bash
  cd comparator/
  ./batch_aggregate_all.sh
  ```
  
> In `batch_aggregate_all.sh`, global super-aggregation is also executed.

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

#### Batch Script: `batch_generate_maps.sh`
Recursively generates maps for all detected regions, automatically detecting the Sentinel-2 year from folder names.
- **Dashboard**: Now automatically triggers `super_aggregate_maps.py` at the end to create a master dashboard (`super_benchmark_dashboard.html`) in the root scan directory.
- **Usage**:
  ```bash
  ./comparator/batch_generate_maps.sh
  ```

#### Global Map Dashboard: `super_aggregate_maps.py`
Aggregates multiple regional Folium maps into a single, unified interactive dashboard with a sidebar menu.
- **Features**: Live search by region/year, zero-latency switching via `srcdoc`, and a premium dark-mode interface.
- **Usage**:
  ```bash
  python3 comparator/super_aggregate_maps.py --base_dir "/path/to/scan" --output "master_dashboard.html"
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

#### Batch Script: `batch_export_gpkg.sh`
Automates the export process for all benchmarking regions in the repository.
- **Usage**:
  ```bash
  ./comparator/batch_export_gpkg.sh
  ```
