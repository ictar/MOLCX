#!/bin/bash

# Configuration
# Base directory to scan for comparison results
BASE_SCAN_DIRS=(
    # MOLCA + Cycle 1
    #"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Cycle1_processing/MOLCA"
    # MOLCOPA
    "/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Historic_products_processing/MOLCOPA"
    "/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/Static_products_processing/MOLCOPA"
)

# Use absolute path to the generator script
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_SCRIPT="$SCRIPT_DIR/generate_folium_map.py"
AGGREGATOR_SCRIPT="$SCRIPT_DIR/super_aggregate_maps.py"
# Override with: OUTPUT_DASHBOARD=/path/to/dashboard.html bash batch_generate_maps.sh
OUTPUT_DASHBOARD="/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/comparison_summary/MOLCOPA/super_benchmark_dashboard.html"

echo "=========================================================="
echo "   MOLCX Batch Benchmark Map Generation Tool"
echo "=========================================================="
echo "Scanning in: $BASE_SCAN_DIRS"

# Find all 'Comparison/benchmark_tiles' directories under paths ending in '_UTM'
for BASE_SCAN_DIR in "${BASE_SCAN_DIRS[@]}"; do
    echo "Scanning in: $BASE_SCAN_DIR"
    find "$BASE_SCAN_DIR" -type d -path "*_UTM/Comparison/benchmark_tiles" | while read -r target_dir; do
        echo ""
        echo "----------------------------------------------------------"
        echo ">> [TARGET] $target_dir"
        
        # Try to extract year from parent-parent directory name (e.g. Africa_2019_UTM)
        # target_dir is .../Africa_2019_UTM/Comparison/benchmark_tiles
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
        
        # Execute the map generator
        python3 "$PYTHON_SCRIPT" --input_dir "$target_dir" --year "$year"
        
        if [ $? -eq 0 ]; then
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

python3 "$AGGREGATOR_SCRIPT" --base_dirs "${BASE_SCAN_DIRS[@]}" --output "$OUTPUT_DASHBOARD"

echo ""
echo "=========================================================="
echo "   Batch Map Generation & Aggregation Finished!"
echo "=========================================================="
