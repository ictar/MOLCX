import os
from colorama import Fore, Style

from grass.script import run_command, parse_command
import preprocessors # DO NOT DELETE IT! It makes sure all the preproceesors registered. 
from preprocessors.decorator import PREPROCESSING_REGISTRY
from utils.raster_grass import grass_temp_region

def reclassification(in_ds, out_ds, rule_path):
    run_command("r.reclass", input=in_ds, rules= rule_path, output=out_ds, overwrite=True)
    print(parse_command("r.category", map=out_ds))

def simple_data_harmonization(in_ds, out_ds, rec_out_ds, rule_path, region_ref=None):
    """Data Harmonization for a single tile (Simple Version)

    Args:
        in_ds (str): name of the dataset to be imported
        out_ds (str): name of the output dataset
        rec_out_ds (str): name of the reclasified dataset
        rule_path (str): path of the reclassification rule file
        region_ref(str): name of the reference region
    """
    if region_ref:
        #set the region according to the classified (i.e., cci) tile
        run_command("g.region", raster=region_ref)
    #import tiles of classified data (i.e., CCI HRLC) with the original name    
    run_command("r.import", input=in_ds, output=out_ds, overwrite=True)
    #read the rules from the folder of rules
    reclassification(out_ds, rec_out_ds, rule_path)

def default_null_setter(in_map):
    """
    Args:
        inp (str): Name of raster map for which to edit null values
    """
    run_command("g.region", raster=in_map)
    #set 0, 255, -999 to null 
    run_command("r.null", map=in_map, setnull=(0,255,-999))
    print("null command runs for map", in_map)
    
def batch_data_harmonization(ds_name, ds_tiles, region_ref, out_ds, rec_out_ds, rule_path,null_setter=default_null_setter):
    """Data Harmonization for a specific dataset with multiple tiles (Batch Version) with null set

    Args:
        ds_name (str): dataset name
        ds_tiles (pandas.DataFrame): information of the dataset tiles
        region_ref (str): name of the reference data used for set the region
        out_ds (str): name of the mergging output
        rec_out_ds (str): name of the reclassified mergging output
        rule_path (str): path of the reclassification rule file
        null_setter (func): a function which set null for a map
    """    
    #1. HRLC import and reprojection. Prior to importing data into the GRASS GIS database, its default CRS was set to WGS84 CRS. Then, the datasets were imported and automatically reprojected if their source CRS was not WGS84. 
    merging_tiles=[]
    for i in range(len(ds_tiles)):
        inp=ds_tiles.iloc[i,0]
        #define the name of the imported raster as region_year_dataset_tile_id_counter
        outp=f"{out_ds}_{i}"
        #set the region according to the reference data
        run_command("g.region", raster=region_ref)
        #import existing data 
        #it is necessary to use exception pass here because in some cases raster is empty (only nan values). This happens for GHS raster and GSW because sometimes they show only class of interest with valid number and all the other classes with nan. Therefore we can fix this by creating new raster with 0 (which is value for other classes)
        try:
            run_command("r.import", input=inp, output=outp, extent='region', overwrite=True)
        except:
            run_command("r.mapcalc", expression=outp+"=0", overwrite=True)
            
        print(outp)
        merging_tiles.append(outp)
        print(merging_tiles)
        
    #2. Tile clipping/mergging. The extent and resolution of the imported non-reference data tiles were adjusted to the ones of reference tiles. These non-reference tiles were clipped or merged to match the extent of the reference tile.
    run_command("g.region", raster=merging_tiles)
    
    if len(merging_tiles)>1:
        run_command("r.patch", input=merging_tiles, output=out_ds, overwrite=True)
    else:
        run_command("g.rename", raster=(merging_tiles[0],out_ds), overwrite=True)
    
    null_setter(out_ds)
    
    #3. Reclassification to MOLCA legend. The non-reference tiles were reclassified in accordance with the MOLCA target legend, following reclassification rules.
    reclassification(out_ds, rec_out_ds, rule_path)

def preprocess_dataset(ins, steps, global_params):
    outs = None
    for step in steps:
        step_name = step["name"]
        params = step.get("params", {})
        params.update(global_params)
        print(f"{Fore.CYAN} [PRE-PROCESS] #{os.getpid()} {step_name} {Style.RESET_ALL} on {ins} with parameters {params}")
        processing_func = PREPROCESSING_REGISTRY[step_name]
        outs = processing_func(ins, **params)
        if outs:
            ins = outs
    return outs

def preprocess_dataset_with_temp_region(ins, steps, global_params):
    print(Fore.BLUE + f"[BEGIN PRE-PROCESS #{os.getpid()}]" + Style.RESET_ALL)
    with grass_temp_region():  # Use an independent temporary region for each process
        preprocess_dataset(ins, steps, global_params)
    print(Fore.BLUE + f"[END PRE-PROCESS #{os.getpid()}]" + Style.RESET_ALL)
    
if __name__ == '__main__':
    pass