#!/bin/bash
# Usage: ./batch_export_gpkg.sh
#   COMPARISON_SET=cci_ph2_cycle2 ./batch_export_gpkg.sh      sub-folder of <Region>_<Year>_UTM/Comparison/ (default: benchmark_tiles)
#   PROCESSING_ROOT=/other/MOLCX_processing ./batch_export_gpkg.sh   folder to scan (default: the CCI HRLC volume)
#   PYTHON=/path/to/python ./batch_export_gpkg.sh             (default: python3)
# Writes <Region>_<Year>_UTM/Comparison/<COMPARISON_SET>/aggregated_results/benchmark_results.gpkg

# Configuration
COMPARISON_SET="${COMPARISON_SET:-benchmark_tiles}"
BASE_SCAN_DIR="${PROCESSING_ROOT:-/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing}"
PYTHON="${PYTHON:-python3}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_SCRIPT="$SCRIPT_DIR/export_benchmark_to_gpkg.py"

echo "=========================================================="
echo "   MOLCX Batch GeoPackage Export Tool ($COMPARISON_SET)"
echo "=========================================================="
echo "Scanning in: $BASE_SCAN_DIR"

# Find all 'Comparison/<COMPARISON_SET>' directories
find "$BASE_SCAN_DIR" -type d -path "*_UTM/Comparison/$COMPARISON_SET" | while read -r target_dir; do
    echo ""
    echo "----------------------------------------------------------"
    echo ">> [TARGET] $target_dir"

    parent_path=$(dirname "$(dirname "$target_dir")")
    parent_dir_name=$(basename "$parent_path")

    echo ">> [PROCESS] Exporting GPKG for: $parent_dir_name"

    if "$PYTHON" "$PYTHON_SCRIPT" --input_dir "$target_dir"; then
        echo ">> [SUCCESS] GPKG exported for $parent_dir_name"
    else
        echo ">> [ERROR] Failed to export GPKG for $parent_dir_name"
    fi
done

echo ""
echo "=========================================================="
echo "   Batch Export Finished!"
echo "=========================================================="
