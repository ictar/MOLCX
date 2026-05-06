import yaml
import argparse

from pathlib import Path

# ================= Templates =================
HISTORICAL_YAML_TEMPLATE = """base:
  region: {region_upper}
  year: {year}
  dst_crs_epsg: 4326
  num_workers: 48
  parallel_method: "tiles_utm"
  ignore_eds: []
  log_level: 'info'
  binary_ds: ['FNF', 'FNF4', 'GFC', 'GHS_BU_LDS', 'GHS_BU_R2023A', 'GHS_BU_S1', 'GISD30', 'GSW','GUF',  'GWL_FCS30D', 'TreeCanopyCover', 'WSF']
  reclassified_rules_dir: "{molca_script_home}/molcx/harmonized_rec_rules"
input:
  base_dir: ""
  existing_products_dir: "{molca_eds_dir}"
  molcx_legend_path: ""
  tif_name_type: 'cci_tif_30m'
output:
  base_dir: "{molca_result_dir}"
  matcher_csv_name: "molcx_{region_lower}_{year}_s2_exist.csv"
  matcher_gpkg_name: "molcx_{region_lower}_{year}_s2_exist.gpkg"
  stat_dir_name: "Stats"
matcher:
  s2_grid_path: "{s2_grid_path}"
  geo_column_name: "geometry"
  ref_column_name: "Existing_data_location"
  clsfied_column_name: "Tile_ID"
  tile_resolution: 30
  mode: "s2_grid_reference_matcher"
  skip: false
molca:
  use_match_gpkg: true
  handle_number_of_tiles: {tiles_list}
  export_molca_dir_name: "Tiffs"
  skip_existing: true
  existing_tid_list_file: "{molca_result_dir}/existing_tid_list.txt"
  skip: false
reference_ds:
  - name: CCI_HRLC
"""

STATIC_YAML_TEMPLATE = """base:
  region: {region_upper}
  year: {year}
  dst_crs_epsg: 4326
  num_workers: 48
  parallel_method: "tiles_utm"
  ignore_eds: []
  log_level: 'info'
  binary_ds: ['FNF', 'FNF4', 'GFC', 'GHS_BU_LDS', 'GHS_BU_R2023A', 'GHS_BU_S1', 'GISD30', 'GSW','GUF',  'GWL_FCS30D', 'TreeCanopyCover', 'WSF']
  reclassified_rules_dir: "{molca_script_home}/molcx/harmonized_rec_rules"
input:
  base_dir: ""
  existing_products_dir: "{molca_eds_dir}"
  molcx_legend_path: ""
  tif_name_type: 'cci_tif_10m'
output:
  base_dir: "{molca_result_dir}"
  matcher_csv_name: "molcx_{region_lower}_{year}_s2_exist.csv"
  matcher_gpkg_name: "molcx_{region_lower}_{year}_s2_exist.gpkg"
  stat_dir_name: "Stats"
matcher:
  s2_grid_path: "{s2_grid_path}"
  geo_column_name: "geometry"
  ref_column_name: "Existing_data_location"
  clsfied_column_name: "Tile_ID"
  mode: "s2_grid_reference_matcher"
  skip: false
molca:
  use_match_gpkg: true
  handle_number_of_tiles:
  export_molca_dir_name: "Tiffs"
  skip_existing: true
  existing_tid_list_file: "{molca_result_dir}/existing_tid_list.txt"
  skip: false
reference_ds:
  - name: CCI_HRLC
"""

SLURM_TEMPLATE = """#!/bin/bash
#SBATCH --job-name=molca_{molca_type_lower}_{region_lower}_{year}_utm_grass_python_job
#SBATCH --output=job_%J.out # default slurm-<jobid>.out
#SBATCH --error=job_%J.err # default slurm-<jobid>.out
#SBATCH --time=3:00:00 # up to 24h
#SBATCH --account={cineca_account}
#SBATCH --nodes=1 # 1 node
#SBATCH --partition={cineca_partition}
#SBATCH --ntasks-per-node=1 # up to 36 tasks per node
#SBATCH --cpus-per-task=48        # this task use 8 cpu cores
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user={cineca_mail_user}

# activate conda environment
CONDA_PATH=$(conda info --base)
source "$CONDA_PATH/etc/profile.d/conda.sh"
conda activate grass_env
export PYTHONPATH=$PYTHONPATH:$HOME/scripts/MOLCX

# set basic environment
export MOLCX_REGION={region}
export MOLCX_REGION_LOWER=${{MOLCX_REGION,,}}
export MOLCX_YEAR={year}

# set GRASS environment
export GISDBASE={gisbase}
export LOCATION_NAME=MOLCA_{molca_type_cap}_${{MOLCX_REGION}}_${{MOLCX_YEAR}}_UTM_GRASS
export MAPSET=PERMANENT

export SINGULARITY_HOME=$WORK
export SINGULARITY_TMPDIR=$HOME/tmp_singularity/
export MOLCX_SCRIPT_HOME={molca_script_home}
export MOLCX_RESULT_DIR={molca_result_dir}
export MOLCX_VALSAMPLES_DIR=$HOME/Phase1/validation/samples

python --version
# make sure the output dir exists
mkdir -p $MOLCX_RESULT_DIR

grass $GISDBASE/$LOCATION_NAME/$MAPSET --exec python $MOLCX_SCRIPT_HOME/usecases/molca_cycle1_tiles.py  --config_paths  $MOLCX_SCRIPT_HOME/usecases/preprocessing_steps.yaml $MOLCX_SCRIPT_HOME/usecases/molca_config/$MOLCX_REGION/cineca/{molca_config_file_name}
"""
# ===========================================

