#!/bin/bash

# Configuration
BASE_SCAN_DIRS=(
    #"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing"
    # benchmarking only
    #"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Cycle1_processing/MOLCA"
    # MOLCOPA
    "/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Historic_products_processing/MOLCOPA"
    "/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Static_products_processing/MOLCOPA"
    # Add other paths here, for example your 2019 data path:
    # "/Volumes/Path/to/2019_Data"
)
# Where cross-region summaries are written (per region/year aggregated_results stay in place)
OUTPUT_ROOT="/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/comparison_summary/MOLCOPA/benchmark_tiles"
SUPER_OUT_DIR="$OUTPUT_ROOT/super_aggregated_results"

PYTHON_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/aggregate_benchmark_results.py"
SUPER_PYTHON_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/super_aggregate_results.py"
RANK_PYTHON_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/plot_strategy_ranking.py"
PACK_PYTHON_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/build_cci_benchmark_pack.py"
BENCH_PLOT_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/plot_cci_benchmark.py"
VERIFY_PACK_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/verify_cci_benchmark_pack.py"
LEGEND_CSV="/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCA_legend.csv"
REFERENCE_STRATEGY="N"
CORR_PYTHON_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/plot_lc_metric_correlations.py"


echo "=========================================================="
echo "   MOLCX Batch Results Aggregation Tool"
echo "=========================================================="

if [ -z "$OUTPUT_ROOT" ]; then
    echo ">> [ERROR] OUTPUT_ROOT is not set. Edit it at the top of this script."
    exit 1
fi
mkdir -p "$SUPER_OUT_DIR" || exit 1
echo "Cross-region summaries will be written to: $SUPER_OUT_DIR"

for scan_dir in "${BASE_SCAN_DIRS[@]}"; do
    echo "Scanning in: $scan_dir"

    # Find all 'Comparison' directories under paths ending in '_UTM'
    find "$scan_dir" -type d -path "*_UTM/Comparison" | while read -r comp_dir; do
        echo ""
        echo ">> [FOUND] $comp_dir"
        
        # We expect results to be inside 'benchmark_tiles'
        TARGET_INPUT="$comp_dir/benchmark_tiles"
        
        if [ -d "$TARGET_INPUT" ]; then
            echo ">> [RUNNING] Aggregating results for $(basename "$(dirname "$comp_dir")")..."
            python3 "$PYTHON_SCRIPT" --input_dir "$TARGET_INPUT" --verify
        else
            echo ">> [SKIPPED] No 'benchmark_tiles' folder found inside."
        fi
    done
done

echo ""
echo ">> [RUNNING] Super-aggregating results across all regions and years..."
# Pass all scan directories to the super aggregator
python3 "$SUPER_PYTHON_SCRIPT" --base_dirs "${BASE_SCAN_DIRS[@]}" --output_dir "$SUPER_OUT_DIR"

echo ""
echo ">> [RUNNING] Plotting strategy ranking (accuracy vs. coverage) summary..."
SUMMARY_XLSX="$SUPER_OUT_DIR/summary_global_performance.xlsx"
if [ -f "$SUMMARY_XLSX" ]; then
    python3 "$RANK_PYTHON_SCRIPT" --summary_xlsx "$SUMMARY_XLSX"
else
    echo ">> [SKIPPED] $SUMMARY_XLSX not found."
fi

echo ""
echo ">> [RUNNING] Building pooled CCI HRLC benchmarking data pack..."
python3 "$PACK_PYTHON_SCRIPT" --base_dirs "${BASE_SCAN_DIRS[@]}" \
    --legend "$LEGEND_CSV" --reference_strategy "$REFERENCE_STRATEGY" \
    --out_dir "$SUPER_OUT_DIR/cci_benchmark_pack"

echo ""
echo ">> [RUNNING] Verifying the benchmarking pack against the raw comparator.py outputs..."
if python3 "$VERIFY_PACK_SCRIPT" --base_dirs "${BASE_SCAN_DIRS[@]}" \
    --pack_dir "$SUPER_OUT_DIR/cci_benchmark_pack" --summary_dir "$SUPER_OUT_DIR/summary_by_region"; then
    echo ""
    echo ">> [RUNNING] Plotting CCI HRLC benchmarking figures..."
    python3 "$BENCH_PLOT_SCRIPT" --pack_dir "$SUPER_OUT_DIR/cci_benchmark_pack"
else
    echo ">> [ERROR] Pack verification failed; CCI benchmarking figures are NOT generated. See the FAIL lines above."
fi

echo ""
echo ">> [RUNNING] Plotting Land Cover metric correlations..."
for scan_dir in "${BASE_SCAN_DIRS[@]}"; do
    if [ -d "$scan_dir" ]; then
        # One subfolder per scan dir (e.g. Historic_products_processing_MOLCOPA): the script also
        # writes lc_indice_correlation.csv one level above --output_dir, so they must not share it.
        label="$(basename "$(dirname "$scan_dir")")_$(basename "$scan_dir")"
        echo ">> Generating correlation plots for $scan_dir..."
        python3 "$CORR_PYTHON_SCRIPT" --input_dir "$scan_dir" \
            --output_dir "$SUPER_OUT_DIR/lc_correlation/$label/lc_indice_correlation_plots"
    fi
done

echo ""
echo "=========================================================="
echo "   Batch Processing Finished!"
echo "=========================================================="
