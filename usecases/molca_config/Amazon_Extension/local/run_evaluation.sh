#!/bin/bash
set -e  # Stop immediately if an error occurs to prevent a chain reaction.

# ================= Configuration Area =================
# List all the years you want to run here, separated by spaces.
MOLCX_REGION="Amazon_Extension"
MOLCX_YEARS=(2019 1990 1995 2000 2005 2010 2015 2024)
MOLCX_SCRIPT_HOME="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/MOLCX"
MOLCX_VALSAMPLES_DIR="/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/validation/samples"
MOLCA_LEGEND_PATH="${MOLCX_SCRIPT_HOME}/config/MOLCA_legend.csv"
MOLCX_OUT_DIR="/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing"
# ===========================================

# activate conda environment
CONDA_PATH=$(conda info --base)
source "$CONDA_PATH/etc/profile.d/conda.sh"
conda activate molcx_env

echo "🚀 Start batch submitting jobs..."
for MOLCX_YEAR in "${MOLCX_YEARS[@]}"; do

    if [ "$MOLCX_YEAR" -eq 2019 ]; then
        MOLCX_RESULT_DIR=$MOLCX_OUT_DIR/Static_products_processing/MOLCA/${MOLCX_REGION}_${MOLCX_YEAR}_UTM
        SAMPLE_GPKG_PATH=$MOLCX_VALSAMPLES_DIR/amazonia_static_area_${MOLCX_YEAR}_photointerpreted_UniTN_merged.gpkg
        SAMPLE_GPKG_LAYER="amazonia_static_area_${MOLCX_YEAR}_photointerpreted_UniTN_merged"
    else
        MOLCX_RESULT_DIR=$MOLCX_OUT_DIR/Historic_products_processing/MOLCA/${MOLCX_REGION}_${MOLCX_YEAR}_UTM
        SAMPLE_GPKG_PATH=$MOLCX_VALSAMPLES_DIR/amazonia_historic_area_${MOLCX_YEAR}_photointerpreted_UniTN.gpkg
        SAMPLE_GPKG_LAYER="amazonia_historic_area_${MOLCX_YEAR}_photointerpreted_UniTN"
    fi

    echo "⏳ Evaluating MOLCA for Year: $MOLCX_YEAR..."
    echo "   - Result Dir:  $MOLCX_RESULT_DIR"
    echo "   - Sample GPKG: $SAMPLE_GPKG_PATH"
    echo "   - Layer:       $SAMPLE_GPKG_LAYER"

    # overall evaluate
    echo "   - Overall Evaluation using:       $MOLCX_SCRIPT_HOME/validators/stats.py"
    python "$MOLCX_SCRIPT_HOME/validators/stats.py" --map_type molca --map_dir "$MOLCX_RESULT_DIR/Tiffs" --map_pattern "MOLCA_*.tif" --out "$MOLCX_RESULT_DIR/Stats/overall" --run_landscape_metrics

    # evaludate based on the sample points and the raster results
    #python "$MOLCX_SCRIPT_HOME/validators/error_matrix.py" --region $MOLCX_REGION --legend $MOLCA_LEGEND_PATH --phase 2 --raster_dir "$MOLCX_RESULT_DIR/Tiffs" --sample_gpkg_path $SAMPLE_GPKG_PATH --sample_gpkg_layer "$SAMPLE_GPKG_LAYER" --out "$MOLCX_RESULT_DIR/Validation"
done