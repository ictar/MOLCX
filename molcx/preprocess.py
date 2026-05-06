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