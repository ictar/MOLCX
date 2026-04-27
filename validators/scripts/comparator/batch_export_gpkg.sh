#!/bin/bash

# Configuration
BASE_SCAN_DIR="/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_SCRIPT="$SCRIPT_DIR/export_benchmark_to_gpkg.py"

echo "=========================================================="
echo "   MOLCX Batch GeoPackage Export Tool"
echo "=========================================================="
echo "Scanning in: $BASE_SCAN_DIR"

# Find all 'Comparison/benchmark_tiles' directories
find "$BASE_SCAN_DIR" -type d -path "*_UTM/Comparison/benchmark_tiles" | while read -r target_dir; do
    echo ""
    echo "----------------------------------------------------------"
    echo ">> [TARGET] $target_dir"
    
    parent_path=$(dirname "$(dirname "$target_dir")")
    parent_dir_name=$(basename "$parent_path")
    
    echo ">> [PROCESS] Exporting GPKG for: $parent_dir_name"
    
    python3 "$PYTHON_SCRIPT" --input_dir "$target_dir"
    
    if [ $? -eq 0 ]; then
        echo ">> [SUCCESS] GPKG exported for $parent_dir_name"
    else
        echo ">> [ERROR] Failed to export GPKG for $parent_dir_name"
    fi
done

echo ""
echo "=========================================================="
echo "   Batch Export Finished!"
echo "=========================================================="
