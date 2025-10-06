"""
This script is part of the Phase2/MOLCX validator package.
It is designed to analysis NODATA in the generated maps, especially for MOLCOPA.
"""
import os, argparse, json
import numpy as np
import pandas as pd
import rasterio
from rasterio import open as rio_open
from collections import defaultdict
from pathlib import Path
from tqdm import tqdm

compute_nodata_mask = lambda data, nodata_value: data == nodata_value
compute_valid_mask = lambda data, nodata_value: data != nodata_value

#--------- single map nodata analysis ---------#
def overall_nodata_ratio(data, nodata_value):
    """
    Calculate the ratio of NODATA pixels in a raster file.
    
    Returns:
        float: The ratio of NODATA pixels to total pixels.
    """    
    total_pixels = data.size
    nodata_pixels = np.sum(compute_nodata_mask(data,nodata_value))

    statics = {
        'total_pixels': total_pixels,
        'nodata_pixels': nodata_pixels,
        'nodata_ratio': nodata_pixels / total_pixels if total_pixels > 0 else 0.0
    }


    return statics

#--------- multi map nodata comparison analysis ---------#
# TOTEST
def nodata_stats_by_class(reference_data, target_data, nodata_value):
    """
    Calculate NoData statistics for each class in the target_data compared to reference_data.
    
    Parameters:
        reference_data: class reference map (e.g., majority map)
        target_data: class target map (e.g., threshold map)
        nodata_value: value representing NoData in the rasters

    Returns:
        Pandas DataFrame: columns: Class, Total Pixels, NoData Pixels, NoData Ratio
    """
    results = []
    class_labels = sorted(list(np.unique(reference_data)))
    nodata_mask = compute_nodata_mask(target_data, nodata_value)
    
    # target is nodata, reference is class c
    for c in class_labels:
        if c == nodata_value:  # Option: skip nodata
            continue
        mask = reference_data == c
        total = np.sum(mask)
        nodata = np.sum(nodata_mask & mask) # target is nodata & reference is class c
        percent = nodata / total if total > 0 else 0
        results.append({"Class": int(c), "Total Pixels": int(total), 
                        "NoData Pixels": int(nodata), "NoData Ratio": round(percent, 2)})

    return pd.DataFrame(results)

# TOTEST
def spatial_consistency_stats(datas, nodata_value):
    """
    计算空间一致性统计信息。
    """
    nodata_masks = [compute_nodata_mask(data, nodata_value) for data in datas]
    nodata_all = np.logical_and.reduce(nodata_masks) # 哪些像素在多个策略中都为 NoData（共识不确定区）
    nodata_union = np.logical_or.reduce(nodata_masks) # 哪些像素在任意策略中为 NoData（至少一个 NoData 区）

    # 计算 Jaccard Index（空间重叠度）
    jaccard_indices = []
    for i in range(len(nodata_masks)):
        for j in range(i + 1, len(nodata_masks)):
            intersection = np.logical_and(nodata_masks[i], nodata_masks[j])
            union = np.logical_or(nodata_masks[i], nodata_masks[j])
            jaccard_index = np.sum(intersection) / np.sum(union) if np.sum(union) > 0 else 0
            jaccard_indices.append((i, j, jaccard_index))
    return {
        "nodata_all": nodata_all,
        "nodata_union": nodata_union,
        "jaccard_indices": jaccard_indices
    }

# TOTEST
def generate_nodata_mask_stack(raster_paths, output_path):
    """
    生成多个 raster 的 NoData 掩码图，并写入一个多波段 GeoTIFF。

    参数：
        raster_paths (list of str): 输入的栅格路径
        output_path (str): 输出的多波段栅格路径
    """
    nodata_masks = []
    band_names = []
    ref_crs, ref_nodata = None, None

    # 用第一个 raster 作为参考（假设尺寸一致）
    with rasterio.open(raster_paths[0]) as ref:
        profile = ref.profile
        width, height = ref.width, ref.height
        transform = ref.transform
        ref_crs = ref.crs
        dtype = "uint8"
        ref_nodata = ref.nodata

    for idx, path in enumerate(raster_paths):
        with rasterio.open(path) as src:
            if src.width != width or src.height != height:
                raise ValueError(f"Raster size mismatch: {path}")
            if ref_nodata is not None and src.nodata != ref_nodata:
                raise ValueError(f"NODATA value mismatch: {path}")
            if ref_crs is not None and src.crs != ref_crs:
                raise ValueError(f"CRS mismatch: {path}")
            data = src.read(1)
            nodata = src.nodata
            mask = compute_nodata_mask(data, nodata)
            nodata_masks.append(mask.astype(np.uint8))
            band_names.append(Path(path).stem)  # 可根据需要自定义名称

    stacked = np.stack(nodata_masks, axis=0)

    # 写入多波段 GeoTIFF
    profile.update(
        count=len(nodata_masks),
        dtype=dtype,
        nodata=0,
        compress="lzw"
    )

    with rasterio.open(output_path, "w", **profile) as dst:
        for i in range(stacked.shape[0]):
            dst.write(stacked[i], i + 1)
            dst.set_band_description(i + 1, band_names[i])

    print(f"✅ Saved: {output_path}")
    return profile


