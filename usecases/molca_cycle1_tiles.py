import os,sys
root_dir = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, root_dir)
import yaml
import argparse
from config import consts
from utils import timing

from colorama import init as colorama_init
from colorama import Fore
from colorama import Style

colorama_init()

def load_configs(config_paths: list):
    """Load multiple configuration files from given paths and merge them."""
    merged_config = {}
    for config_path in config_paths:
        print(f"Loading configuration {config_path}")
        with open(config_path, "r") as f:
            config = yaml.safe_load(f)
            merged_config.update(config)
            
    return merged_config

@timing.timing
def MOLCA_cycle1_tiles(config_paths: list):
    # ------------- load configs -------------
    print(f"Loading configurations {config_paths}")
    config = load_configs(config_paths)
    # base configs
    base_config = config['base']
    region, year = base_config.get('region', ''), base_config.get('year', '')
    dst_crs_epsg= base_config['dst_crs_epsg'] if base_config.get('dst_crs_epsg') else consts.DEFAULT_CRS_EPSG_CODE
    if  base_config.get('num_workers'):
        consts.set_number_of_workers(base_config['num_workers'])
    parallel_method = base_config['parallel_method'] if base_config.get('parallel_method') else consts.METHOD_SERIAL 
    ignore_eds = base_config.get('ignore_eds', [])
    if base_config.get('log_level'):
        # in main process, set env for child processes/workers
        os.environ["MOLCX_LOG_LEVEL"] = base_config['log_level']
    binary_ds = base_config.get('binary_ds', [])
    if not binary_ds:
        # warning with yellow color
        print(f"{Fore.YELLOW}Warning: binary datasets are not specified!!{Style.RESET_ALL}")
    ref_rec_rules = base_config['reclassified_rules_dir']
    print(f"[BASIC CONIF] region: {region}; year: {year}; parallel method: {parallel_method} with {consts.NUM_WORKERS} workers; log level: {consts.LOG_LEVEL}; binary datasets: {binary_ds}")

    # input configs
    input_config = config['input']
    ref_data_dir =input_config['existing_products_dir']
    tif_name_type = input_config['tif_name_type']
    # output configs
    output_config = config['output']
    resdir = output_config['base_dir']
    matcher_csv = os.path.join(resdir, output_config['matcher_csv_name'])
    matcher_gpkg_file = os.path.join(resdir, output_config['matcher_gpkg_name'])
    stat_dir=os.path.join(resdir, output_config['stat_dir_name'])
    os.makedirs(resdir, exist_ok=True)
    ## dump configuration file to resdir
    with open(os.path.join(resdir, "config.yaml"), "w") as f:
        yaml.dump(config, f)
       
    # ------------- tile matching -------------
    matcher_config = config['matcher']
    geo_column_name=matcher_config["geo_column_name"]
    ref_column_name=matcher_config['ref_column_name']
    clsfied_column_name = matcher_config['clsfied_column_name']
    matcher_mode = matcher_config.get('mode', 'classified_reference_matcher').lower()
    if not matcher_config.get('skip', False):
        print(f"Start tile matching using Classified Reference Matcher {matcher_mode}...")
        if matcher_mode == 'classified_reference_matcher':
            from matcher.clsfied_ref_matcher import classified_reference_matcher
            clsfied_data_dir = matcher_config['clsfied_data_dir']
            classified_reference_matcher(clsfied_data_dir, ref_data_dir, matcher_csv, dst_file=matcher_gpkg_file, dst_crs=f"EPSG:{dst_crs_epsg}", clsfied_column_name=clsfied_column_name, geo_column_name=geo_column_name, ref_column_name=ref_column_name)
        elif matcher_mode == 's2_grid_reference_matcher':
            # Update in 20260114: support s2 grid reference matcher to meet UTM requirements
            from matcher.clsfied_ref_matcher import s2_grid_reference_matcher
            s2_grid_path = matcher_config['s2_grid_path']
            tile_resolution = matcher_config.get('tile_resolution', consts.DEFAULT_RESOLUTION)
            s2_grid_reference_matcher(s2_grid_path, ref_data_dir, matcher_csv, dst_gpkg=matcher_gpkg_file, geo_column_name=geo_column_name, origin_tile_id_column='Name', new_tile_id_column=clsfied_column_name,ref_column_name=ref_column_name, tile_resolution=tile_resolution)
    else:
        print("Skip tile matching")
    
    pre_steps = config['preprocessing_steps']
    # ------------- molcx generation -------------
    # molca
    if 'molca' in config:
        # read molca config
        molca_config = config['molca']
        use_match_gpkg = molca_config.get('use_match_gpkg', False)
        only_tiles = molca_config['handle_number_of_tiles']
        clsfied_rec_rule = molca_config.get('clsfied_rec_rule', None)
        skip_existing = molca_config.get('skip_existing', False) # default is False
        existing_tid_list_file = molca_config.get('existing_tid_list_file', "")
        # generate molca
        if not molca_config.get('skip', False):
            kws = {
                'preprocessors': pre_steps,
                'clsfied_column_name': clsfied_column_name,
                'ref_column_name': ref_column_name,
                'stat_dir': stat_dir,
                'only_tiles': only_tiles,
                'parallel_method': parallel_method,
                'ignore_eds': ignore_eds,
                'molca_dir': os.path.join(resdir, molca_config["export_molca_dir_name"]) if "export_molca_dir_name" in molca_config else None,
                'binary_ds': binary_ds,
                "tif_name_type": tif_name_type,
                "region": region,
                "year": year,
                "skip_existing": skip_existing,
                "existing_tid_list_file": existing_tid_list_file,
            }
            matcher_fpath = matcher_gpkg_file if use_match_gpkg else matcher_csv
            from molcx.molca import MOLCA
            res = MOLCA(matcher_fpath, clsfied_rec_rule, ref_rec_rules, **kws)
            print(f"Result: ", res)
        else:
            print("Skip MOLCA generation")
    
    # molco
    if 'molco' in config:
        molco_config = config['molco']
        only_tiles = molco_config['handle_number_of_tiles']
        clsfied_rec_rule = molco_config.get('clsfied_rec_rule', None)
        if not molco_config.get('skip', False):
            kws = {
                'preprocessors': pre_steps,
                'clsfied_column_name': clsfied_column_name,
                'ref_column_name': ref_column_name,
                'stat_dir': stat_dir,
                'only_tiles': only_tiles,
                'parallel_method': parallel_method,
                'ignore_eds': ignore_eds,
                'binary_ds': binary_ds,
                "tif_name_type": tif_name_type,
            }
            from molcx.molco import MOLCO
            res = MOLCO(matcher_csv, clsfied_rec_rule, ref_rec_rules, **kws)
            print(f"Result: ", res)
        else:
            print("Skip MOLCO generation")
        
    # molcopa    
    if 'molcopa' in config:
        molcopa_config = config['molcopa']
        use_match_gpkg = molcopa_config.get('use_match_gpkg', False)
        only_tiles = molcopa_config['handle_number_of_tiles']
        clsfied_rec_rule = molcopa_config.get('clsfied_rec_rule', None)
        skip_existing = molcopa_config.get('skip_existing', False) # default is False
        existing_tid_list_file = molcopa_config.get('existing_tid_list_file', "")
        if not molcopa_config.get('skip', False):
            kws = {
                'preprocessors': pre_steps,
                'clsfied_column_name': clsfied_column_name,
                'ref_column_name': ref_column_name,
                'stat_dir': stat_dir,
                'only_tiles': only_tiles,
                'parallel_method': parallel_method,
                'ignore_eds': ignore_eds,
                'molcopa_dir': os.path.join(resdir, molcopa_config["export_molcopa_dir_name"]) if "export_molcopa_dir_name" in molcopa_config else None,
                'binary_ds': binary_ds,
                "tif_name_type": tif_name_type,
                "region": region,
                "year": year,
                "skip_existing": skip_existing,
                "existing_tid_list_file": existing_tid_list_file,
            }
            if "label_threshold" in molcopa_config:
                kws['label_threshold'] = molcopa_config['label_threshold']
            matcher_fpath = matcher_gpkg_file if use_match_gpkg else matcher_csv
            from molcx.molcopa import MOLCOPA
            res = MOLCOPA(matcher_fpath, clsfied_rec_rule, ref_rec_rules, **kws)
            print(f"Result: ", res)
        else:
            print("Skip MOLCOPA generation")
    
    # validation
    
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Run MOLCX Generation for Cycle 1 Tiles with given configuration files')
    parser.add_argument('--config_paths', "-c", nargs='+', help='Paths to configuration files')
    args = parser.parse_args()
    MOLCA_cycle1_tiles(args.config_paths)