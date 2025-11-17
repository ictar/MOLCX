'''
 * @author QiongjieX
 * @email qiongjie.xu@polimi.it
 * @create date 2024-11-19 14:52:11
 * @modify date 2025-10-09 14:52:11
 * @desc Map of Land Cover Partial Agreement (MOLCOPA) generation
'''
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from grass.script import run_command, parse_command
import grass.script.array as garray
import numpy as np 
import pandas as pd
from collections import Counter, defaultdict
from colorama import Fore, Style

from utils.timing import timing, only_timing
from utils.visualization import vis_raster_class_dist
from utils.path import make_sure_dir_exist, check_files_exist
from utils.process_bar import print_progress_bar
from utils.string import divide_dss_multi_binary
from utils.unarchive import compress_to_tar_gz
from utils.raster_grass import remove_group_and_rasters, get_raster_auto_dtype, count_valid_pixels, export_raster_from_grassdb
from molcx.preprocess import *
from molcx.generator import molcx_generator
from config import consts

DEFAULT_LABEL_THRESHOLDS = {1: {'M': 2}, 'N-1': {'M': 3}}

     
def get_label_class(prob, multi_pixel_values, binary_pixel_values, label_codes, threshold, threshold_conf):
     M = threshold_conf['M']
     N = len(multi_pixel_values)
     if prob and N >= M and threshold > 0: # at least M maps have valid positive values (note that positive values indicate lc class while negative values indicate non-lc class)) 
          max_cls = max(prob, key=prob.get)  # class with maximum probability
          max_prob = prob[max_cls]
          if max_prob != 0 and max_prob >= threshold:  # check against threshold
               #print(f"[tid={tid}]Pixel ({r}, {c}) - Class {max_cls} with probability {max_prob} >= threshold {threshold}, set label band to {label_codes[max_cls]}")
               return label_codes[max_cls]  # set the label band to the class code
          else:
               return None
     else:
          return None

