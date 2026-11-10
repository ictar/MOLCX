#!/bin/bash
# Usage: ./batch_generate_maps.sh
#   COMPARISON_SET=cci_ph2_cycle2 ./batch_generate_maps.sh      sub-folder of <Region>_<Year>_UTM/Comparison/ (default: benchmark_tiles)
#   PRODUCTS="MOLCA MOLCOPA" ./batch_generate_maps.sh            products to scan (default: MOLCOPA)
#   PROCESSING_ROOT=/other/MOLCX_processing ./batch_generate_maps.sh   (default: the CCI HRLC volume)
#   OUTPUT_DASHBOARD=/path/to/dashboard.html ./batch_generate_maps.sh
#     (default: $PROCESSING_ROOT/comparison_summary/<PRODUCTS>/<COMPARISON_SET>/super_dashboard.html)
#   PYTHON=/path/to/python ./batch_generate_maps.sh              (default: python3)

# Configuration
COMPARISON_SET="${COMPARISON_SET:-benchmark_tiles}"
PRODUCTS="${PRODUCTS:-MOLCOPA}"
PROCESSING_ROOT="${PROCESSING_ROOT:-/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing}"
PYTHON="${PYTHON:-python3}"

# Base directories to scan for comparison results
BASE_SCAN_DIRS=()
for product in $PRODUCTS; do
    BASE_SCAN_DIRS+=("$PROCESSING_ROOT/Historic_products_processing/$product" "$PROCESSING_ROOT/Static_products_processing/$product")
done

# Use absolute path to the generator script
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_SCRIPT="$SCRIPT_DIR/generate_folium_map.py"
AGGREGATOR_SCRIPT="$SCRIPT_DIR/super_aggregate_maps.py"
PRODUCT_NAME="${PRODUCTS// /_}"
OUTPUT_DASHBOARD="${OUTPUT_DASHBOARD:-$PROCESSING_ROOT/comparison_summary/$PRODUCT_NAME/$COMPARISON_SET/super_dashboard.html}"

echo "=========================================================="
echo "   MOLCX Batch Comparison Map Generation Tool ($PRODUCTS, $COMPARISON_SET)"
echo "=========================================================="

# Find all 'Comparison/<COMPARISON_SET>' directories under paths ending in '_UTM'
for BASE_SCAN_DIR in "${BASE_SCAN_DIRS[@]}"; do
    if [ ! -d "$BASE_SCAN_DIR" ]; then
        echo ">> [SKIPPED] $BASE_SCAN_DIR does not exist."
        continue
    fi
    echo "Scanning in: $BASE_SCAN_DIR"
    find "$BASE_SCAN_DIR" -type d -path "*_UTM/Comparison/$COMPARISON_SET" | while read -r target_dir; do
        echo ""
        echo "----------------------------------------------------------"
        echo ">> [TARGET] $target_dir"

        # Try to extract year from parent-parent directory name (e.g. Africa_2019_UTM)
        # target_dir is .../Africa_2019_UTM/Comparison/<COMPARISON_SET>
        # parent_path is .../Africa_2019_UTM
        parent_path=$(dirname "$(dirname "$target_dir")")
        parent_dir_name=$(basename "$parent_path")

        # Default year is 2019
        year=2019
        # Simple regex to find a 4-digit year in the folder name
        if [[ $parent_dir_name =~ ([0-9]{4}) ]]; then
            year="${BASH_REMATCH[1]}"
            echo ">> [AUTO] Detected Year: $year"
        else
            echo ">> [INFO] No year detected in folder name, using default: $year"
        fi

        echo ">> [PROCESS] Generating map for: $parent_dir_name"

        # Execute the map generator (writes <target_dir>/aggregated_results/benchmark_map.html)
        if "$PYTHON" "$PYTHON_SCRIPT" --input_dir "$target_dir" --year "$year"; then
            echo ">> [SUCCESS] Map generated for $parent_dir_name"
        else
            echo ">> [ERROR] Failed to generate map for $parent_dir_name"
        fi
    done
done

echo ""
echo "=========================================================="
echo "   Aggregating all maps into a single Dashboard..."
echo "=========================================================="

# only the maps of this comparison set, so other sets (e.g. benchmark_tiles) are not mixed in
"$PYTHON" "$AGGREGATOR_SCRIPT" --base_dirs "${BASE_SCAN_DIRS[@]}" --comparison_set "$COMPARISON_SET" --output "$OUTPUT_DASHBOARD"

echo ""
echo "=========================================================="
echo "   Batch Map Generation & Aggregation Finished!"
echo "=========================================================="
