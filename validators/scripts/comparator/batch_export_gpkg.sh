#!/bin/bash
# Usage: ./batch_export_gpkg.sh
#   COMPARISON_SET=cci_ph2_cycle2 ./batch_export_gpkg.sh      sub-folder of <Region>_<Year>_UTM/Comparison/ (default: benchmark_tiles)
#   PRODUCTS="MOLCA MOLCOPA" ./batch_export_gpkg.sh            products to scan (default: MOLCOPA)
#   PROCESSING_ROOT=/other/MOLCX_processing ./batch_export_gpkg.sh   (default: the CCI HRLC volume)
#   COMBINED_GPKG=/path/to/all.gpkg ./batch_export_gpkg.sh      every folder found in one file
#     (default: $PROCESSING_ROOT/comparison_summary/<PRODUCTS>/<COMPARISON_SET>/benchmark_results.gpkg; "none" = skip)
#   TILE_MAP_METRICS="Overall_Accuracy Kappa" ./batch_export_gpkg.sh   static tile maps of the combined file
#     (plot_tile_metric_map.py -> <combined GPKG folder>/tile_maps/; default "Overall_Accuracy Kappa"; "none" = skip)
#   TILE_MAP_CRS=EPSG:4326 ./batch_export_gpkg.sh   CRS of the tile maps (default: equal-area centred on the tiles,
#     true shapes; EPSG:4326 = as the layers look in QGIS without a projected project CRS)
#   PYTHON=/path/to/python ./batch_export_gpkg.sh             (default: python3)
# Writes <Region>_<Year>_UTM/Comparison/<COMPARISON_SET>/aggregated_results/benchmark_results.gpkg per folder,
# and the combined file with Product / Region / Year columns (wide layer: one row per tile, one column per
# metric and comparison, e.g. MOLCA and MOLCOPA side by side).

# Configuration
COMPARISON_SET="${COMPARISON_SET:-benchmark_tiles}"
PRODUCTS="${PRODUCTS:-MOLCOPA}"
PROCESSING_ROOT="${PROCESSING_ROOT:-/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing}"
PYTHON="${PYTHON:-python3}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_SCRIPT="$SCRIPT_DIR/export_benchmark_to_gpkg.py"
PRODUCT_NAME="${PRODUCTS// /_}"
TILE_MAP_METRICS="${TILE_MAP_METRICS:-Overall_Accuracy Kappa}"
TILE_MAP_CRS="${TILE_MAP_CRS:-}"
COMBINED_GPKG="${COMBINED_GPKG:-$PROCESSING_ROOT/comparison_summary/$PRODUCT_NAME/$COMPARISON_SET/benchmark_results.gpkg}"

# Base directories to scan for comparison results (the product trees only, not the whole root)
BASE_SCAN_DIRS=()
for product in $PRODUCTS; do
    BASE_SCAN_DIRS+=("$PROCESSING_ROOT/Historic_products_processing/$product" "$PROCESSING_ROOT/Static_products_processing/$product")
done

echo "=========================================================="
echo "   MOLCX Batch GeoPackage Export Tool ($PRODUCTS, $COMPARISON_SET)"
echo "=========================================================="

# Find all 'Comparison/<COMPARISON_SET>' directories under paths ending in '_UTM'
TARGET_DIRS=()
for BASE_SCAN_DIR in "${BASE_SCAN_DIRS[@]}"; do
    if [ ! -d "$BASE_SCAN_DIR" ]; then
        echo ">> [SKIPPED] $BASE_SCAN_DIR does not exist."
        continue
    fi
    echo "Scanning in: $BASE_SCAN_DIR"
    while read -r target_dir; do
        TARGET_DIRS+=("$target_dir")
    done < <(find "$BASE_SCAN_DIR" -type d -path "*_UTM/Comparison/$COMPARISON_SET" | sort)
done

status=0
for target_dir in "${TARGET_DIRS[@]}"; do
    echo ""
    echo "----------------------------------------------------------"
    echo ">> [TARGET] $target_dir"
    parent_dir_name=$(basename "$(dirname "$(dirname "$target_dir")")")
    echo ">> [PROCESS] Exporting GPKG for: $parent_dir_name"
    if "$PYTHON" "$PYTHON_SCRIPT" --input_dir "$target_dir"; then
        echo ">> [SUCCESS] GPKG exported for $parent_dir_name"
    else
        echo ">> [ERROR] Failed to export GPKG for $parent_dir_name"
        status=1
    fi
done

if [ ${#TARGET_DIRS[@]} -eq 0 ]; then
    echo ">> [WARNING] no '*_UTM/Comparison/$COMPARISON_SET' folder found"
elif [ "$COMBINED_GPKG" != "none" ]; then
    echo ""
    echo "----------------------------------------------------------"
    echo ">> [COMBINED] ${#TARGET_DIRS[@]} folders -> $COMBINED_GPKG"
    if "$PYTHON" "$PYTHON_SCRIPT" --input_dir "${TARGET_DIRS[@]}" --output "$COMBINED_GPKG"; then
        echo ">> [SUCCESS] combined GPKG exported"
        if [ "$TILE_MAP_METRICS" != "none" ]; then
            # $TILE_MAP_METRICS unquoted on purpose: one argument per metric
            if "$PYTHON" "$SCRIPT_DIR/plot_tile_metric_map.py" --gpkg "$COMBINED_GPKG" \
                --metrics $TILE_MAP_METRICS ${TILE_MAP_CRS:+--crs "$TILE_MAP_CRS"} \
                --out_dir "$(dirname "$COMBINED_GPKG")/tile_maps"; then
                echo ">> [SUCCESS] tile maps in $(dirname "$COMBINED_GPKG")/tile_maps"
            else
                echo ">> [ERROR] tile maps failed"
                status=1
            fi
        fi
    else
        echo ">> [ERROR] Failed to export the combined GPKG"
        status=1
    fi
fi

echo ""
echo "=========================================================="
echo "   Batch Export Finished!"
echo "=========================================================="
exit $status
