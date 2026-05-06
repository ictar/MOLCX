#!/bin/bash
#SBATCH --job-name=molca_cycle1_africa_2019_utm_grass_python_job
#SBATCH --output=job_%J.out # default slurm-<jobid>.out
#SBATCH --error=job_%J.err # default slurm-<jobid>.out
#SBATCH --time=1:00:00 # up to 24h
#SBATCH --account=IscrC_HSIGFM_0
#SBATCH --nodes=1 # 1 node
#SBATCH --partition=dcgp_usr_prod
#SBATCH --ntasks-per-node=1 # up to 36 tasks per node
#SBATCH --cpus-per-task=48        # this task use 8 cpu cores
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=qiongjie.xu@polimi.it

# activate conda environment
CONDA_PATH=$(conda info --base)
source "$CONDA_PATH/etc/profile.d/conda.sh"
conda activate grass_env
export PYTHONPATH=$PYTHONPATH:$HOME/scripts/MOLCX

# set basic environment
export MOLCX_REGION=Africa
export MOLCX_REGION_LOWER=${MOLCX_REGION,,}
export MOLCX_YEAR=2019

# set GRASS environment
export GISDBASE=$WORK/qxu00001/ESA_CCI_HRLC_Phase2/GRASS_database
export LOCATION_NAME=MOLCA_Cycle1_${MOLCX_REGION}_${MOLCX_YEAR}_UTM_GRASS
export MAPSET=PERMANENT

export SINGULARITY_HOME=$WORK
export SINGULARITY_TMPDIR=$HOME/tmp_singularity/
export MOLCX_SCRIPT_HOME=$HOME/scripts/MOLCX
export MOLCX_RESULT_DIR=/leonardo_work/IscrC_HSIGFM/qxu00001/ESA_CCI_HRLC_Phase2/Cycle1_processing/MOLCA/Africa_2019_UTM
export MOLCX_VALSAMPLES_DIR=$HOME/Phase1/validation/samples

python --version
# make sure the output dir exists
mkdir -p $MOLCX_RESULT_DIR

grass $GISDBASE/$LOCATION_NAME/$MAPSET --exec python $MOLCX_SCRIPT_HOME/usecases/molca_cycle1_tiles.py  --config_paths  $MOLCX_SCRIPT_HOME/usecases/preprocessing_steps.yaml $MOLCX_SCRIPT_HOME/usecases/molca_config/$MOLCX_REGION/cineca/cycle1/molca_africa_2019_utm_config_cineca.yaml
