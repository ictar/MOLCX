import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import pandas as pd
from os.path import exists
from pathlib import Path
from tqdm import tqdm
import rasterio
from pyproj import Geod
import numpy as np
from collections import defaultdict

from config import consts
from utils.path import get_tid_by_molca_name, get_tid_by_esacci_ph2_name

# ------------------ Helper functions ------------------


tid_getters = {
    'MOLCA': get_tid_by_molca_name,
    'ESACCI_PH2': get_tid_by_esacci_ph2_name,
}
code2label_getters = {
    'MOLCA': consts.MOLCA_Code_Labels,
    'ESACCI_PH2': consts.ESACCI_PH2_Code_MOLCA_Labels,
}
# ------------------ Stats Functions ------------------
def ClfMap_N_pixels_grass(map_ptrn, stat_save_to, summary_save_to):
    """calculate cell counts for each class of all classified tiles for one specific location. It can be used for any classified maps, including HRLC and MOLCA. Ref: CINECA_processing_and_data\\MOA_stored\\MOA_N_pixels.py

    Args:
        map_ptrn (str): pattern of map name, used to seach maps in GRASS DB
        stat_save_to (str): path of the final static file, per tile
        summary_save_to (str): path of the final static file, summary
    """    
    from grass.script import run_command, parse_command
    # find all the maps in the grass db with specific pattern
    maps = list(parse_command("g.list", type="raster", pattern=map_ptrn).keys())
    
    stat_df = pd.DataFrame()
    if exists(stat_save_to):
        stat_df = pd.read_csv(stat_save_to, index_col=0)
        
    for mp in maps:
        mid = mp.split("-")[7] # mid here is the tile id
        if mid in stat_df:
            print(f"Skip {mid} because it has been handled before")
            continue
        
        mn = f"CP_{mid}_F_v2" # name of MOLCA
        run_command("g.region", raster=mp)
        map_counts =list(parse_command("r.stats", input=mn, flags='cl').keys()) # get number of pixel per class
        map_counts_df = pd.DataFrame(map_counts)
        map_counts_df = map_counts_df[0].str.replace("no data", "NoData")
        map_counts_df = map_counts_df.str.split(" ", expand=True)
        map_counts_df.columns = ['code', 'label', mid]
        map_counts_df[mid] = map_counts_df[mid].astype(int)
        map_counts_df = map_counts_df.set_index('label')
        map_counts_df = map_counts_df.drop(['code'], axis=1)
        map_counts_df = map_counts_df.T # row: a tile, column: land cover class
        stat_df = pd.concat([stat_df,map_counts_df])
    
    stat_df.to_csv(stat_save_to) # this file contains the valid pixel information per class and per tile
    
    # summary
    sum_df = stat_df.sum()
    sum_df.to_csv(summary_save_to) # this file contains the overall valid pixel information per class
    
    # calculate the ratio of the valid value: Proportion of classified map valid values = sum of all the pixels in classified map classes / sum of all the pixels in classified map classes and NoData
    total = sum_df.sum()
    ratio = (total-sum_df["NoData"]) / total
    print(f"#TotalPixel={total}, RatioOfInvalidPixel={ratio:.4f}") # overall valid ratio
 
def ClfMap_N_pixels_raw(map_dir, map_ptrn, stat_save_to, summary_save_to, get_mid_fn, code2label, skip_existing=True):
    """calculate cell counts for each class of all classified tiles for one specific location. It can be used for any classified maps, including HRLC and MOLCA. (pure python)
    Args:
        map_ptrn (str): pattern of map name, used to seach map files
        stat_save_to (str): path of the final static file, per tile
        summary_save_to (str): path of the final static file, summary
    """
    # get all files matching the patterns
    map_dir = Path(map_dir)
    file_paths = list(map_dir.rglob(map_ptrn))
    
    stat_df = pd.DataFrame()
    if os.path.exists(stat_save_to):
        stat_df = pd.read_csv(stat_save_to, index_col=0)
    
    skip_count = 0
    for fp in tqdm(file_paths, "Analyzing map file..."):
        mid = get_mid_fn(fp.name)
        if mid in stat_df.index and skip_existing:
            #print(f"Skip {mid} because if it has been handled before")
            skip_count += 1
            continue
        
        # read pixel data
        with rasterio.open(fp) as src:
            data = src.read(1)
            nodata_val = src.nodata
            # calculate the pixel frequency
            values, counts = np.unique(data, return_counts=True)
            # convert to dict
            counts_dict = dict(zip(values, counts))
                
            #convert to DataFrame and merge
            tmp_df = pd.DataFrame(counts_dict, index=[mid])
            stat_df = pd.concat([stat_df, tmp_df])
            
    print(f"There are {len(file_paths)} files in total. {skip_count} files are skipped.")
    # fill missing data and save
    stat_df = stat_df.fillna(0).astype(int)
    stat_df.to_csv(stat_save_to)
    
    # sum up and valid ratio calculation
    sum_df = stat_df.sum().reset_index()
    sum_df.columns = ['code', 'count'] # Rename for clarity
    sum_df['code'] = sum_df['code'].astype(int)
    sum_df['label'] = sum_df['code'].apply(lambda x: code2label.get(x,x))
    
    total = sum_df['count'].sum()
    if total > 0: sum_df['percentage'] = 100*sum_df['count'] / total
    else: sum_df['percentage'] = 0
    sum_df = sum_df.sort_values('code') # Ensure numeric/logical order
    sum_df.to_csv(summary_save_to, index=False)
    
    
    nodata_rows = sum_df[sum_df['label'].astype(str).str.contains("No Data", case=False)]
    nodata_count = nodata_rows['count'].sum()
    
    ratio = (total - nodata_count) / total if total > 0 else 0
    print(f"#TotalPixel={total}, RatioOfValidPixel={ratio:.4f}") # overall valid ratio

