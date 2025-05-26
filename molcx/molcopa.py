'''
 * @author QiongjieX
 * @email qiongjie.xu@polimi.it
 * @create date 2024-11-19 14:52:11
 * @modify date 2024-11-19 14:52:11
 * @desc Map of Land Cover Partial Agreement (MOLCOPA) generation
'''
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from grass.script import run_command, parse_command
import grass.script.array as garray
import numpy as np 
import pandas as pd
from collections import Counter
from utils.timing import timing
from utils.visualization import vis_raster_class_dist
from molcx.preprocess import *
from molcx.generator import molcx_generator
from config import consts

def _divide_dss_multi_binary(dss, binary_ds_names):
     binaries, multis = [], []
     for dn in dss:
          is_binary = False
          for bn in binary_ds_names:
               if bn in dn:
                    is_binary = True
                    break
          if is_binary: binaries.append(dn)
          else: multis.append(dn)
     return binaries, multis
     
# TODO
def molcopa_generator(tid, dss, region, **kws):
     """MOLCOPA generation using GRASS GIS

     Args:
        tid (str): tile id
        dss (list): list of dataset name which have the same legend (multi-class+binary-class)
        region (str): region of interest
        kws:
            target_no_data: no data value (default -1)
            label_codes: dict of class label -> class code
            stat_dir: where to save temporary stats
            binary_ds: list of binary dataset names (label encoded as 'ClassA', 'Non-ClassA', etc.)
     """
     target_no_data = kws.get('target_no_data', -1)
     label_codes = kws.get('label_codes', {})  # e.g., {'Forest': 1, 'Water': 2, ...}
     stat_dir = kws.get('stat_dir', '.')       # where to save pixel statistics (optional)
     binary_ds = kws.get('binary_ds', [])      # binary map names: same size/resolution
     output_map_names = []
     cp_name, molcopa_name = f"MOLCOPA_{tid}", f"MOLCOPA_{tid}_F"
     
     # Step 0. Set region
     run_command("g.region", raster=region)
     
     # Step 1: Load data into arrays
     binary_maps, multi_maps = _divide_dss_multi_binary(dss, binary_ds)
     if consts.LOG_LEVEL == 'DEBUG':
          print(f"[tid={tid}] binary_eds is {binary_maps}; multi_eds is {multi_maps}")
          
     multi_arrays = [garray.array(name=ds) for ds in multi_maps]
     binary_arrays = [garray.array(name=ds) for ds in binary_maps]
     
     rows, cols = multi_arrays[0].shape
     class_names = list(label_codes.keys())
     class_bands = {cls: garray.array(dtype="float32") for cls in class_names}

     for r in range(rows):
          for c in range(cols):
               pixel_values = [int(m[r, c]) for m in multi_arrays]
               total = len(pixel_values)
               count = Counter(pixel_values)
               prob = {
                    cls: count.get(label_codes[cls], 0) / total
                    for cls in class_names
               } # initial P(c)

               # Apply binary constraints
               conflict = False
               for b in binary_arrays:
                    val = b[r, c]
                    if val == target_no_data:
                         continue
                    label = str(val)
                    if label.startswith('Non_'):
                         c = label.replace('Non_', '')
                         if prob.get(c, 0) > 0:
                              # remove that class
                              prob.pop(c, None)
                    else:
                         c = label
                         if prob.get(c, 0) == 0:
                              prob = None
                              break

              # Write to output
               for cls in class_names:
                    if prob is None:
                         class_bands[cls][r, c] = target_no_data
                    else:
                         class_bands[cls][r, c] = prob.get(cls, target_no_data)
                    
     # Save output bands
     output_map_names = []
     for cls, arr in class_bands.items():
          outname = f"{molcopa_name}_{cls}"
          arr.name = outname
          arr.write(overwrite=True)
          # set null
          run_command("r.null", map=outname, null=target_no_data)
          output_map_names.append(outname)

     # output for debug
     if consts.LOG_LEVEL == 'DEBUG':
          # firstly, create a group
          out_group = f"MOLCOPA_{tid}_group"
          run_command("i.group", group=out_group, subgroup=out_group, input=",".join(output_map_names))
          # then we can export all bands
          run_command("r.out.gdal", input=out_group, output=os.path.join(stat_dir, f"MOLCOPA_{tid}.tif"), type="Byte", nodata=target_no_data, overwrite=True, flags='f')
          for ds in dss:
               run_command("r.out.gdal", input=ds, output=os.path.join(stat_dir, f"{ds}.tif"), nodata=target_no_data, overwrite=True, flags='f')
            
     return True, output_map_names

@timing
def MOLCOPA(rr_matcher_fpath, clsfied_rec_rule, ref_rec_rules, preprocessors, clsfied_column_name='CCI_location', ref_column_name='Existing_data_location', stat_dir=None, only_tiles=None, target_no_data=consts.DEFAULT_TARGET_NO_DATA, **kws):
     map_generator_params = {"target_no_data": target_no_data, "stat_dir": stat_dir}
     return molcx_generator(
        rr_matcher_fpath, preprocessors,
        molcopa_generator, map_generator_params, ref_rec_rules, clsfied_rec_rule,
        clsfied_column_name, ref_column_name, stat_dir, only_tiles, **kws)