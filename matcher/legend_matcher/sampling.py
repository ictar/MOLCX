import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import pandas as pd

from utils.timing import only_timing
from utils.path import make_sure_dir_exist
from utils.file_iter import list_tif_files

from lm_utils import global_matching_consensus_graph_based, parse_args, load_legends
import lm_config as lmcfg

from utils.raster_grass import merge_tiles, sample_raster

def sample_map(mapinfo, points_file, output_path):
    raster_files = list_tif_files(mapinfo['tif_dir'])
    merge_raster = f"Merge_{mapinfo['name']}"
    # 合并多个栅格文件为一个栅格图层
    merge_tiles(raster_files, merge_raster)
    # 提取每个样本点在不同栅格图层中的值
    sample_raster(points_file, merge_raster, output_path)

def sampling(map_list, points_file, res_dir):
    make_sure_dir_exist(res_dir)
    sample_dfs = {}
    for mapinfo in map_list:
        output_path = os.path.join(res_dir, f'sample_{mapinfo['name']}.csv')
        sample_map(mapinfo, points_file, output_path)
        sample_dfs[mapinfo['name']] = pd.read_csv(output_path)
    # merge
    merged_df = None
    for map_name, sdf in sample_dfs.items():
        if merged_df is None:
            merged_df = sdf[['cat', 'value']].rename(columns={'value': f'{map_name}_value'})
        else:
            merged_df[f'{map_name}_value'] = sdf['value']
    # save
    merged_df.to_csv(os.path.join(res_dir, 'sample_final.csv'), index=False)

if __name__ == '__main__':
    args = parse_args()
    lmcfg.init_config(args.config)
    map_list = [m for m in lmcfg.Map_List if m.get('tif_dir')]
    sampling(map_list, lmcfg.Samples_File, lmcfg.Samples_Dir)