# generate slurm script
def gen_slurm_script(molca_type, region, year, cineca_account,cineca_partition,cineca_mail_user,gisbase,molca_result_dir, molca_script_home, molca_config_file_name, output_path):
    slurm_content = SLURM_TEMPLATE.format(
        molca_type_lower=molca_type.lower(), molca_type=molca_type, molca_type_cap=molca_type.capitalize(),
        region_lower=region.lower(), region=region,
        year=year,
        cineca_account=cineca_account,
        cineca_partition=cineca_partition,
        cineca_mail_user=cineca_mail_user,
        gisbase=gisbase,
        molca_result_dir=molca_result_dir,
        molca_script_home=molca_script_home,
        molca_config_file_name=molca_config_file_name
    )
    with open(output_path, "w") as f:
        f.write(slurm_content)
    print(f"Generated: {output_path}")

# generate yaml file used by slurm script
def gen_yaml_config(molca_type, region, year, molca_script_home, molca_eds_dir, molca_result_dir,s2_grid_path, tiles_list, output_path):
    yaml_template = HISTORICAL_YAML_TEMPLATE if year not in ["2019"] else STATIC_YAML_TEMPLATE

    yaml_content = yaml_template.format(
        region_upper=region.upper(), region_lower=region.lower(),
        year=year,
        molca_script_home=molca_script_home,
        molca_eds_dir=molca_eds_dir,
        molca_result_dir=molca_result_dir,
        s2_grid_path=s2_grid_path,
        tiles_list=tiles_list,
    )
    with open(output_path, "w") as f:
        f.write(yaml_content)
    print(f"Generated: {output_path}")

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="This tool generates yaml configuartion and corresponding slurm script for MOLCA generation in CINECA.")
    
    parser.add_argument("--region", type=str, required=True, help="Region name")
    parser.add_argument("--years", nargs="+", required=True, help="List of years")
    
    parser.add_argument("--molca_type", type=str, required=True, help="MOLCA type, it could be `static` or `historical`")
    # CINECA related
    parser.add_argument("-cineca_account", type=str, required=True, help="CINECA Account")
    parser.add_argument("-cineca_partition", type=str, required=True, help="CINECA Partition")
    parser.add_argument("-cineca_mail_user", type=str, required=True, help="CINECA Mail User Address")
    
    parser.add_argument("-gisbase", type=str, required=True, help="GISBASE path in CINECA")
    parser.add_argument("-molca_script_home", type=Path, required=True, help="MOLCA script home path in CINECA")
    parser.add_argument("-molca_eds_parent_dir", type=Path, required=True, help="Existing Datatasets parent path of MOLCA in CINECA")
    parser.add_argument("-s2_grid_path", type=Path, required=True, help="S2 grid path in CINECA")
    parser.add_argument("-molca_result_parent_dir", type=Path, required=True, help="Result parent folder of MOLCA in CINECA")
    parser.add_argument("-out", type=Path, required=True, help="Output folder")
    parser.add_argument("--tiles", nargs="+", help="Specific tiles to process (optional)")

    
    args = parser.parse_args()
    
    molca_type = args.molca_type
    region = args.region
    cineca_account = args.cineca_account
    cineca_partition = args.cineca_partition
    cineca_mail_user = args.cineca_mail_user
    gisbase = args.gisbase
    molca_result_parent_dir = args.molca_result_parent_dir
    molca_script_home = args.molca_script_home.as_posix()
    molca_eds_parent_dir = args.molca_eds_parent_dir
    s2_grid_path=args.s2_grid_path.as_posix()
    output_path = args.out
    
    for year in args.years:
        print(f"Generate files for year {year} and region {args.region}")
        
        molca_result_dir = molca_result_parent_dir / f"{region.capitalize()}_{year}_UTM"
        molca_result_dir = molca_result_dir.as_posix()
        
        # generate yaml configuration file
        molca_config_file_name = f"molca_{region.lower()}_{year}_utm_config_cineca.yaml"
        molca_eds_dir = (molca_eds_parent_dir / region.capitalize() / str(year)).as_posix()
        tiles_val = f"\n  - ".join([""] + args.tiles) if args.tiles else "[]"

        gen_yaml_config(molca_type, region, year, molca_script_home, molca_eds_dir, molca_result_dir,s2_grid_path, tiles_val, (output_path/molca_config_file_name).as_posix())
        
        # generate slurm script
        slurm_file_name=f"molca_{region.lower()}_{year}_utm.slurm"
        gen_slurm_script(molca_type, region, year, cineca_account,cineca_partition,cineca_mail_user,gisbase,molca_result_dir, molca_script_home, molca_config_file_name, (output_path/slurm_file_name).as_posix())