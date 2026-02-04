#!/bin/bash
#SBATCH --job-name=molca_static_siberia_2019_utm_grass_python_job
#SBATCH --output=job_%J.out # default slurm-<jobid>.out
#SBATCH --error=job_%J.err # default slurm-<jobid>.out
#SBATCH --time=7:00:00 # up to 24h
#SBATCH --account=IscrC_MOLCAGFM
#SBATCH --nodes=1 # 1 node
#SBATCH --partition=g100_usr_smem
#SBATCH --ntasks-per-node=1 # up to 36 tasks per node
#SBATCH --cpus-per-task=48        # this task use 8 cpu cores
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=qiongjie.xu@polimi.it

# set GRASS environment
export GRASS_HOME=$HOME/local/grass
#export PATH=$GRASS_HOME/bin:$PATH
export GISDBASE=$WORK/qxu00001/ESA_CCI_HRLC_Phase2/GRASS_database
export LOCATION_NAME=MOLCA_Static_Siberia_2019_UTM_GRASS
export MAPSET=PERMANENT

export SINGULARITY_HOME=$WORK
export SINGULARITY_TMPDIR="$WORK/qxu00001/tmp_singularity/"
export MOLCX_SCRIPT_HOME=/g100/home/userexternal/qxu00001/scripts/MOLCX
export MOLCX_RESULT_DIR=/g100_work/IscrC_MOLCAGFM/qxu00001/ESA_CCI_HRLC_Phase2/Static_products_processing

# singularity temp dir setting
mkdir -p $SINGULARITY_TMPDIR
export TMPDIR=$SINGULARITY_TMPDIR
export TEMP=$SINGULARITY_TMPDIR
export TMP=$SINGULARITY_TMPDIR

# main
module load python gcc/12.2.0
# check gcc and python version
gcc --version
python --version
# make sure the output dir exists
mkdir -p $MOLCX_RESULT_DIR/MOLCA/Siberia_2019_UTM
cd $GRASS_HOME/bin
./grass $GISDBASE/$LOCATION_NAME/$MAPSET --exec python $MOLCX_SCRIPT_HOME/usecases/molca_cycle1_tiles.py  $MOLCX_SCRIPT_HOME/usecases/molca_config/Siberia/molca_siberia_2019_utm_config_cineca.yaml