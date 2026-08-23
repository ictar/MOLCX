#!/bin/bash
#SBATCH --job-name=molcopa_static_ph_2019
#SBATCH --output=job_%J.out # default slurm-<jobid>.out
#SBATCH --error=job_%J.err # default slurm-<jobid>.out
#SBATCH --time=23:00:00 # up to 24h
#SBATCH --account=IscrC_HSIGFM_0
#SBATCH --nodes=1 # 1 node
#SBATCH --partition=dcgp_usr_prod
#SBATCH --ntasks-per-node=1 # up to 36 tasks per node
#SBATCH --cpus-per-task=48        # 48 CPUs = 211 GB here (memory is per-CPU,
                                  # DefMemPerCPU=4400M). Measured peak is only 1.26 GB
                                  # per worker, so 24 workers use ~30 GB -- the earlier
                                  # OOM was login-node contention, not r.cross itself.
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=xiaotan.scu@gmail.com

# activate conda environment
# Source the conda hook by absolute path: conda is not on PATH on a compute node
# (it is not added to the shell profile), so `conda info --base` would fail here.
CONDA_PATH="${CONDA_PATH:-$HOME/miniforge3}"
source "$CONDA_PATH/etc/profile.d/conda.sh"
conda activate grass_env
export PYTHONPATH=$PYTHONPATH:$HOME/MOLCX

# set basic environment
export MOLCX_REGION=Philippines
export MOLCX_REGION_LOWER=${MOLCX_REGION,,}
export MOLCX_YEAR=2019

# $WORK comes from the login profile, which a batch job does not source -- set a default
# so GISDBASE and the result dir never resolve to /xtan0001/... at the filesystem root.
export WORK="${WORK:-/leonardo_work/IscrC_HSIGFM}"

# set GRASS environment
export GISDBASE=$WORK/xtan0001/ESA_CCI_HRLC_Phase2/GRASS_database
export LOCATION_NAME=MOLCOPA_Static_${MOLCX_REGION}_${MOLCX_YEAR}_UTM_GRASS
export MAPSET=PERMANENT

export SINGULARITY_HOME=$WORK
export SINGULARITY_TMPDIR=$HOME/tmp_singularity/
export MOLCX_SCRIPT_HOME=$HOME/MOLCX
export MOLCX_RESULT_DIR=$WORK/xtan0001/ESA_CCI_HRLC_Phase2/Static_products_processing/MOLCOPA/${MOLCX_REGION}_${MOLCX_YEAR}_UTM

python --version
# make sure the output dir exists
mkdir -p $MOLCX_RESULT_DIR
echo "Output dir: $MOLCX_RESULT_DIR"

grass $GISDBASE/$LOCATION_NAME/$MAPSET --exec python $MOLCX_SCRIPT_HOME/usecases/molca_cycle1_tiles.py  --config_paths  $MOLCX_SCRIPT_HOME/usecases/preprocessing_steps.yaml $MOLCX_SCRIPT_HOME/usecases/molcopa_config/$MOLCX_REGION/molcopa_${MOLCX_REGION_LOWER}_${MOLCX_YEAR}_utm_config_cineca.yaml
