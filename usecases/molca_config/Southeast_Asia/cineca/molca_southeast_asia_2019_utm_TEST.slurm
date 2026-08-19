#!/bin/bash
# Single-tile smoke test (51PTS, Philippines) for the SEA 2019 30m historical run.
# Writes to a separate *_TEST output dir so it cannot disturb the production run.
# Run this and inspect the result BEFORE submitting molca_southeast_asia_2019_utm.slurm.
#SBATCH --job-name=molca_sea_2019_utm_TEST
#SBATCH --output=job_test_%J.out
#SBATCH --error=job_test_%J.err
#SBATCH --time=1:00:00
#SBATCH --account=IscrC_HSIGFM_0
#SBATCH --nodes=1
#SBATCH --partition=dcgp_usr_prod
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8         # keep in sync with base.num_workers in the TEST config
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=xiaotan.scu@gmail.com

# activate conda environment
CONDA_PATH=$(conda info --base)
source "$CONDA_PATH/etc/profile.d/conda.sh"
conda activate grass_env
export PYTHONPATH=$PYTHONPATH:$HOME/MOLCX

export MOLCX_REGION=Southeast_Asia
export MOLCX_REGION_LOWER=${MOLCX_REGION,,}
export MOLCX_YEAR=2019

# The test reuses the production GRASS location; per-tile work happens in
# throwaway child locations, so this is safe to run alongside nothing else.
export GISDBASE=$WORK/xtan0001/ESA_CCI_HRLC_Phase2/GRASS_database
export LOCATION_NAME=MOLCA_Historical_${MOLCX_REGION}_${MOLCX_YEAR}_UTM_GRASS
export MAPSET=PERMANENT

export MOLCX_SCRIPT_HOME=$HOME/MOLCX
export MOLCX_RESULT_DIR=$WORK/xtan0001/ESA_CCI_HRLC_Phase2/Historic_products_processing/MOLCA/${MOLCX_REGION}_${MOLCX_YEAR}_UTM_TEST

python --version
mkdir -p $MOLCX_RESULT_DIR
echo "TEST output dir: $MOLCX_RESULT_DIR"

grass $GISDBASE/$LOCATION_NAME/$MAPSET --exec python $MOLCX_SCRIPT_HOME/usecases/molca_cycle1_tiles.py  --config_paths  $MOLCX_SCRIPT_HOME/usecases/preprocessing_steps.yaml $MOLCX_SCRIPT_HOME/usecases/molca_config/$MOLCX_REGION/cineca/molca_${MOLCX_REGION_LOWER}_${MOLCX_YEAR}_utm_config_cineca_TEST.yaml

echo "=== TEST RESULT ==="
ls -la $MOLCX_RESULT_DIR/Tiffs/ 2>/dev/null || echo "NO Tiffs PRODUCED"
