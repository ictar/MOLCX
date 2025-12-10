#!/bin/bash
#SBATCH --job-name=molcopa_static_africa_2019_grass_python_job
#SBATCH --output=job_%J.out # default slurm-<jobid>.out
#SBATCH --error=job_%J.err # default slurm-<jobid>.out
#SBATCH --time=24:00:00 # up to 24h
#SBATCH --account=IscrC_MOLCAGFM
#SBATCH --nodes=1 # 1 node
#SBATCH --partition=g100_usr_smem
#SBATCH --ntasks-per-node=1 # up to 36 tasks per node
#SBATCH --cpus-per-task=48        # this task use 8 cpu cores
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=qiongjie.xu@polimi.it

# set GRASS environment
export GRASS_HOME=$HOME/local/grass
export GISDBASE=$WORK/qxu00001/ESA_CCI_HRLC_Phase2/GRASS_database
export LOCATION_NAME=MOLCOPA_Static_Africa_2019_GRASS
export MAPSET=PERMANENT

export SINGULARITY_HOME=$WORK
export SINGULARITY_TMPDIR="/qxu00001/userexternal/qxu00001/tmp_singularity/"
export MOLCX_SCRIPT_HOME=/g100/home/userexternal/qxu00001/scripts/MOLCX
export MOLCX_VALIDATION_DIR=/g100/home/userexternal/qxu00001/Phase2/Validation/validation_datasets
export MOLCX_RESULT_DIR=/g100_work/IscrC_MOLCAGFM/qxu00001/ESA_CCI_HRLC_Phase2/Static_products_processing

module load python gcc/12.2.0
gcc --version
python --version
# make sure the output dir exists
mkdir -p $MOLCX_RESULT_DIR/MOLCOPA/Africa_2019
cd $GRASS_HOME/bin
# run the script
./grass $GISDBASE/$LOCATION_NAME/$MAPSET --exec python $MOLCX_SCRIPT_HOME/usecases/molca_cycle1_tiles.py  $MOLCX_SCRIPT_HOME/usecases/molcopa_config/Africa/molcopa_africa_2019_config_cineca.yaml

# calculate valid data stats
python $MOLCX_SCRIPT_HOME/validator/nodata.py --raster_dir "$MOLCX_RESULT_DIR/MOLCOPA/Africa_2019/Tiffs" --tid_pattern "^MOLCOPA_[a-zA-Z0-9]+\.tif$" --label_file_pattern N "N-1" "Majority_3_0" "Majority_3_05" "Majority_3_067" "Majority_3_07" "Majority_3_08" "Majority_3_09" "MixOAMajor_3_067" --nodata 255 --out "$MOLCX_RESULT_DIR/MOLCOPA/Africa_2019/Stats/valid_data_stats"

# run validator
# PoliMi Ph1 (Africa only)
python $MOLCX_SCRIPT_HOME/validator/evaluate_molcopa_threshold.py --samples "$MOLCX_VALIDATION_DIR/PoliMi_Ph1/Photointerpretation_all_100_confidence_1683pts.geojson" --label_colname "land_cover_label" --raster_dir "$MOLCX_RESULT_DIR/MOLCOPA/Africa_2019/Tiffs" --legend "/g100/home/userexternal/qxu00001/Phase2/MOLCA_legend.csv" --nodata 255 --test-size 1 --out  "$MOLCX_RESULT_DIR/MOLCOPA/Africa_2019/Stats/evaluate_threshold_eval_report_PoliMi" --robust --thresholds N "N-1" "Majority_3_0" "Majority_3_05" "Majority_3_067" "Majority_3_07" "Majority_3_08" "Majority_3_09" "MixOAMajor_3_067"
# Trento Samples Ph1
python $MOLCX_SCRIPT_HOME/validator/evaluate_molcopa_threshold.py --samples "$MOLCX_VALIDATION_DIR/Trento_Ph1/africa_static_area_2019_photointerpreted_UniGE_merged.geojson" --label_colname "molca_label" --raster_dir "$MOLCX_RESULT_DIR/MOLCOPA/Africa_2019/Tiffs" --legend "/g100/home/userexternal/qxu00001/Phase2/MOLCA_legend.csv" --nodata 255 --test-size 1 --out  "$MOLCX_RESULT_DIR/MOLCOPA/Africa_2019/Stats/evaluate_threshold_eval_report_Trento" --robust --thresholds N "N-1" "Majority_3_0" "Majority_3_05" "Majority_3_067" "Majority_3_07" "Majority_3_08" "Majority_3_09" "MixOAMajor_3_067"
# 2020—SRS_Val dataset
python $MOLCX_SCRIPT_HOME/validator/evaluate_molcopa_threshold.py --samples "$MOLCX_VALIDATION_DIR/2020—SRS_Val dataset/SRS_Val_ValidationDataset_in_Africa.geojson" --label_colname "molca_label" --raster_dir "$MOLCX_RESULT_DIR/MOLCOPA/Africa_2019/Tiffs" --legend "/g100/home/userexternal/qxu00001/Phase2/MOLCA_legend.csv" --nodata 255 --test-size 1 --out  "$MOLCX_RESULT_DIR/MOLCOPA/Africa_2019/Stats/evaluate_threshold_eval_report_SRSVal" --robust --thresholds N "N-1" "Majority_3_0" "Majority_3_05" "Majority_3_067" "Majority_3_07" "Majority_3_08" "Majority_3_09" "MixOAMajor_3_067"