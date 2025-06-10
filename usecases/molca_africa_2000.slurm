#!/bin/bash
#SBATCH --job-name=molca_static_africa_2000_grass_python_job
#SBATCH --output=job_%J.out # default slurm-<jobid>.out
#SBATCH --error=job_%J.err # default slurm-<jobid>.out
#SBATCH --time=04:00:00 # up to 24h
#SBATCH --account=IscrC_MOLCAGFM
#SBATCH --nodes=1 # 1 node
#SBATCH --partition=g100_usr_prod
#SBATCH --ntasks-per-node=1 # up to 36 tasks per node
#SBATCH --cpus-per-task=48        # this task use 8 cpu cores
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=qiongjie.xu@polimi.it

# set GRASS environment
export GRASS_HOME=$HOME/local/grass
#export PATH=$GRASS_HOME/bin:$PATH
export GISDBASE=$WORK/qxu00001/ESA_CCI_HRLC_Phase2/GRASS_database
export LOCATION_NAME=Static_Africa_2000_GRASS
export MAPSET=PERMANENT

export SINGULARITY_HOME=$WORK
export SINGULARITY_TMPDIR="/qxu00001/userexternal/qxu00001/tmp_singularity/"
export MOLCAX_SCRIPT_HOME=/g100/home/userexternal/qxu00001/scripts/MOLCX

module load python gcc/12.2.0
cd $GRASS_HOME/bin
./grass $GISDBASE/$LOCATION_NAME/$MAPSET --exec python $MOLCAX_SCRIPT_HOME/usecases/molca_cycle1_tiles.py  $MOLCAX_SCRIPT_HOME/usecases/molca_africa_2000_config_cineca.yaml