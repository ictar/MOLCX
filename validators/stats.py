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
 
def ClfMap_N_pixels_raw(map_dir, map_ptrn, out_dir, get_mid_fn, code2label, skip_existing=True, nodata=255):
    """calculate cell counts for each class of all classified tiles for one specific location. It can be used for any classified maps, including HRLC and MOLCA. (pure python)
    Args:
        map_ptrn (str): pattern of map name, used to seach map files
        stat_save_to (str): path of the final static file, per tile
        summary_save_to (str): path of the final static file, summary
    """
    from shapely.geometry import box
    import geopandas as gpd
    from rasterio.warp import transform_bounds
    from utils.visualization import plot_tile_metric_distribution

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stat_save_to = out_dir / "tid_pixel_counts_per_class.csv"
    summary_save_to = out_dir /   "overall_pixel_counts_per_class.csv"
    
    # get all files matching the patterns
    map_dir = Path(map_dir)
    file_paths = list(map_dir.rglob(map_ptrn))
    
    stat_df = pd.DataFrame()
    #if os.path.exists(stat_save_to):
    #    stat_df = pd.read_csv(stat_save_to, index_col=0)
    
    skip_count = 0
    class_columns = set() # column names about the classes
    tile_geoms = {}
    for fp in tqdm(file_paths, "Analyzing map file..."):
        mid = get_mid_fn(fp.name)
        
        with rasterio.open(fp) as src:
            # 1. Read bounds/geometry (this is fast)
            bounds = src.bounds
            if src.crs is not None and src.crs != 'EPSG:4326':
                try:
                    left, bottom, right, top = transform_bounds(src.crs, 'EPSG:4326', bounds.left, bounds.bottom, bounds.right, bounds.top)
                except Exception as e:
                    print(f"Warning: could not reproject bounds for {fp.name}: {e}")
                    left, bottom, right, top = bounds.left, bounds.bottom, bounds.right, bounds.top
            else:
                left, bottom, right, top = bounds.left, bounds.bottom, bounds.right, bounds.top
            tile_geoms[mid] = box(left, bottom, right, top)
            
            # 2. Skip pixel reading if already exists in cache
            if mid in stat_df.index and skip_existing:
                skip_count += 1
                continue
                
            # 3. Read pixel data (only if not skipped)
            data = src.read(1)
            # calculate the pixel frequency
            values, counts = np.unique(data, return_counts=True)
            # Convert keys to standard str representation of int to prevent mixed types (like numpy uint8 vs str)
            counts_dict = {str(int(k)): int(v) for k, v in zip(values, counts)}
            class_columns.update(counts_dict.keys())
                
            # convert to DataFrame and merge
            stat_df = pd.concat([stat_df, pd.DataFrame(counts_dict, index=[mid])])
            
    print(f"There are {len(file_paths)} files in total. {skip_count} files are skipped. We have classes {class_columns} in total.")
    # fill missing data and save
    stat_df = stat_df.fillna(0).astype(int)
    
    # drop duplicate indices, keeping the last one (newly calculated)
    stat_df = stat_df.loc[~stat_df.index.duplicated(keep='last')]
    
    # calculate pixel sum (by considering all the valid classes)
    class_columns = list(class_columns)
    if len(class_columns) == 0:
        class_columns = [c for c in stat_df.columns if c not in ('pixel_sum', 'tile_id')]
    
    total_all = stat_df[class_columns].sum().sum() # total sum of all input files
    stat_df['pixel_sum'] = stat_df[class_columns].sum(axis=1)
    # save for further analysis
    stat_df.to_csv(stat_save_to)
    
    # sum up and valid ratio calculation using compute_class_area
    area_stats = compute_class_area(file_paths)
    sum_df = pd.DataFrame(area_stats)
    sum_df.rename(columns={'class': 'code', 'pixels': 'count'}, inplace=True)
    sum_df['code'] = sum_df['code'].astype(int)
    sum_df['label'] = sum_df['code'].apply(lambda x: code2label.get(x, x))
    
    total_valid = sum_df['count'].sum()
    if total_valid > 0:
        sum_df['percentage'] = 100 * sum_df['count'] / total_valid
    else:
        sum_df['percentage'] = 0
        
    sum_df = sum_df.sort_values('code')
    sum_df.to_csv(summary_save_to, index=False)
    
    # Calculate valid pixel ratio using total count (including nodata) from stat_df
    ratio = total_valid / total_all if total_all > 0 else 0
    print(f"#TotalPixel={total_all}, RatioOfValidPixel={ratio:.4f}") # overall valid ratio

    # Generate tile-level GeoPackage with class counts and ratios
    gdf_data = []
    for mid in stat_df.index: # for each tile
        if mid not in tile_geoms:
            continue
        row = stat_df.loc[mid]
        total_pixels = int(row['pixel_sum'])
        
        # Look up nodata column robustly using string representation
        nodata_col = str(nodata)
        nodata_count = int(row.get(nodata_col, 0))
        valid_pixels = total_pixels - nodata_count
        
        valid_ratio = valid_pixels / total_pixels if total_pixels > 0 else 0.0
        nodata_ratio = nodata_count / total_pixels if total_pixels > 0 else 0.0
        
        tile_prop = {
            'tile_id': str(mid),
            'total_pixels': total_pixels,
            'valid_pixels': valid_pixels,
            'nodata_pixels': nodata_count,
            'valid_ratio': valid_ratio,
            'nodata_ratio': nodata_ratio,
            'geometry': tile_geoms[mid]
        }
        
        for col in class_columns:
            try:
                code = int(col)
            except ValueError:
                continue
            
            if code == nodata:
                continue
                
            label = code2label.get(code, str(code))
            pixel_count = int(row[col])
            
            tile_prop[f'px_cnt_{label}'] = pixel_count
            tile_prop[f'px_ratio_{label}'] = pixel_count / total_pixels if total_pixels > 0 else 0.0
            
        gdf_data.append(tile_prop)
        
    if len(gdf_data) > 0:
        gdf = gpd.GeoDataFrame(gdf_data, crs='EPSG:4326')
        gpkg_path = out_dir / "tile_stats.gpkg"
        gdf.to_file(gpkg_path, layer="tile_stats", driver="GPKG")
        print(f"Saved tile-level statistics GeoPackage to {gpkg_path}")
        
        # Generate spatial distribution plots
        plot_dir = out_dir / "distribution_plots"
        plot_dir.mkdir(parents=True, exist_ok=True)
        
        plot_tile_metric_distribution(
            gdf, 
            'valid_ratio', 
            'Overall Valid Pixel Ratio per Tile', 
            plot_dir / "overall_valid_ratio.png"
        )
        
        plot_tile_metric_distribution(
            gdf, 
            'nodata_ratio', 
            'Overall NoData Pixel Ratio per Tile', 
            plot_dir / "overall_nodata_ratio.png"
        )
        
        for col in gdf.columns:
            if col.startswith('px_ratio_'):
                label = col.replace('px_ratio_', '')
                plot_tile_metric_distribution(
                    gdf, 
                    col, 
                    f'{label} Pixel Ratio per Tile', 
                    plot_dir / f"class_ratio_{label}.png"
                )

