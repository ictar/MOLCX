#!/bin/bash
#SBATCH --job-name=molca_c1_tiles_africa_grass_python_job
#SBATCH --output=job_%J.out # default slurm-<jobid>.out
#SBATCH --error=job_%J.err # default slurm-<jobid>.out
#SBATCH --time=04:00:00 # up to 24h
#SBATCH --nodes=1 # 1 node
#SBATCH --partition=g100_all_serial
#SBATCH --ntasks-per-node=1 # up to 36 tasks per node
#SBATCH --cpus-per-task=8        # this task use 8 cpu cores
#SBATCH --mail-type=END,FAIL              
#SBATCH --mail-user=qiongjie.xu@polimi.it

# set GRASS environment
export GRASS_HOME=$HOME/local/grass
#export PATH=$GRASS_HOME/bin:$PATH
export GISDBASE=$WORK/qxu00001/CCI_HRLC_processing/CCI_HRLC_GRASS_database
export LOCATION_NAME=Cycle1_tiles
export MAPSET=PERMANENT

export SINGULARITY_HOME=$WORK
export SINGULARITY_TMPDIR="/qxu00001/userexternal/gbratic0/tmp_singularity/"
export MOLCAX_SCRIPT_HOME=/g100/home/userexternal/qxu00001/scripts/MOLCAP

module load python gcc/12.2.0
cd $GRASS_HOME/bin
./grass $GISDBASE/$LOCATION_NAME/$MAPSET --exec python $MOLCAX_SCRIPT_HOME/usecases/molca_cycle1_tiles.py  $MOLCAX_SCRIPT_HOME/usecases/molca_cycle1_tiles_africa_config_cineca.json