@only_timing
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
     label_codes = kws.get('label_codes', consts.MOLCA_Label_Codes)  # e.g., {'Forest': 1, 'Water': 2, ...}
     stat_dir = kws.get('stat_dir', '.')       # where to save pixel statistics (optional)
     skip_existing = kws.get('skip_existing', False) # whether to skip existing MOLCOPA outputs
     molcopa_dir = kws.get('molcopa_dir', None)
     binary_ds = kws.get('binary_ds')      # binary map names: same size/resolution
     label_thresholds = kws.get('label_threshold', DEFAULT_LABEL_THRESHOLDS) # If threshold is 1, it is similar to MOLCA.
     #label_thresholds = sorted(label_thresholds)  # sort thresholds for consistent output
     if 'N-1' not in label_thresholds:  # add N-1 agreement threshold if not present
          label_thresholds['N-1'] = {'M': 3} # N-1 agreement
     print(f"[tid={tid}] label_thresholds: {label_thresholds}")
     output_map_names = []
     molcopa_name = f"MOLCOPA_{tid}"
     used_eds = defaultdict(int)
               
     # Step 0. Set region. IMPORTANT!
     run_command("g.region", raster=region)
     
     # Step 1: Load data into arrays
     binary_maps, multi_maps = divide_dss_multi_binary(dss, binary_ds)
     print(f"[tid={tid}] binary_ds is {binary_ds}; binary_eds is {binary_maps}; multi_eds is {multi_maps}")
     
     # calculate the stats of used EDs
     # we only count the valid pixels (not NoData) in each ED
     used_eds = {ed: count_valid_pixels(ed, target_no_data) for ed in dss}
     
     # check if skip existing
     if skip_existing and molcopa_dir is not None:
          # check if all output files exist, including the compressed molcopa tiff and all label bands as well the count band
          label_band_names = [f"{molcopa_name}_label_threshold_{t}" if t != 'N-1' else f"{molcopa_name}_label_threshold_N-1" for t in label_thresholds.keys()]
          label_band_names.append(f"{molcopa_name}_label_majority")
          label_band_names.append(f"{molcopa_name}_mcm_count") # count band
          to_check_files = [os.path.join(molcopa_dir, f"{lb}.tif") for lb in label_band_names] + [os.path.join(molcopa_dir, f"{molcopa_name}.tif.tar.gz")]
          if check_files_exist(to_check_files):
               # all exist, skip
               print(f"{Fore.YELLOW}[tid={tid}] All MOLCOPA output files exist in {molcopa_dir}, skip MOLCOPA generation.{Style.RESET_ALL}")
               # we need to get output_map_names
               output_map_names = [f"{molcopa_name}_{cls}" for cls in label_codes.keys() if cls != 'No data'] + label_band_names # output map names including class bands and label bands plus count band
               return True, output_map_names, used_eds
          else:
               print(f"[tid={tid}] Some MOLCOPA output files do not exist in {molcopa_dir}, continue MOLCOPA generation.")
     
     multi_arrays = [garray.array(mapname=ds, null=target_no_data, dtype=get_raster_auto_dtype(ds)) for ds in multi_maps]
     binary_arrays = [garray.array(mapname=ds, null=target_no_data, dtype=get_raster_auto_dtype(ds)) for ds in binary_maps]
     
     class_names = list(label_codes.keys())
     if 'No data' in class_names: class_names.remove('No data')
     class_bands = {cls: garray.array(dtype="float32") for cls in class_names}
     
     # label bands in different scenarios
     label_bands = {}
     for t in label_thresholds.keys():
          b = garray.array(dtype="uint8")
          b[...] = target_no_data
          label_bands[t] = b
     # initialize a label band for majority agreement output
     major_label_band = garray.array(dtype="uint8")
     major_label_band[...] = target_no_data
     # initialize a band for number of multi-class EDs used
     N_band = garray.array(dtype="uint8")
     major_label_band[...] = target_no_data

     # auxiliary variables
     code_labels = {label_codes[cls]: cls for cls in class_names}  # reverse mapping for convenience
     neg_code_labels = {-label_codes[cls]: "Non_"+cls for cls in class_names}  # negative codes for non-classes

     rows, cols = multi_arrays[0].shape
     print(f"Loop to calculating MOLCOPA pixel by pixel, tid={tid}, rows={rows}, cols={cols}, class_names={class_names}")
     iter_i, iter_total = 0, rows*cols
     for r in range(rows):
          for c in range(cols):
               pixel_values = [int(m[r, c]) for m in multi_arrays if int(m[r, c]) != target_no_data] # ignore no-data values
               total = len(pixel_values)
               # Set number of multi-class EDs
               N_band[r,c] = total
               if total == 0:
                    # no valid pixel values, set all classes to target_no_data
                    for cls in class_names:
                         class_bands[cls][r, c] = target_no_data
                    #print(f"[DEBUG][tid={tid}]Pixel ({r}, {c}) has no valid multi-class values, set all classes to {target_no_data}")
                    iter_i+=1
                    #print_progress_bar(iter_i, iter_total, f"[tid={tid}]Calculate MOLCOPA:")
                    continue

               count = Counter(pixel_values)
               prob = {
                    cls: count.get(label_codes[cls], 0) / total
                    for cls in class_names
               } # initial P(c), if a class is not present, its probability is 0
               #print(f"[DEBUG][tid={tid}]Pixel ({r}, {c}) - Values(multi): {pixel_values}; Probabilities: {prob}")

               # Apply binary constraints
               binary_pixel_values = []
               for bidx, b in enumerate(binary_arrays):
                    val = b[r, c]
                    if val == target_no_data: # no data for this binary map, skip it
                         continue
                    if val not in label_codes.values() and -val not in label_codes.values():
                         raise Exception(f"[tid={tid}]Pixel ({r}, {c}) has invalid binary value {val} for map {binary_maps[bidx]}, expected one of {list(label_codes.values())}")
                    
                    binary_pixel_values.append(val) # ignore no-data values
                    # get the label from the code
                    label = code_labels[val] if val >= 0 else neg_code_labels[val]
                    if label.startswith('Non_'):
                         target_class = label.replace('Non_', '')
                         if prob.get(target_class, 0) > 0:
                              #print(f"[Non-xx Conflict detected] {label} v.s. {target_class} with {prob.get(target_class, 0)}")
                              # remove that class
                              prob.pop(target_class, None)
                    else:
                         target_class = label
                         if prob.get(target_class, 0) == 0:
                              #print(f"[xx Conflict detected] {label} v.s. {target_class} with {prob.get(target_class, 0)}")
                              prob = None
                              break
               # Now, we have the probabilities for each valid class. The probabilities will not be changed.
               # Write to output
               for cls in class_names:
                    if prob is None:
                         #print(f"[tid={tid}]Pixel ({r}, {c}) has no valid class {cls}, set to {target_no_data}")
                         class_bands[cls][r, c] = target_no_data
                    else:
                         if prob.get(cls, 0) == 0: # this class is not present
                              class_bands[cls][r, c] = target_no_data
                         else:
                              class_bands[cls][r, c] = prob[cls]
               
               # Set label bands for different thresholds
               for threshold, threshold_conf in label_thresholds.items():
                    cur_threshold = threshold
                    if threshold == 'N-1':
                         cur_threshold = (total - 1) / total  # N-1 agreement threshold, here, total is N
                         if cur_threshold <= 0: # no valid pixel values, set to target_no_data
                              label_bands[threshold][r, c] = target_no_data
                              continue
                    label_code = get_label_class(prob, pixel_values, binary_pixel_values, label_codes, cur_threshold, threshold_conf)
                    label_bands[threshold][r, c] = label_code if label_code is not None else target_no_data
               # Set majority agreement label band
               if prob is not None and len(pixel_values) >= 3:
                    best_class = max(prob, key=prob.get)  # class with maximum probability
                    # check if the best_class has probability > 0.5
                    if prob[best_class] > 0.5:
                         major_label_band[r, c] = label_codes[best_class]
                    else:
                         major_label_band[r, c] = target_no_data
               else:
                    major_label_band[r, c] = target_no_data
                    
               #if prob: print(f"[tid={tid}]Pixel ({r}, {c}) - Values(multi): {pixel_values}, Values(binary): {binary_pixel_values}; Probabilities: {prob}")

               iter_i+=1
               #print_progress_bar(iter_i, iter_total, f"[tid={tid}]Calculate MOLCOPA:")
                    
     # Save output bands
     print(f"[tid={tid}]Saving output bands to {molcopa_name}_#class...")
     class_band_names = []
     for cls, arr in class_bands.items():
          outname = f"{molcopa_name}_{cls}"
          arr.name = outname
          arr.write(mapname=outname, overwrite=True)
          print(f"Write {outname} (class={cls}) with shape {arr.shape} and dtype {arr.dtype}")
          # set null
          run_command("r.null", map=outname, null=target_no_data)
          class_band_names.append(outname)
          output_map_names.append(outname)
          
     # Save label band
     label_band_names = []
     for threshold, band in label_bands.items():
          outname = f"{molcopa_name}_label_threshold_{threshold}" if threshold != 'N-1' else f"{molcopa_name}_label_threshold_N-1"
          print(f"[tid={tid}]Saving label band to {outname}")#, stat: {np.unique(band, return_counts=True)}")
          band.name = outname
          band.write(mapname=outname, overwrite=True)
          # set null
          run_command("r.null", map=outname, null=target_no_data)
          label_band_names.append(outname)
          output_map_names.append(outname)

     # Save majority-based label band
     major_outname = f"{molcopa_name}_label_majority"
     print(f"[tid={tid}]Saving majority agreement label band to {major_outname}")#, stat: {np.unique(major_label_band, return_counts=True)}")
     major_label_band.name = major_outname
     major_label_band.write(mapname=major_outname, overwrite=True)
     run_command("r.null", map=major_outname, null=target_no_data)
     label_band_names.append(major_outname)
     output_map_names.append(major_outname)
     
     # Save N band
     N_outname = f"{molcopa_name}_mcm_count"
     print(f"[tid={tid}]Saving N band to {N_outname}")#, stat: {np.unique(N_band, return_counts=True)}")
     N_band.name = N_outname
     N_band.write(mapname=N_outname, overwrite=True)
     run_command("r.null", map=N_outname, null=target_no_data)
     label_band_names.append(N_outname)
     output_map_names.append(N_outname)

     if molcopa_dir is not None:
          make_sure_dir_exist(molcopa_dir)
          # firstly, create a group
          out_group = f"MOLCOPA_{tid}_group"
          run_command("i.group", group=out_group, subgroup=out_group, input=",".join(class_band_names))
          # then we can export all bands
          out_molcopa_path = os.path.join(molcopa_dir, f"{molcopa_name}.tif")
          run_command("r.out.gdal", input=out_group, output=out_molcopa_path, type="Float32", nodata=target_no_data, overwrite=True, flags='f', createopt=consts.DEFAULT_CREATEOPT_GRASS)
          # compress the tiff to .tar.gz to save space
          #compress_to_tar_gz(out_molcopa_path, out_molcopa_path+".tar.gz", remove_original=True)
          #print(f"[tid={tid}]Exported MOLCOPA to {out_molcopa_path} and compressed to {out_molcopa_path}.tar.gz")
          # remove the group and corresponding rasters to save space. If we have enough space, we can comment the following line
          remove_group_and_rasters(out_group, remove_rasters=True)
          # then, export each label band separately
          for lb in label_band_names:
               export_raster_from_grassdb(raster_map=lb, out_path=os.path.join(molcopa_dir, f"{lb}.tif"), target_no_data=target_no_data, color_rule_file=consts.MOLCA_Legend_Colormap_rule_path, createopt=consts.DEFAULT_CREATEOPT_GRASS)
     # output for debug
     if consts.LOG_LEVEL.upper() == 'DEBUG':
          for ds in dss:
               export_raster_from_grassdb(raster_map=ds, out_path=os.path.join(stat_dir, f"{ds}.tif"), target_no_data=target_no_data, color_rule_file=consts.MOLCA_Legend_Colormap_rule_path, createopt=consts.DEFAULT_CREATEOPT_GRASS)
            
     return True, output_map_names, used_eds

@timing
def MOLCOPA(rr_matcher_fpath, clsfied_rec_rule, ref_rec_rules, preprocessors, clsfied_column_name='CCI_location', ref_column_name='Existing_data_location', stat_dir=None, only_tiles=None, target_no_data=consts.DEFAULT_TARGET_NO_DATA, **kws):
     map_generator_params = {"target_no_data": target_no_data, "stat_dir": stat_dir, "molcopa_dir": kws.get("molcopa_dir", None),"binary_ds": kws["binary_ds"], "label_threshold": kws.get("label_threshold", DEFAULT_LABEL_THRESHOLDS), "skip_existing": kws.get("skip_existing", False)}
     return molcx_generator(
        rr_matcher_fpath, preprocessors,
        molcopa_generator, map_generator_params, ref_rec_rules, clsfied_rec_rule,
        clsfied_column_name, ref_column_name, stat_dir, only_tiles, **kws)