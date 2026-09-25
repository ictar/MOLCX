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
PYTHON_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/aggregate_benchmark_results.py"
SUPER_PYTHON_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/super_aggregate_results.py"
CORR_PYTHON_SCRIPT="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX/validators/scripts/comparator/plot_lc_metric_correlations.py"


echo "=========================================================="
echo "   MOLCX Batch Results Aggregation Tool"
echo "=========================================================="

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
python3 "$SUPER_PYTHON_SCRIPT" --base_dirs "${BASE_SCAN_DIRS[@]}"

echo ""
echo ">> [RUNNING] Plotting Land Cover metric correlations..."
for scan_dir in "${BASE_SCAN_DIRS[@]}"; do
    if [ -d "$scan_dir" ]; then
        echo ">> Generating correlation plots for $scan_dir..."
        python3 "$CORR_PYTHON_SCRIPT" --input_dir "$scan_dir"
    fi
done

echo ""
echo "=========================================================="
echo "   Batch Processing Finished!"
echo "=========================================================="
