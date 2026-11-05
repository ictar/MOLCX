#!/bin/bash
#SBATCH --job-name=molcx_input_analysis
#SBATCH --output=job_%J.out # default slurm-<jobid>.out
#SBATCH --error=job_%J.err # default slurm-<jobid>.out
#SBATCH --time=23:59:59 # up to 24h
#SBATCH --account=IscrC_HSIGFM_0
#SBATCH --nodes=1 # 1 node
#SBATCH --partition=dcgp_usr_prod
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=32
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=qiongjie.xu@polimi.it

# Input analysis of MOLCOPA / MOLCA (consistency checks, NoData, votes) for all regions and years.
# A 10 m tile needs about 6 GB and 45 s per worker; WORKERS=16 (about 100 GB) stays well below the node memory.
# Tiles whose npz exists are skipped, so the job can be resubmitted after a timeout.

# activate conda environment (rasterio, scipy, pandas, matplotlib; no GRASS needed)
CONDA_PATH=$(conda info --base)
source "$CONDA_PATH/etc/profile.d/conda.sh"
conda activate grass_env
export PYTHONPATH=$PYTHONPATH:$HOME/scripts/MOLCX

export MOLCX_SCRIPT_HOME=$HOME/scripts/MOLCX
export DATA_ROOT=$WORK/qxu00001/ESA_CCI_HRLC_Phase2
export OUT_DIR=$DATA_ROOT/evaluation_summary/molcx_input_analysis
WORKERS=${WORKERS:-16}

python --version
mkdir -p $OUT_DIR
echo "Output dir: $OUT_DIR"

cd $MOLCX_SCRIPT_HOME/validators/scripts/evaluation_aggregator
python analyze_molcx_inputs.py \
    --input_dirs $DATA_ROOT/Static_products_processing/MOLCOPA \
                 $DATA_ROOT/Historic_products_processing/MOLCOPA \
                 $DATA_ROOT/Static_products_processing/MOLCA \
                 $DATA_ROOT/Historic_products_processing/MOLCA \
    --out_dir $OUT_DIR --workers $WORKERS
