'''
 * @author QiongjieX
 * @email qiongjie.xu@polimi.it
 * @create date 2024-11-19 14:52:11
 * @modify date 2024-11-19 14:52:11
 * @desc Map of Land Cover Partial Agreement (MOLCOPA) generation
'''
import grass.script as gs
from grass.script import run_command, parse_command
import os
import numpy as np 
import pandas as pd
from utils import timing
from MOLCAP.molcx.generator import molcx_generator

# TODO
def molcpa_generator(tid, dss):
     output_map_names = []
     cat_vals = set()
     #1. Thematic Layer Extraction. For each ED, generate a mask (binary) layer for each category
     for ds in dss:
          # get category values
          cat_val_list = parse_command('r.stats', input=ds, flags='n', separator=',').keys()
          cat_vals.update(cat_val_list)
          for cat in cat_val_list:
               # name of thematic mask layer for category {cat}
               out_mask_name = f'{ds}_MASK_CAT_{cat}'
               gs.mapcalc(f"{out_mask_name} = if({ds} == {cat}, 1, 0)", overwrite=True)
               output_map_names.append(out_mask_name)

     print("Code of categories:", cat_vals)

     #2. Extration of Class Probabilities. For each category, add all mask layers corresponding to this category, and then divided by the number of ED used to generate a thematic layer. (r.mapcalc)
     for cat in cat_vals:
          dss_per_cat = list(parse_command("g.list", type="raster", pattern=f"*{tid}*_MASK_CAT_{cat}").keys())
          M = len(dss_per_cat)
          if M == 0:
               print(f"No map for category {cat} for tile {tid}")
               continue
          sum_expression = "+".join(dss_per_cat)
          out_prob_name = f'MOLCOPA_PROB_CAT_{cat}_{tid}'
          gs.mapcalc(f"{out_prob_name} = ({sum_expression})/{M}", overwrite=True)
          output_map_names.append(out_prob_name)

          #3.1 Extraction of MOLCA. For each thematic layer, multiple the class code to get a layer with exact class value instead of a binary one. 
          out_cat_mask_name = f'MOLCOPA_CAT_{cat}_{tid}'
          gs.mapcalc(f"{out_cat_mask_name} = if({out_prob_name} == 1, {cat}, 0)", overwrite=True)
          output_map_names.append(out_cat_mask_name)

     #3.2 Then, add all generated thematic layers. Note that now 0 means null.
     out_molca_name = f"MOLCA_{tid}"
     dss_per_tile = list(parse_command("g.list", type="raster", pattern=f"MOLCOPA_CAT_*_{tid}").keys())
     sum_expression = "+".join(dss_per_tile)
     gs.mapcalc(f"{out_molca_name} = {sum_expression}", overwrite=True)
     output_map_names.append(out_molca_name)

     #4. Combine class probabilities and molca to generate the final MOLCOPA
     out_molcopa_name = f"MOLCOPA_{tid}"
     mpc_per_tile = list(parse_command("g.list", type="raster", pattern=f"MOLCOPA_PROB_CAT_*_{tid}").keys())
     # Create a virtual raster table (VRT) from the list of raster layers
     vrt_file = "temp_molcopa.vrt"
     gs.run_command('gdalbuildvrt', output=vrt_file, input=mpc_per_tile)
     # Export the VRT to a GeoTIFF file with multiple bands
     gs.run_command('gdal_translate', src_dataset=vrt_file, dst_dataset=out_molcopa_name, format='GTiff')

     output_map_names.append(out_molcopa_name)

     return True, output_map_names

@timing
def MOLCOPA(rr_matcher_fpath, clsfied_rec_rule, ref_rec_rules, preprocessors, clsfied_column_name='CCI_location', ref_column_name='Existing_data_location', stat_dir=None, only_tiles=None):
     map_generator_params = {}
     return molcx_generator(
        rr_matcher_fpath, preprocessors,
        molcpa_generator, map_generator_params, ref_rec_rules, clsfied_rec_rule,
        clsfied_column_name, ref_column_name, stat_dir, only_tiles)