def _compute_pixel_area(rpath):
    with rasterio.open(rpath) as src:
        pixel_area_m2 = 0
        if src.crs.is_geographic and src.crs.to_epsg() == 4326:
            transform = src.transform
            width = transform.a
            height = -transform.e
            
            # 取一个像素中心点坐标（如左上角第一个像素）
            lon, lat = transform * (0.5, 0.5)
            
            # 创建该像素的四个角的坐标（在 degree）
            ul = (lon - width / 2, lat + height / 2)
            ur = (lon + width / 2, lat + height / 2)
            lr = (lon + width / 2, lat - height / 2)
            ll = (lon - width / 2, lat - height / 2)
            
            # 多边形计算面积（返回平方米）
            geod = Geod(ellps="WGS84")
            area, _ = geod.polygon_area_perimeter(
                [ul[0], ur[0], lr[0], ll[0]],
                [ul[1], ur[1], lr[1], ll[1]]
            )

            pixel_area_m2 = abs(area)
            
        else:
            profile = src.profile
            pixel_area_m2 = abs(profile['transform'][0] * profile['transform'][4])
          
        #print(f"每个像素面积（平方米）: {pixel_area_m2:.2f}")  
        return pixel_area_m2
    
# FIX in 2025.11.07: the incrementation of area stats was incorrect (not added up properly)
def compute_class_area(inputs):
    """
    Compute the area of each class in a list of classified raster files.
    Args:
        inputs (list): list of classified raster file paths.
    Returns:
        list of dict: each dict contains 'class', 'pixels', 'area_m2', 'area_ha'.
    """
    area_stats = defaultdict(lambda: {'class': None, 'pixels': 0, 'area_m2': 0.0, 'area_ha': 0.0})


    for ip in tqdm(inputs, desc="Compute class area"): # for each classified raster file
        pixel_area = _compute_pixel_area(ip)
        #print(f"Pixel area is {pixel_area}")
        with rasterio.open(ip) as src:
            data = src.read(1)
            mask = data != src.nodata
            unique, counts = np.unique(data[mask], return_counts=True)

            for cls, cnt in zip(unique, counts):
                cls = int(cls)
                if area_stats[cls]['class'] is None:
                    area_stats[cls]['class'] = cls
                area_stats[cls]['pixels'] += int(cnt)
                area_stats[cls]['area_m2'] += cnt * pixel_area
                area_stats[cls]['area_ha'] += cnt * pixel_area / 10000

    return sorted(area_stats.values(), key=lambda x: x['class'])

import matplotlib.pyplot as plt
import seaborn as sns
def plot_class_stats_by(df, by, y="area_ha", class_labels=None, title="Class Areas", ylabel="Area (ha, log scale)", log_scale=True, out_path=None):
    """
    Plot bar chart of class statistics by different thresholds.

    参数：
      df (pd.DataFrame): 包含列 ['class', 'pixels', 'area_m2', 'area_ha', 'threshold'] 的 DataFrame。
      class_labels (dict): 可选，将类别 ID 映射为可读名称，如 {1: "Forest", 2: "Water"}。
      title (str): 图标题。
      out_path (str): 如果给定，则保存图像为 PNG。
    """
    # replace class id with class name
    if class_labels:
        df["class_name"] = df["class"].map(class_labels)
    else:
        df["class_name"] = df["class"].astype(str)

    #print(df)
    # set seaborn theme
    sns.set_theme(style="whitegrid", font_scale=1.2)

    # create bar plot
    plt.figure(figsize=(20, 10))
    ax = sns.barplot(
        data=df,
        x="class_name",
        y=y,
        hue=by
    )

    # add value labels on bars
    for container in ax.containers:
        ax.bar_label(container, fmt="%.0f", label_type="edge", padding=3, fontsize=10)

    
    # set title and labels
    plt.title(title)
    plt.xlabel("Class")
    if log_scale:
        plt.yscale("log")
    plt.ylabel(ylabel)
    
    plt.xticks(rotation=45, ha='right')
    plt.tight_layout()

    # save or show
    if out_path:
        plt.savefig(out_path, dpi=300)
        print(f"Saved to {out_path}")
    else:
        plt.show()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Land Cover Maps Overview")
    parser.add_argument("--map_type", type=str, default="molca", help="Type of maps, it could be molca and so on")
    parser.add_argument("--map_dir", type=Path, help="Directory containing map files to be compared")
    parser.add_argument("--map_pattern", type=str, default="*", help="Pattern of map files, which used for search the files.")
    parser.add_argument("--out", type=Path, default=Path("stats_output"), help="Output directory")
    
    
    args = parser.parse_args()
    
    map_type = args.map_type.upper()
    get_mid_fn = tid_getters.get(map_type, None)
    if get_mid_fn is None:
        print(f"--map_type is invalid or missing. Currently support value: {list(tid_getters.keys())}")
        exit(-1)
    code2label = code2label_getters.get(map_type, None)
    if code2label is None:
        print(f"--map_type is invalid or missing. Currently support value: {list(code2label_getters.keys())}")
        exit(-1)

    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    stat_save_to = out_dir / "tid_pixel_counts_per_class.csv"
    summary_save_to = out_dir /   "overall_pixel_counts_per_class.csv"
          
    ClfMap_N_pixels_raw(args.map_dir, args.map_pattern, stat_save_to, summary_save_to, get_mid_fn, code2label=code2label, skip_existing=True)
    