import os,sys
sys.path.extend([
    os.path.dirname(os.path.dirname(os.path.realpath(__file__))),
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
])
from pathlib import Path

import random
import grass.script as gs
from grass.script import vector as gvector
import pandas as pd

from utils.path import make_sure_dir_exist
from utils.file_iter import list_tif_files

from lm_utils import parse_args, load_legends
import lm_config as lmcfg

from utils.raster_grass import safe_import_tif_to_grass

def sample_map(mapinfo, points_vector_name, output_path, tile_band=1):
    raster_files = list_tif_files(mapinfo['tif_dir'])
    # 存储所有栅格值
    all_samples = []
    sample_count = 0
    # 对每个栅格文件进行采样
    for raster_file in raster_files:
        # 导入栅格文件
        raster_name = os.path.splitext(os.path.basename(raster_file))[0]
        safe_import_tif_to_grass(raster_file, raster_name, tile_band)
        # set region
        gs.run_command('g.region', raster=raster_name)
        # 对样本点进行采样
        temp_output = gs.read_command(
            "v.what.rast",
            map=points_vector_name,
            raster=raster_name,
            column="value",
            flags="p"  # 打印结果到控制台
        )

        # 解析采样结果
        for line in temp_output.strip().split("\n"):
            parts = line.split("|")
            if len(parts) == 2 and parts[1] != "*":  # 忽略无效值
                cat, value = parts
                all_samples.append({"cat": int(cat), "value": value})

    print(f"For map {mapinfo['name']}, we have {len(all_samples)} samples.")
    # 合并所有栅格采样结果
    df = pd.DataFrame(all_samples, columns=['cat', 'value'])

    # 保存为CSV
    df.to_csv(output_path, index=False)
    print(f"Sampling completed. Results saved to {output_path}")

def sampling(map_list, points_file, res_dir):
    make_sure_dir_exist(res_dir)
    sample_dfs = {}
    # 导入样本点
    vector_name = Path(points_file).stem
    gs.run_command("v.in.ogr", input=points_file, output=vector_name, overwrite=True)
     # 获取矢量属性表
    vector_data = gvector.vector_db_select(vector_name)
    columns, data = vector_data['columns'], vector_data['values']
    #print(columns, '\n', data)

    # 将数据转换为 Pandas DataFrame
    df = pd.DataFrame.from_dict(data, columns=columns, orient='index')
    # 确保 GeoJSON 文件中有 'cat' 列作为唯一标识
    #print(f"Columns of points file: {df.dtypes}, number of points: {df.shape}")
    if 'cat' not in df.columns:
        raise ValueError("GeoJSON 文件缺少 'cat' 列，请检查数据格式。")
    df = df.astype({'cat': 'int64'})
    # get samples For each dataset
    for mapinfo in map_list:
        output_path = os.path.join(res_dir, f"sample_{mapinfo['name']}.csv")
        if not os.path.exists(output_path):
            sample_map(mapinfo, vector_name, output_path, mapinfo.get('band', 1))
        else:
            print(f"Exist samples for map {mapinfo['name']}, skip it.")
        sdf = pd.read_csv(output_path)
        #TOTEST handle nodata for each map
        for nodata in mapinfo.get('nodatas', []):
            sdf['value'] = sdf['value'].replace(nodata, pd.NA)
        print(f"Number of samples for map {mapinfo['name']} is {sdf.shape[0]}")
        # drop duplicate rows
        sdf = sdf[sdf['value'] != '*'].drop_duplicates()
        # drop conflict rows which has the same cat but different values
        sdf = sdf.drop_duplicates(subset=['cat'], keep=False)
        print(f"After drop duplicates, number of samples is {sdf.shape[0]}")
        # join label
        map_legend = load_legends(mapinfo["legend_path"])
        map_legend = {int(k): v for k, v in map_legend.items()}
        sdf['label'] = sdf['value'].apply(lambda x: map_legend.get(int(x), "") if x is not pd.NA else "")
        sample_dfs[mapinfo['name']] = sdf
        
    # merge
    for map_name, sdf in sample_dfs.items():
        sdf.astype({'cat': 'int64'})
        df = df.merge(sdf[['cat', 'value', 'label']].rename(columns={'value': f'{map_name}_Class_Code', 'label': f'{map_name}_Label'}), on='cat', how="left")
        
    # save
    df.to_csv(os.path.join(res_dir, 'sample_final.csv'), index=False)

if __name__ == '__main__':
    args = parse_args()
    lmcfg.init_config(args.config)
    map_list = [m for m in lmcfg.Map_List if m.get('tif_dir')]
    #random.shuffle(map_list)
    sampling(map_list, lmcfg.Samples_File, lmcfg.Samples_Dir)