def _compute_pixel_area(rpath):
    with rasterio.open(rpath) as src:
        pixel_area_m2 = 0
        if src.crs is not None and src.crs.is_geographic: # in degree
            transform = src.transform
            width = transform.a
            height = -transform.e
            
            # get the center pixel coordinates
            lon, lat = transform * (src.width / 2, src.height / 2)
            
            # create the four corner coordinates of the pixel (in degree)
            ul = (lon - width / 2, lat + height / 2)
            ur = (lon + width / 2, lat + height / 2)
            lr = (lon + width / 2, lat - height / 2)
            ll = (lon - width / 2, lat - height / 2)
            
            # compute the area of the polygon (in square meters)
            geod = Geod(ellps="WGS84")
            area, _ = geod.polygon_area_perimeter(
                [ul[0], ur[0], lr[0], ll[0]],
                [ul[1], ur[1], lr[1], ll[1]]
            )

            pixel_area_m2 = abs(area)
            
        else:
            profile = src.profile # in projected coordinate system, pixel area is constant
            pixel_area_m2 = abs(profile['transform'][0] * profile['transform'][4])
          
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


def compute_landscape_ecology_metrics(raster_path, code2label):
    """
    Compute landscape ecology metrics for a single raster file.
    Args:
        raster_path (str/Path): path to the raster file.
        code2label (dict): dictionary mapping class codes to labels.
    Returns:
        dict: containing landscape-level metrics (SHDI, SIDI, SHEI)
              and class-level metrics (NP, PD, MPS_ha, LPI, Coherence).
    """
    from scipy.ndimage import label
    
    with rasterio.open(raster_path) as src:
        data = src.read(1)
        nodata_val = src.nodata
        pixel_area = _compute_pixel_area(raster_path)  # in m2
        pixel_area_ha = pixel_area / 10000.0

    mask = data != nodata_val
    total_valid_pixels = np.sum(mask)
    if total_valid_pixels == 0:
        return {}

    total_area_ha = total_valid_pixels * pixel_area_ha

    # Calculate unique classes and counts
    classes, counts = np.unique(data[mask], return_counts=True)
    probs = counts / total_valid_pixels

    # Landscape-level metrics
    shdi = -np.sum(probs * np.log(probs + 1e-10))
    sidi = 1 - np.sum(probs ** 2)
    shei = shdi / np.log(len(classes)) if len(classes) > 1 else 0.0

    metrics = {
        'total_valid_pixels': int(total_valid_pixels),
        'total_area_ha': float(total_area_ha),
        'SHDI': float(shdi),
        'SIDI': float(sidi),
        'SHEI': float(shei)
    }

    # Class-level metrics
    for cls, count in zip(classes, counts):
        cls = int(cls)
        cls_name = code2label.get(cls, str(cls))

        cls_mask = data == cls
        cls_area_ha = count * pixel_area_ha

        # Label connected components (8-connectivity)
        labeled, num_patches = label(cls_mask, structure=np.ones((3, 3)))

        # Mean Patch Size (MPS) in hectares
        mps_ha = cls_area_ha / num_patches if num_patches > 0 else 0.0

        # Patch Density (PD) per 100 hectares of total land area
        pd = (num_patches / total_area_ha) * 100.0 if total_area_ha > 0 else 0.0

        # Largest Patch Index (LPI) - % of total landscape area of the largest patch of the class
        if num_patches > 0:
            patch_sizes = np.bincount(labeled.ravel())
            # index 0 is background
            largest_patch_pixels = np.max(patch_sizes[1:]) if len(patch_sizes) > 1 else 0
            lpi = (largest_patch_pixels * pixel_area_ha / total_area_ha) * 100.0 if total_area_ha > 0 else 0.0
        else:
            lpi = 0.0

        # Local Coherence: average fraction of 8-neighbors of a pixel sharing the same class
        cls_coherence = 0.0
        if count > 0:
            matches = np.zeros_like(data, dtype=float)
            valid_neighbors = np.zeros_like(data, dtype=float)

            offsets = [(-1,-1), (-1,0), (-1,1), (0,-1), (0,1), (1,-1), (1,0), (1,1)]
            for dy, dx in offsets:
                shifted_mask = np.roll(np.roll(mask, dy, axis=0), dx, axis=1)
                # Avoid wrap-around
                if dy > 0:
                    shifted_mask[:dy, :] = False
                elif dy < 0:
                    shifted_mask[dy:, :] = False
                if dx > 0:
                    shifted_mask[:, :dx] = False
                elif dx < 0:
                    shifted_mask[:, dx:] = False

                shifted_data = np.roll(np.roll(data, dy, axis=0), dx, axis=1)

                valid_overlap = cls_mask & shifted_mask
                matches += (data == shifted_data) & valid_overlap
                valid_neighbors += valid_overlap

            coherence = np.divide(matches, valid_neighbors, out=np.zeros_like(matches), where=valid_neighbors > 0)
            cls_coherence = np.mean(coherence[cls_mask]) if np.any(cls_mask) else 0.0

        metrics[f'class_{cls_name}_NP'] = int(num_patches)
        metrics[f'class_{cls_name}_PD'] = float(pd)
        metrics[f'class_{cls_name}_MPS_ha'] = float(mps_ha)
        metrics[f'class_{cls_name}_LPI'] = float(lpi)
        metrics[f'class_{cls_name}_Coherence'] = float(cls_coherence)

    return metrics


