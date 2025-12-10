#!/bin/bash
#SBATCH --job-name=molcopa_static_africa_2019_grass_python_job
#SBATCH --output=job_%J.out # default slurm-<jobid>.out
#SBATCH --error=job_%J.err # default slurm-<jobid>.out
#SBATCH --time=5:00:00 # up to 24h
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

# calculate valid data stats
python $MOLCX_SCRIPT_HOME/validator/nodata.py --raster_dir "$MOLCX_RESULT_DIR/MOLCOPA/Africa_2019/Tiffs" --tid_pattern "^MOLCOPA_[a-zA-Z0-9]+\.tif$" --label_file_pattern N "N-1" "Majority_3_0" "Majority_3_05" "Majority_3_067" "Majority_3_07" "Majority_3_08" "Majority_3_09" "MixOAMajor_3_067" --nodata 255 --out "$MOLCX_RESULT_DIR/MOLCOPA/Africa_2019/Stats/valid_data_stats"