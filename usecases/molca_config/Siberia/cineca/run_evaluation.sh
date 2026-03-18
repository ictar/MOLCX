#!/bin/bash
set -e  # Stop immediately if an error occurs to prevent a chain reaction.

# ================= Configuration Area =================
# List all the years you want to run here, separated by spaces.
MOLCX_REGION="Siberia"
MOLCX_YEARS=(2000 2010 2015)
MOLCX_SCRIPT_HOME=$HOME/scripts/MOLCX
MOLCX_VALSAMPLES_DIR=$HOME/Phase1/validation/samples
MOLCA_LEGEND_PATH=$MOLCX_SCRIPT_HOME/config/MOLCA_legend.csv
# ===========================================

module load python gcc/12.2.0

echo "🚀 Start batch submitting jobs..."
for MOLCX_YEAR in "${MOLCX_YEARS[@]}"; do

    MOLCX_RESULT_DIR=$WORK/$USER/ESA_CCI_HRLC_Phase2/Historic_products_processing/MOLCA/${MOLCX_REGION}_${MOLCX_YEAR}_UTM

    python $MOLCX_SCRIPT_HOME/validators/error_matrix.py --region $MOLCX_REGION --legend $MOLCA_LEGEND_PATH --phase 2 --raster_dir $MOLCX_RESULT_DIR/Tiffs --sample_gpkg_path $MOLCX_VALSAMPLES_DIR/siberia_historic_area_${MOLCX_YEAR}_photointerpreted_UniPV.gpkg --sample_gpkg_layer "siberia_historic_area_${MOLCX_YEAR}_photointerpreted_UniPV" --out $MOLCX_RESULT_DIR/Validation
done