def ClfMap_Landscape_Metrics_raw(map_dir, map_ptrn, stat_save_to, get_mid_fn, code2label, skip_existing=True):
    """
    Calculate landscape ecology metrics for all classified tiles in a directory and save to a CSV file.
    """
    map_dir = Path(map_dir)
    file_paths = list(map_dir.rglob(map_ptrn))

    stat_df = pd.DataFrame()
    if os.path.exists(stat_save_to):
        stat_df = pd.read_csv(stat_save_to, index_col=0)

    skip_count = 0
    for fp in tqdm(file_paths, "Calculating landscape metrics..."):
        mid = get_mid_fn(fp.name)
        if mid in stat_df.index and skip_existing:
            skip_count += 1
            continue

        try:
            metrics = compute_landscape_ecology_metrics(fp, code2label)
            if not metrics:
                continue
            tmp_df = pd.DataFrame(metrics, index=[mid])
            stat_df = pd.concat([stat_df, tmp_df])
        except Exception as e:
            print(f"Error processing {fp.name}: {e}")
            import traceback
            traceback.print_exc()

    print(f"There are {len(file_paths)} files in total. {skip_count} files are skipped.")
    stat_df = stat_df.fillna(0)
    stat_df.to_csv(stat_save_to)
    print(f"Landscape metrics saved to {stat_save_to}")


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
    parser.add_argument("--run_landscape_metrics", action="store_true", help="Calculate landscape ecology metrics")
    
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
    
    if args.run_landscape_metrics:
        stat_save_to = out_dir / "landscape_ecology_metrics.csv"
        ClfMap_Landscape_Metrics_raw(args.map_dir, args.map_pattern, stat_save_to, get_mid_fn, code2label=code2label, skip_existing=False)

    ClfMap_N_pixels_raw(args.map_dir, args.map_pattern, out_dir, get_mid_fn, code2label=code2label, skip_existing=False)
    