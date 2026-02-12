#!/bin/bash
#SBATCH --job-name=molca_historical_africa_2015_utm_grass_python_job
#SBATCH --output=job_%J.out # default slurm-<jobid>.out
#SBATCH --error=job_%J.err # default slurm-<jobid>.out
#SBATCH --time=20:00:00 # up to 24h
#SBATCH --account=pMI25_DICA
#SBATCH --nodes=1 # 1 node
#SBATCH --partition=g100_usr_prod
#SBATCH --ntasks-per-node=1 # up to 36 tasks per node
#SBATCH --cpus-per-task=48        # this task use 8 cpu cores
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=qiongjie.xu@polimi.it

# set basic environment
export MOLCX_REGION=Africa
export MOLCX_REGION_LOWER=${MOLCX_REGION,,}
export MOLCX_YEAR=2015

# set GRASS environment
export GRASS_HOME=$HOME/local/grass
#export PATH=$GRASS_HOME/bin:$PATH
export GISDBASE=$WORK/qxu00001/ESA_CCI_HRLC_Phase2/GRASS_database
export LOCATION_NAME=MOLCA_Historical_${MOLCX_REGION}_${MOLCX_YEAR}_UTM_GRASS
export MAPSET=PERMANENT

export SINGULARITY_HOME=$WORK
export SINGULARITY_TMPDIR="/qxu00001/userexternal/qxu00001/tmp_singularity/"
export MOLCX_SCRIPT_HOME=/g100/home/userexternal/qxu00001/scripts/MOLCX
export MOLCX_RESULT_DIR=$WORK/qxu00001/ESA_CCI_HRLC_Phase2/Historic_products_processing/MOLCA/${MOLCX_REGION}_${MOLCX_YEAR}_UTM
export MOLCX_VALSAMPLES_DIR=/g100/home/userexternal/qxu00001/Phase1/validation/samples

module load python gcc/12.2.0
# check gcc and python version
gcc --version
python --version
# make sure the output dir exists
mkdir -p $MOLCX_RESULT_DIR
cd $GRASS_HOME/bin
./grass $GISDBASE/$LOCATION_NAME/$MAPSET --exec python $MOLCX_SCRIPT_HOME/usecases/molca_cycle1_tiles.py  $MOLCX_SCRIPT_HOME/usecases/molca_config/$MOLCX_REGION/cineca/molca_${MOLCX_REGION_LOWER}_${MOLCX_YEAR}_utm_config_cineca.yaml
# After the generation, we can validate it using the samples
python $MOLCX_SCRIPT_HOME/validator/error_matrix.py --region $MOLCX_REGION --legend $MOLCX_SCRIPT_HOME/config/MOLCA_legend.csv" --phase 2 --raster_dir $MOLCX_RESULT_DIR/Tiffs --sample_gpkg_path $MOLCX_VALSAMPLES_DIR/africa_historic_area_2015_photointerpreted_UniGE.gpkg --sample_gpkg_layer "africa_historic_area_2015_photointerpreted_UniGE" --out $MOLCX_RESULT_DIR/Validation”