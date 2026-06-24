#!/bin/bash
set -e  # Stop immediately if an error occurs to prevent a chain reaction.

# ================= Configuration Area =================
# List all the years you want to run here, separated by spaces.
MOLCX_REGION="Amazon_Extension"
MOLCX_YEARS=(2019 1990 1995 2000 2005 2010 2015)
MOLCX_SCRIPT_HOME=$HOME/scripts/MOLCX
MOLCX_VALSAMPLES_DIR=$HOME/Phase1/validation/samples
MOLCA_LEGEND_PATH=$MOLCX_SCRIPT_HOME/config/MOLCA_legend.csv
# ===========================================

module load python gcc/12.2.0

echo "🚀 Start batch submitting jobs..."
for MOLCX_YEAR in "${MOLCX_YEARS[@]}"; do

    if [ "$MOLCX_YEAR" -eq 2019 ]; then
        MOLCX_RESULT_DIR=$WORK/$USER/ESA_CCI_HRLC_Phase2/Static_products_processing/MOLCA/${MOLCX_REGION}_${MOLCX_YEAR}_UTM
        SAMPLE_GPKG_PATH=$MOLCX_VALSAMPLES_DIR/amazonia_static_area_${MOLCX_YEAR}_photointerpreted_UniTN_merged.gpkg
        SAMPLE_GPKG_LAYER="amazonia_static_area_${MOLCX_YEAR}_photointerpreted_UniTN_merged"
    else
        MOLCX_RESULT_DIR=$WORK/$USER/ESA_CCI_HRLC_Phase2/Historic_products_processing/MOLCA/${MOLCX_REGION}_${MOLCX_YEAR}_UTM
        SAMPLE_GPKG_PATH=$MOLCX_VALSAMPLES_DIR/amazonia_historic_area_${MOLCX_YEAR}_photointerpreted_UniTN.gpkg
        SAMPLE_GPKG_LAYER="amazonia_historic_area_${MOLCX_YEAR}_photointerpreted_UniTN"
    fi

    echo "⏳ Evaluating MOLCA for Year: $MOLCX_YEAR..."
    echo "   - Result Dir:  $MOLCX_RESULT_DIR"
    echo "   - Sample GPKG: $SAMPLE_GPKG_PATH"
    echo "   - Layer:       $SAMPLE_GPKG_LAYER"

    python $MOLCX_SCRIPT_HOME/validators/error_matrix.py --region $MOLCX_REGION --legend $MOLCA_LEGEND_PATH --phase 2 --raster_dir $MOLCX_RESULT_DIR/Tiffs --sample_gpkg_path $SAMPLE_GPKG_PATH --sample_gpkg_layer "$SAMPLE_GPKG_LAYER" --out $MOLCX_RESULT_DIR/Validation
done
