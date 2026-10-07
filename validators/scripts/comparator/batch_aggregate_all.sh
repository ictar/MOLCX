#!/bin/bash
# Usage: ./batch_aggregate_all.sh [MOLCOPA|MOLCA]   (default: MOLCOPA)
#        PYTHON=/path/to/python ./batch_aggregate_all.sh MOLCA   (python with pandas; default: python3)
#        PROCESSING_ROOT=/other/MOLCX_processing ./batch_aggregate_all.sh MOLCA   (default: the CCI HRLC volume)

# Configuration
PRODUCT="${1:-MOLCOPA}"
PYTHON="${PYTHON:-python3}"
PROCESSING_ROOT="${PROCESSING_ROOT:-/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing}"

case "$PRODUCT" in
    MOLCOPA) REFERENCE_STRATEGY="N" ;;      # strategy used as reference in the pack's Excel report
    MOLCA)   REFERENCE_STRATEGY="MOLCA" ;;  # MOLCA has one comparison (compare_molca_esa_cci_ph2)
    *) echo ">> [ERROR] Unknown product '$PRODUCT' (expected MOLCOPA or MOLCA)."; exit 1 ;;
esac

BASE_SCAN_DIRS=(
    "$PROCESSING_ROOT/Historic_products_processing/$PRODUCT"
    "$PROCESSING_ROOT/Static_products_processing/$PRODUCT"
)
# Where cross-region summaries are written (per region/year aggregated_results stay in place)
OUTPUT_ROOT="$PROCESSING_ROOT/comparison_summary/$PRODUCT/benchmark_tiles"
SUPER_OUT_DIR="$OUTPUT_ROOT/super_aggregated_results"

PYTHON_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/aggregate_benchmark_results.py"
SUPER_PYTHON_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/super_aggregate_results.py"
RANK_PYTHON_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/plot_strategy_ranking.py"
PACK_PYTHON_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/build_cci_benchmark_pack.py"
BENCH_PLOT_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/plot_cci_benchmark.py"
if [ "$PRODUCT" = "MOLCA" ]; then
    # years on the axis instead of strategies
    BENCH_PLOT_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/plot_molca_cci_benchmark.py"
fi
VERIFY_PACK_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/verify_cci_benchmark_pack.py"
LEGEND_CSV="/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCA_legend.csv"
CORR_PYTHON_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/plot_lc_metric_correlations.py"


echo "=========================================================="
echo "   MOLCX Batch Results Aggregation Tool ($PRODUCT)"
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
            "$PYTHON" "$PYTHON_SCRIPT" --input_dir "$TARGET_INPUT" --verify
        else
            echo ">> [SKIPPED] No 'benchmark_tiles' folder found inside."
        fi
    done
done

echo ""
echo ">> [RUNNING] Super-aggregating results across all regions and years..."
# Pass all scan directories to the super aggregator
"$PYTHON" "$SUPER_PYTHON_SCRIPT" --base_dirs "${BASE_SCAN_DIRS[@]}" --output_dir "$SUPER_OUT_DIR"

echo ""
echo ">> [RUNNING] Plotting strategy ranking (accuracy vs. coverage) summary..."
SUMMARY_XLSX="$SUPER_OUT_DIR/summary_global_performance.xlsx"
if [ "$PRODUCT" != "MOLCOPA" ]; then
    echo ">> [SKIPPED] Strategy ranking is for MOLCOPA strategies only."
elif [ -f "$SUMMARY_XLSX" ]; then
    "$PYTHON" "$RANK_PYTHON_SCRIPT" --summary_xlsx "$SUMMARY_XLSX"
else
    echo ">> [SKIPPED] $SUMMARY_XLSX not found."
fi

echo ""
echo ">> [RUNNING] Building pooled CCI HRLC benchmarking data pack..."
"$PYTHON" "$PACK_PYTHON_SCRIPT" --base_dirs "${BASE_SCAN_DIRS[@]}" \
    --legend "$LEGEND_CSV" --map_name "$PRODUCT" --reference_strategy "$REFERENCE_STRATEGY" \
    --out_dir "$SUPER_OUT_DIR/cci_benchmark_pack"

echo ""
echo ">> [RUNNING] Verifying the benchmarking pack against the raw comparator.py outputs..."
if "$PYTHON" "$VERIFY_PACK_SCRIPT" --base_dirs "${BASE_SCAN_DIRS[@]}" --map_name "$PRODUCT" \
    --pack_dir "$SUPER_OUT_DIR/cci_benchmark_pack" --summary_dir "$SUPER_OUT_DIR/summary_by_region"; then
    echo ""
    echo ">> [RUNNING] Plotting CCI HRLC benchmarking figures..."
    "$PYTHON" "$BENCH_PLOT_SCRIPT" --pack_dir "$SUPER_OUT_DIR/cci_benchmark_pack"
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
        "$PYTHON" "$CORR_PYTHON_SCRIPT" --input_dir "$scan_dir" \
            --output_dir "$SUPER_OUT_DIR/lc_correlation/$label/lc_indice_correlation_plots"
    fi
done

echo ""
echo "=========================================================="
echo "   Batch Processing Finished!"
echo "=========================================================="
