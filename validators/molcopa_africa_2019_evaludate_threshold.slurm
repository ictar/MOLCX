#!/bin/bash
#SBATCH --job-name=molcopa_static_africa_2019_evaludate_analysis_python_job
#SBATCH --output=job_%J.out # default slurm-<jobid>.out
#SBATCH --error=job_%J.err # default slurm-<jobid>.out
#SBATCH --time=10:00:00 # up to 24h
#SBATCH --account=IscrC_MOLCAGFM
#SBATCH --nodes=1 # 1 node
#SBATCH --partition=g100_usr_smem
#SBATCH --ntasks-per-node=1 # up to 36 tasks per node
#SBATCH --cpus-per-task=8        # this task use 8 cpu cores
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=qiongjie.xu@polimi.it

export SINGULARITY_HOME=$WORK
export SINGULARITY_TMPDIR="/qxu00001/userexternal/qxu00001/tmp_singularity/"
export MOLCX_SCRIPT_HOME=/g100/home/userexternal/qxu00001/scripts/MOLCX
export MOLCX_RESULT_DIR=/g100_work/IscrC_MOLCAGFM/qxu00001/ESA_CCI_HRLC_Phase2/Static_products_processing

module load python gcc/12.2.0
gcc --version
python --version
# make sure the output dir exists
mkdir -p $MOLCX_RESULT_DIR/MOLCOPA/Africa_2019/Stats
# run the script
python $MOLCX_SCRIPT_HOME/validator/evaluate_molcopa_threshold.py --samples "/g100_work/IscrC_MOLCAGFM/qxu00001/ESA_CCI_HRLC_Phase2/Static_products_processing/MOLCOPA/Africa_2019/Validation/africa_static_area_2019_photointerpreted_UniGE_merged.geojson" --label_colname "molca_label" --raster_dir "/g100_work/IscrC_MOLCAGFM/qxu00001/ESA_CCI_HRLC_Phase2/Static_products_processing/MOLCOPA/Africa_2019/Tiffs" --legend "/g100_work/IscrC_MOLCAGFM/qxu00001/ESA_CCI_HRLC_Phase2/Static_products_processing/MOLCOPA/Africa_2019/Validation/MOLCA_legend.csv" --nodata 255 --test-size 1 --out  "/g100_work/IscrC_MOLCAGFM/qxu00001/ESA_CCI_HRLC_Phase2/Static_products_processing/MOLCOPA/Africa_2019/Stats/evaluate_threshold_eval_report" --robust