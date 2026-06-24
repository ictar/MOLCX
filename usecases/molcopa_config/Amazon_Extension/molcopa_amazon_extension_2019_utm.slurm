#!/bin/bash
#SBATCH --job-name=molcopa_static_amazon_extension_2019_utm_grass_python_job
#SBATCH --output=job_%J.out # default slurm-<jobid>.out
#SBATCH --error=job_%J.err # default slurm-<jobid>.out
#SBATCH --time=23:59:59 # up to 24h
#SBATCH --account=IscrC_HSIGFM_0
#SBATCH --nodes=1 # 1 node
#SBATCH --partition=dcgp_usr_prod
#SBATCH --ntasks-per-node=1 # up to 36 tasks per node
#SBATCH --cpus-per-task=64
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=qiongjie.xu@polimi.it

# activate conda environment
CONDA_PATH=$(conda info --base)
source "$CONDA_PATH/etc/profile.d/conda.sh"
conda activate grass_env
export PYTHONPATH=$PYTHONPATH:$HOME/scripts/MOLCX

# set basic environment
export MOLCX_REGION=Amazon_Extension
export MOLCX_REGION_LOWER=${MOLCX_REGION,,}
export MOLCX_YEAR=2019

# set GRASS environment
export GISDBASE=$WORK/qxu00001/ESA_CCI_HRLC_Phase2/GRASS_database
export LOCATION_NAME=MOLCOPA_Static_${MOLCX_REGION}_${MOLCX_YEAR}_UTM_GRASS
export MAPSET=PERMANENT

export SINGULARITY_HOME=$WORK
export SINGULARITY_TMPDIR=$HOME/tmp_singularity/
export MOLCX_SCRIPT_HOME=$HOME/scripts/MOLCX
export MOLCX_RESULT_DIR=$WORK/qxu00001/ESA_CCI_HRLC_Phase2/Static_products_processing/MOLCOPA/${MOLCX_REGION}_${MOLCX_YEAR}_UTM
export MOLCX_VALSAMPLES_DIR=$HOME/Phase1/validation/samples

# main
python --version
# make sure the output dir exists
mkdir -p $MOLCX_RESULT_DIR
echo "Output dir: $MOLCX_RESULT_DIR"

# run the script
grass $GISDBASE/$LOCATION_NAME/$MAPSET --exec python $MOLCX_SCRIPT_HOME/usecases/molca_cycle1_tiles.py  --config_paths  $MOLCX_SCRIPT_HOME/usecases/preprocessing_steps.yaml $MOLCX_SCRIPT_HOME/usecases/molcopa_config/$MOLCX_REGION/molcopa_${MOLCX_REGION_LOWER}_${MOLCX_YEAR}_utm_config_cineca.yaml

# evaluate
## Overall, per class
#python $MOLCX_SCRIPT_HOME/validators/nodata.py --raster_dir "$MOLCX_RESULT_DIR/Tiffs" --tid_pattern "^MOLCOPA_[a-zA-Z0-9]+\.tif$" --label_file_pattern N "N-1" "Majority_3_0" "Majority_3_05" "Majority_3_067" "Majority_3_07" "Majority_3_08" "Majority_3_09" "MixOAMajor_3_067" --out "$MOLCX_RESULT_DIR/Stats/valid_data_stats"
## Sample based evaluation - UniPV photointerpreted samples
#python $MOLCX_SCRIPT_HOME/validators/evaluate_molcopa_threshold.py --samples "/leonardo/home/userexternal/qxu00001/Phase1/validation/samples/amazonia_static_area_2019_photointerpreted_UniTN_merged.geojson" --label_colname "molca_label" --raster_dir "$MOLCX_RESULT_DIR/Tiffs" --legend "$MOLCX_SCRIPT_HOME/config/MOLCA_legend.csv" --nodata 255 --test-size 1 --out "$MOLCX_RESULT_DIR/Stats/evaluate_threshold_eval_report_Trento" --robust --thresholds N "N-1" "Majority_3_0" "Majority_3_05" "Majority_3_067" "Majority_3_07" "Majority_3_08" "Majority_3_09" "MixOAMajor_3_067"
##  Sample based evaluation - SRS_Val_samples
#python $MOLCX_SCRIPT_HOME/validators/evaluate_molcopa_threshold.py --samples "/leonardo/home/userexternal/qxu00001/Phase2/Validation/2020—SRS_Val dataset/SRS_Val_ValidationDataset_in_Amazon.geojson" --label_colname "molca_label" --raster_dir "$MOLCX_RESULT_DIR/Tiffs" --legend "$MOLCX_SCRIPT_HOME/config/MOLCA_legend.csv" --nodata 255 --test-size 1 --out "$MOLCX_RESULT_DIR/Stats/evaluate_threshold_eval_report_SRSVal" --robust --thresholds N "N-1" "Majority_3_0" "Majority_3_05" "Majority_3_067" "Majority_3_07" "Majority_3_08" "Majority_3_09" "MixOAMajor_3_067"