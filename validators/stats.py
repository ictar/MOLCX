import pandas as pd
from os.path import exists
from tqdm import tqdm

def ClfMap_N_pixels(map_ptrn, stat_save_to, summary_save_to):
    """calculate cell counts for each class of all classified tiles for one specific location. It can be used for any classified maps, including HRLC and MOLCA. Ref: CINECA_processing_and_data\\MOA_stored\\MOA_N_pixels.py

    Args:
        map_ptrn (str): pattern of map name, used to seach maps in GRASS DB
        stat_save_to (str): path of the final static file, per tile
        summary_save_to (str): path of the final static file, summary
    """    
    from grass.script import run_command, parse_command
    maps = list(parse_command("g.list", type="raster", pattern=map_ptrn).keys())
    
    stat_df = pd.DataFrame()
    if exists(stat_save_to):
        stat_df = pd.read_csv(stat_save_to, index_col=0)
        
    for mp in maps:
        mid = mp.split("-")[7]
        if mid in stat_df:
            print(f"Skip {mid} because it has been handled before")
            continue
        
        mn = f"CP_{mid}_F_v2"
        run_command("g.region", raster=mp)
        map_counts =list(parse_command("r.stats", input=mn, flags='cl').keys())
        map_counts_df = pd.DataFrame(map_counts)
        map_counts_df = map_counts_df[0].str.replace("no data", "NoData")
        map_counts_df = map_counts_df.str.split(" ", expand=True)
        map_counts_df.columns = ['code', 'label', mid]
        map_counts_df[mid] = map_counts_df[mid].astype(int)
        map_counts_df = map_counts_df.set_index('label')
        map_counts_df = map_counts_df.drop(['code'], axis=1)
        map_counts_df = map_counts_df.T
        stat_df = pd.concat([stat_df,map_counts_df])
    
    stat_df.to_csv(stat_save_to)
    
    # summary
    sum_df = stat_df.sum()
    sum_df.to_csv(summary_save_to)
    
    # calculate the ratio of the valid value: Proportion of classified map valid values = sum of all the pixels in classified map classes / sum of all the pixels in classified map classes and NoData
    total = sum_df.sum()
    ratio = (total-sum_df["NoData"]) / total
    print(f"#TotalPixel={total}, RatioOfInvalidPixel={ratio:.4f}")
    

import rasterio
from pyproj import Geod
import numpy as np
from collections import defaultdict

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
    # Example usage
    from pathlib import Path
    base_path = Path(r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Cycle1_processing\MOLCA\Africa_2019_UTM\Results_with_GISD30_new_rule")
    raster_files = list(base_path.rglob("MOLCA_*.tif"))
    print(f"Found {len(raster_files)} raster files.")
    for rf in raster_files:
        stats = compute_class_area([rf])
        stats_df = pd.DataFrame(stats)
        print(stats_df)
        molca_name = rf.stem
        stats_df.to_csv(base_path / f"{molca_name}_class_area_stats.csv", index=False)
        plot_class_stats_by(stats_df, by="class", y="area_ha", title="Class Area Distribution", out_path=base_path / f"{molca_name}_class_area_distribution.png")