#--------- MAIN: nodata analysis ---------#
def _single_nodata_analysis(raster_dir, tid, thresholds, nodata, out_dir):
    """
    Node data analysis for a single TID.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    nodata_stats = {} # {raster_name: stats_dict}
    data_stack = {}
    raster_paths = []
    ref_data = None
    for thr in thresholds:
        rname = f"MOLCOPA_{tid}_label_majority.tif" if thr == "majority" else f"MOLCOPA_{tid}_label_threshold_{thr}.tif"
        raster_path = os.path.join(raster_dir, rname)
        with rio_open(raster_path) as src:
            data = src.read(1)
            stats = overall_nodata_ratio(data, nodata)
            stats["threshold"] = thr
            nodata_stats[rname] = stats
            data_stack[rname] = data
            if thr == "majority":
                ref_data = data

        raster_paths.append(raster_path)
        

    res_stats = {
        "raster_paths": raster_paths,
        "nodata": nodata,
        "nodata_stats": nodata_stats,
    }

    # per-class stats
    nstas_class = {}
    for mname, target_data in data_stack.items():
        tmp_df = nodata_stats_by_class(ref_data, target_data, nodata)
        tmp_df["threshold"] = nodata_stats[mname]["threshold"]
        tmp_df.to_csv(out_dir / f"{mname}_nodata_stats_by_class.csv", index=False)
        nstas_class[mname] = tmp_df
    res_stats["nodata_stats_by_class"] = nstas_class

    return res_stats


def multi_tid_nodata_analysis(raster_dir, tid_list, thresholds, nodata, out_dir):
    """
    Analyze NoData distribution and consistency across multiple TIDs and strategies.
    
    Parameters:
        raster_dir (str or Path): directory containing raster files
        tid_list (list): list of TIDs to analyze
        thresholds (list): list of strategies, e.g., ['majority', 0.5, 0.8]
        nodata (int or float): NoData
        out_dir (str or Path): output directory for results

    Returns:
        dict: summary statistics including nodata ratios, jaccard indices, and per-class stats
    """
    raster_dir = Path(raster_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    all_nodata_stats = []
    all_jaccard_stats = []
    all_class_stats = []

    tid_results = {}

    for tid in tqdm(tid_list, desc="Analyzing TIDs"):

        # analyze single TID
        stats = _single_nodata_analysis(raster_dir, tid, thresholds, nodata, out_dir)
        tid_results[tid] = stats

        # summarize nodata stats
        for name, v in stats["nodata_stats"].items():
            all_nodata_stats.append({
                "tid": tid,
                "raster": name,
                **v
            })

        # summarize jaccard stats
        if "jaccard_indices" in stats:
            for i, ji in enumerate(stats["jaccard_indices"]):
                all_jaccard_stats.append({
                    "tid": tid,
                    "pair": f"{i+1}",
                    "jaccard_index": ji
                })

        # summarize per-class csv
        for name, df in stats.get("nodata_stats_by_class", {}).items():
            df["tid"] = tid
            df["raster"] = name
            all_class_stats.append(df)

    # merge DataFrame
    df_nodata = pd.DataFrame(all_nodata_stats)
    df_jaccard = pd.DataFrame(all_jaccard_stats)
    df_by_class = pd.concat(all_class_stats, ignore_index=True)
    # save summary CSVs
    df_nodata.to_csv(out_dir / "summary_nodata_ratio.csv", index=False)
    if not df_jaccard.empty: df_jaccard.to_csv(out_dir / "summary_jaccard_indices.csv", index=False)
    if not df_by_class.empty: df_by_class.to_csv(out_dir / "summary_nodata_stats_by_class.csv", index=False)
    
    # calculate overall nodata ratio by different method
    overall_nodata = df_nodata.groupby("threshold").agg({
        "total_pixels": "sum",
        "nodata_pixels": "sum"
    }).reset_index()
    # calculate ratio
    overall_nodata["nodata_ratio"] = overall_nodata["nodata_pixels"] / overall_nodata["total_pixels"]
    overall_nodata = overall_nodata.round({"nodata_ratio": 4})
    print(f"\nOverall NoData Ratios by Threshold:\n{overall_nodata}")
    overall_nodata.to_csv(out_dir / "overall_nodata_ratios_by_threshold.csv", index=False)

    # calculate overall nodata stats by class and threshold
    overall_by_class = df_by_class.groupby(["threshold", "Class"]).agg({
        "Total Pixels": "sum",
        "NoData Pixels": "sum"
    }).reset_index()
    overall_by_class["NoData Ratio"] = overall_by_class["NoData Pixels"] / overall_by_class["Total Pixels"]
    overall_by_class = overall_by_class.round({"NoData Ratio": 4})
    print(f"\nOverall NoData Stats by Class and Threshold:\n{overall_by_class}")
    overall_by_class.to_csv(out_dir / "overall_nodata_stats_by_class_and_threshold.csv", index=False)

    res = {
        "nodata_ratios": df_nodata,
        "jaccard_indices": df_jaccard,
        "nodata_stats_by_class": df_by_class,
        "all_tid_stats": tid_results,
    }

    return res


    
###############################################################################
# CLI
###############################################################################

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate LULC label rasters across thresholds (NODATA)")
    parser.add_argument("--raster_dir", type=Path, required=True, help="Directory containing threshold rasters")
    parser.add_argument("--tids", nargs="*", required=True, help="tile id list")
    parser.add_argument("--thresholds", nargs="*", default=[1, "N-1", "majority"],
                        help="List of thresholds to evaluate, include 'N-1' for N-1 agreement")
    parser.add_argument("--nodata", type=int, default=255, help="NoData value in rasters")
    parser.add_argument("--out", type=Path, default=Path("eval_output"), help="Output directory")

    args = parser.parse_args()

    multi_tid_nodata_analysis(
        raster_dir=args.raster_dir,
        tid_list=args.tids,
        thresholds=args.thresholds,
        nodata=args.nodata,
        out_dir=args.out,
    )