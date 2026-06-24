#!/bin/bash
set -e  # Stop immediately if an error occurs to prevent a chain reaction.

# ================= Configuration Area =================
# List all the years you want to run here, separated by spaces.
MOLCX_REGION="Siberia"
MOLCX_YEARS=(2000 2010 2015 2019)
MOLCX_SCRIPT_HOME=$HOME/scripts/MOLCX
MOLCX_VALSAMPLES_DIR=$HOME/Phase1/validation/samples
MOLCA_LEGEND_PATH=$MOLCX_SCRIPT_HOME/config/MOLCA_legend.csv
# ===========================================

# activate conda environment
CONDA_PATH=$(conda info --base)
source "$CONDA_PATH/etc/profile.d/conda.sh"
conda activate grass_env

echo "🚀 Start batch submitting jobs..."
for MOLCX_YEAR in "${MOLCX_YEARS[@]}"; do

    if [ "$MOLCX_YEAR" -eq 2019 ]; then
        MOLCX_RESULT_DIR=$WORK/$USER/ESA_CCI_HRLC_Phase2/Static_products_processing/MOLCA/${MOLCX_REGION}_${MOLCX_YEAR}_UTM
        SAMPLE_GPKG_PATH=$MOLCX_VALSAMPLES_DIR/siberia_static_area_${MOLCX_YEAR}_photointerpreted_UniPV_merged.gpkg
        SAMPLE_GPKG_LAYER="siberia_static_area_${MOLCX_YEAR}_photointerpreted_UniPV_merged"
    else
        MOLCX_RESULT_DIR=$WORK/$USER/ESA_CCI_HRLC_Phase2/Historic_products_processing/MOLCA/${MOLCX_REGION}_${MOLCX_YEAR}_UTM
        SAMPLE_GPKG_PATH=$MOLCX_VALSAMPLES_DIR/siberia_historic_area_${MOLCX_YEAR}_photointerpreted_UniPV.gpkg
        SAMPLE_GPKG_LAYER="siberia_historic_area_${MOLCX_YEAR}_photointerpreted_UniPV"
    fi

    echo "⏳ Evaluating MOLCA for Year: $MOLCX_YEAR..."
    echo "   - Result Dir:  $MOLCX_RESULT_DIR"
    echo "   - Sample GPKG: $SAMPLE_GPKG_PATH"
    echo "   - Layer:       $SAMPLE_GPKG_LAYER"

    python $MOLCX_SCRIPT_HOME/validators/error_matrix.py --region $MOLCX_REGION --legend $MOLCA_LEGEND_PATH --phase 2 --raster_dir $MOLCX_RESULT_DIR/Tiffs --sample_gpkg_path $SAMPLE_GPKG_PATH --sample_gpkg_layer "$SAMPLE_GPKG_LAYER" --out $MOLCX_RESULT_DIR/Validation
done