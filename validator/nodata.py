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
    参数：
        reference_data: 参考的分类图
        target_data: 要对比的分类图
        nodata_value: 策略图中 NoData 的像素值（如 -1 或 255）

    返回：
        Pandas DataFrame：每个类别的总像素数、NoData 像素数、比例
    """
    results = []
    class_labels = sorted(list(np.unique(reference_data)))
    nodata_mask = compute_nodata_mask(target_data, nodata_value)
    
    # 目标类是 nodata，参考类非NODATA
    for c in class_labels:
        if c == nodata_value:  # 可选：跳过 nodata
            continue
        mask = reference_data == c
        total = np.sum(mask)
        nodata = np.sum(nodata_mask & mask) # 目标类是nodata，参考类是类别C的 pixel 数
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

    print(f"✅ 保存成功：{output_path}")
    return profile


#--------- MAIN: nodata analysis ---------#
def _single_nodata_analysis(raster_dir, tid, thresholds, nodata, out_dir):
    """
    对单个 TID 执行 nodata 分析。原始逻辑保持不变。
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    nodata_stats = {}
    data_stack = {}
    raster_paths = []
    for thr in thresholds:
        rname = f"MOLCOPA_{tid}_label_max.tif" if thr == "max" else f"MOLCOPA_{tid}_label_threshold_{thr}.tif"
        raster_paths.append(os.path.join(raster_dir, rname))

    ref_data = None
    for path in raster_paths:
        with rio_open(path) as src:
            name = Path(path).stem
            data = src.read(1)
            stats = overall_nodata_ratio(data, nodata)
            nodata_stats[name] = stats
            data_stack[name] = data
            if 'label_max' in name:
                ref_data = data

    stats = {
        "raster_paths": raster_paths,
        "nodata": nodata,
        "nodata_stats": nodata_stats,
    }

    # NoData 栅格合并
    output_path = out_dir / f"{tid}_nodata_mask_stack.tif"
    profile = generate_nodata_mask_stack(raster_paths, output_path)
    
    # 空间一致性
    spatial_stats = spatial_consistency_stats(list(data_stack.values()), nodata)
    for name, dt in spatial_stats.items():
        if name == 'jaccard_indices':
            stats['jaccard_indices'] = dt
            continue
        profile.update(count=1)
        with rasterio.open(out_dir / f"{tid}_{name}.tif", "w", **profile) as dst:
            dst.write(dt, 1)
            dst.set_band_description(1, name)

    # per-class 对比分析
    nstas_class = {}
    for mname, target_data in data_stack.items():
        tmp_df = nodata_stats_by_class(ref_data, target_data, nodata)
        tmp_df.to_csv(out_dir / f"{mname}_nodata_stats_by_class.csv", index=False)
        nstas_class[mname] = tmp_df
    stats["nodata_stats_by_class"] = nstas_class

    return stats


def multi_tid_nodata_analysis(raster_dir, tid_list, thresholds, nodata, out_dir):
    """
    分析多个 TID 下不同策略的 NoData 分布与一致性。
    
    参数:
        raster_dir (str or Path): 栅格文件所在目录
        tid_list (list): 待分析的 tile ID 列表
        thresholds (list): 策略列表，如 ['max', 0.5, 0.8]
        nodata (int or float): NoData 值
        out_dir (str or Path): 输出目录

    返回:
        dict: 各 TID 的整体分析结果，以及所有结果合并的表格
    """
    raster_dir = Path(raster_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    all_nodata_stats = []
    all_jaccard_stats = []
    all_class_stats = []

    tid_results = {}

    for tid in tid_list:
        print(f"\n🔍 Analyzing TID: {tid}")

        # 调用原始分析函数（建议另存为 `_single_nodata_analysis`）
        stats = _single_nodata_analysis(raster_dir, tid, thresholds, nodata, out_dir)
        tid_results[tid] = stats

        # 汇总 nodata stats
        for name, v in stats["nodata_stats"].items():
            all_nodata_stats.append({
                "tid": tid,
                "raster": name,
                **v
            })

        # 汇总 jaccard stats
        if "jaccard_indices" in stats:
            for i, ji in enumerate(stats["jaccard_indices"]):
                all_jaccard_stats.append({
                    "tid": tid,
                    "pair": f"{i+1}",
                    "jaccard_index": ji
                })

        # 汇总 per-class csv
        for name, df in stats.get("nodata_stats_by_class", {}).items():
            df["tid"] = tid
            df["raster"] = name
            all_class_stats.append(df)

    # 合并 DataFrame
    df_nodata = pd.DataFrame(all_nodata_stats)
    df_jaccard = pd.DataFrame(all_jaccard_stats)
    df_by_class = pd.concat(all_class_stats, ignore_index=True)

    # 保存
    df_nodata.to_csv(out_dir / "summary_nodata_ratio.csv", index=False)
    df_jaccard.to_csv(out_dir / "summary_jaccard_indices.csv", index=False)
    df_by_class.to_csv(out_dir / "summary_nodata_stats_by_class.csv", index=False)

    res = {
        "nodata_ratios": df_nodata,
        "jaccard_indices": df_jaccard,
        "nodata_stats_by_class": df_by_class,
        "all_tid_stats": tid_results,
    }
    print(res)
    return res


    
###############################################################################
# CLI
###############################################################################

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate LULC label rasters across thresholds (NODATA)")
    parser.add_argument("--raster_dir", type=Path, required=True, help="Directory containing threshold rasters")
    parser.add_argument("--tids", nargs="*", required=True, help="tile id list")
    parser.add_argument("--thresholds", nargs="*", default=[1, "N-1", "max"],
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