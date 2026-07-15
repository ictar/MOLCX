"""
This script is part of the Phase2/MOLCX validator package.
It is designed to analyze NODATA in the generated maps, especially for MOLCOPA.
"""
import os,sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import traceback as stack
import argparse
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from rasterio import open as rio_open
from pathlib import Path
from tqdm import tqdm
import geopandas as gpd
import contextily as ctx
from shapely.geometry import box
from pyproj import Transformer
from shapely.ops import transform as shapely_transform

from config import consts
from utils.file_iter import find_molcopa_files
from utils.timing import only_timing

compute_nodata_mask = lambda data, nodata_value: data == nodata_value
compute_valid_mask = lambda data, nodata_value: data != nodata_value

#--------- single map nodata analysis ---------#
def valid_data_stats(data, nodata_value):
    """
    Calculate the statistics of valid and NODATA pixels in a raster file.
    
    Args:
        data (np.ndarray): The raster data array.
        nodata_value (numeric): The NODATA value.
        
    Returns:
        dict: Statistics including total pixels, NODATA pixels, valid pixels per class, and their ratios.
    """    
    total_pixels = data.size
    nodata_mask = compute_nodata_mask(data, nodata_value)
    nodata_pixels = int(np.sum(nodata_mask))
    valid_pixels = int(total_pixels - nodata_pixels)

    stats = {
        'total_pixels': int(total_pixels),
        'nodata_pixels': nodata_pixels,
        'nodata_ratio': nodata_pixels / total_pixels if total_pixels > 0 else 0.0,
        'valid_pixels': valid_pixels,
        'valid_ratio': valid_pixels / total_pixels if total_pixels > 0 else 0.0,
    }

    # calculate class-wise valid pixel counts and ratios
    valid_data = data[~nodata_mask]
    unique_classes, counts = np.unique(valid_data, return_counts=True)
    for cls, count in zip(unique_classes, counts):
        cls = int(cls)
        cls = consts.MOLCA_Code_Labels.get(cls, cls)  # get class name if available
        stats[f'class_{cls}_count'] = int(count)
        stats[f'class_{cls}_ratio'] = count / valid_pixels if valid_pixels > 0 else 0.0

    return stats

#--------- MAIN: nodata analysis ---------#
def _single_nodata_analysis(raster_path):
    """
    Node data analysis for a single TID.
    """
    
    with rio_open(raster_path) as src:
        data = src.read(1)
        return valid_data_stats(data, src.nodata)

def summarize_nodata_analysis(df):
    """
    Summarize nodata analysis results from multiple TIDs.
    
    """
    # find all class_xx_count columns
    class_count_cols = [c for c in df.columns if c.startswith("class_") and c.endswith("_count")]

    # group by label_pattern and sum the class counts
    summary = df.groupby("label_pattern")[class_count_cols].sum().reset_index()
    summary["valid_pixel_total"] = summary[class_count_cols].sum(axis=1)
    summary['nodata_pixel_total'] = df.groupby("label_pattern")['nodata_pixels'].sum().values

    return summary

# ==============================================================================
# File Handler & Entry Point
# ==============================================================================

#@only_timing
def process_analysis(molcop_source_path, label_file_infos):
    TID = Path(molcop_source_path).name.split('_')[1].split('.')[0]
        
    results = []
    for label_name, label_path in label_file_infos.items():
        result = _single_nodata_analysis(label_path)
        result['label_pattern'] = label_name
        result['tid'] = TID
        #print(result) # DEBUG
        results.append(result)
    return pd.DataFrame(results)
  
# ==============================================================================
# Batch Processing Function
# ==============================================================================
@only_timing
def batch_process_directory(input_dir, output_dir, molcopa_pattern, only_tids,
                            label_file_patterns):
    """
    [Batch function] Processes all matching files in a directory.
    """
    print(f"--- Begin the batch process ---")
    print(f"Input dir: {input_dir}")
    print(f"Output dir: {output_dir}")
    print(f"MOLCOPA pattern: {molcopa_pattern}")

    # Make sure the output dir exists
    os.makedirs(output_dir, exist_ok=True)

    # Find all matched MOLCOPA files
    molcop_files = find_molcopa_files(input_dir, molcopa_pattern)

    if not molcop_files:
        print(f"\nWarning: cannot find matched files in '{input_dir}' with pattern {molcopa_pattern}, please check the input dir and pattern.")
        return

    print(f"\nThere are {len(molcop_files)} files found.")
    success_count = 0
    fail_count = 0

    rows = [] # 用于存储每一行的数据（含几何信息）
    results = []
    for molcopa_path in tqdm(molcop_files, desc="Processing molcopa file"):
        try:
            #get tid
            tid = Path(molcopa_path).name.split('.')[0].split('_')[-1]
            # 0. Precheck
            if only_tids and tid not in only_tids:
                    print(f"Skip {molcopa_path}")
                    fail_count += 1
                    continue
                
            # --- Get Geo information ---
            with rio_open(molcopa_path) as src:
                bounds = src.bounds
                tif_crs = src.crs
                # 创建原始区域
                geom = box(*bounds)
                
                # --- 统一转换到 EPSG:4326 ---
                target_crs = "EPSG:4326"
                if tif_crs != target_crs:
                    # 创建坐标转换器
                    transformer = Transformer.from_crs(tif_crs, target_crs, always_xy=True)
                    # 对几何图形进行投影转换
                    geom = shapely_transform(transformer.transform, geom)
            # -----------------------
            # 1. find label files
            label_file_infos = {lp: os.path.join(input_dir, f"MOLCOPA_{tid}_label_{lp}.tif")for lp in label_file_patterns}

            # 2. process single file
            df = process_analysis(
                molcop_source_path=molcopa_path,
                label_file_infos=label_file_infos
            )
            if not df.empty:
                results.append(df)
                # append geo information
                for _, row_data in df.iterrows():
                    record = row_data.to_dict()
                    record['geometry'] = geom
                    rows.append(record)

            print(f"  -> Process successfully!")
            success_count += 1

        except Exception as e:
            print(f"  -> !!! Process fail: {os.path.basename(molcopa_path)} !!!")
            print(f"  -> Error information:")
            print(stack.format_exc())
            fail_count += 1
            continue

    # convert results to a single dataframe
    if results:
        final_df = pd.concat(results, axis=0).fillna(0)
        output_csv_path = os.path.join(output_dir, f'nodata_analysis.csv')
        #print(final_df)
        final_df.to_csv(output_csv_path, index=False)
        print(f"\nAll results are saved in {output_csv_path}")
        sum_df = summarize_nodata_analysis(final_df)
        sum_df.to_csv(os.path.join(output_dir, f'nodata_analysis_summary.csv'), index=False)
        print(sum_df)
    else:
        print("\n⚠️ No valid results to save.")

    if rows:
        # 强制指定 CRS 为 4326
        gdf = gpd.GeoDataFrame(rows, geometry='geometry', crs="EPSG:4326")
        # save spatial file
        gpkg_path = os.path.join(output_dir, 'nodata_spatial_analysis.gpkg')
        gdf.to_file(gpkg_path, driver="GPKG")
        print(f"\n✅ Spatial results saved to {gpkg_path}")

    print("\n--- Batch processing finishes.---")
    print(f"Succeed: {success_count} ")
    print(f"Fail/Skip: {fail_count}")
    
def join_stats_to_tiles(csv_path, tiles_gpkg_path, output_dir, tid_col_in_gpkg='TID', also_plot=True):
    """
    Join the analyzed CSV statistics to the geographic index GPKG.
    Splits by label_pattern and saves one GPKG (and optionally one map) per pattern.

    Args:
        csv_path (str|Path):        Path to nodata_analysis.csv.
        tiles_gpkg_path (str|Path): Path to the tile index GPKG (must contain a TID column).
        output_dir (str|Path):      Directory where per-pattern outputs will be saved.
        tid_col_in_gpkg (str):      Name of the TID column in the GPKG (default 'TID').
        also_plot (bool):           If True, also generate a map PNG for each pattern.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Reading CSV: {csv_path}")
    df_stats = pd.read_csv(csv_path)

    print(f"Reading Tiles GPKG: {tiles_gpkg_path}")
    gdf_tiles = gpd.read_file(tiles_gpkg_path)

    # Ensure TID types are consistent
    df_stats['tid'] = df_stats['tid'].astype(str)
    gdf_tiles[tid_col_in_gpkg] = gdf_tiles[tid_col_in_gpkg].astype(str)

    # Reproject tiles to EPSG:4326 once, to have a consistent base
    if gdf_tiles.crs.to_epsg() != 4326:
        print(f"Reprojecting tile index from {gdf_tiles.crs} to EPSG:4326 ...")
        gdf_tiles = gdf_tiles.to_crs("EPSG:4326")

    # Split by label_pattern and save one GPKG + map per pattern
    patterns = df_stats['label_pattern'].unique()
    print(f"Found {len(patterns)} label pattern(s): {list(patterns)}")

    for pattern in patterns:
        print(f"\n--- Processing pattern: '{pattern}' ---")
        df_pattern = df_stats[df_stats['label_pattern'] == pattern].copy()

        gdf_result = gdf_tiles.merge(df_pattern, left_on=tid_col_in_gpkg, right_on='tid', how='inner')

        if gdf_result.empty:
            print(f"  ⚠️  No matching TIDs for pattern '{pattern}', skipping.")
            continue

        safe_pattern = pattern.replace('/', '_').replace(' ', '_')
        gpkg_path = output_dir / f"nodata_map_{safe_pattern}.gpkg"
        gdf_result.to_file(gpkg_path, driver="GPKG")
        print(f"  ✅ GPKG saved: {gpkg_path}  ({len(gdf_result)} tiles matched)")

        if also_plot:
            png_path = output_dir / f"nodata_map_{safe_pattern}.png"
            plot_nodata_spatial(gdf_result, label_pattern=pattern, out_path=png_path)


def plot_nodata_spatial(gdf, label_pattern='', out_path=None, column='valid_ratio',
                        cmap='RdYlGn', figsize=(18, 12), dpi=300):
    """
    Generate a publication-quality choropleth map of valid_ratio per tile,
    with a contextily basemap underneath.
    """
    import matplotlib.pyplot as plt
    import contextily as ctx

    # reproject to Web Mercator for contextily
    gdf_wm = gdf.to_crs(epsg=3857)

    fig, ax = plt.subplots(1, 1, figsize=figsize, facecolor='white')
    ax.set_facecolor('white')

    # --- Step 1: plot tiles FIRST so the axes extent is set correctly ---
    gdf_wm.plot(
        ax=ax,
        column=column,
        cmap=cmap,
        edgecolor='#555555',
        linewidth=0.4,
        legend=False,
        vmin=0.0,
        vmax=1.0,
        zorder=2,
    )
    for collection in ax.collections: collection.set_alpha(0.45)

    # --- Step 2: THEN add basemap (contextily reads the extent set above) ---
    try:
        providers = ctx.providers.flatten()
        ctx.add_basemap(
            ax,
            crs=gdf_wm.crs,          # pass CRS object, not string
            source=providers['Esri.WorldImagery'],  # high-res satellite imagery
            zoom='auto',
            attribution_size=7,
            zorder=1,  # basemap below the tiles
        )
    except Exception as e:
        print(f"  ⚠️  Could not fetch basemap: {e}")

    ax.set_axis_off()

    # --- custom colorbar ---
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(vmin=0, vmax=1))
    sm.set_array([])
    cbar = fig.colorbar(sm, ax=ax, fraction=0.025, pad=0.01, aspect=30)
    cbar.set_label('Valid Data Ratio', color='#333333', fontsize=12, labelpad=10)
    cbar.ax.yaxis.set_tick_params(color='#333333')
    plt.setp(cbar.ax.yaxis.get_ticklabels(), color='#333333', fontsize=9)

    # --- title ---
    title = f"MOLCOPA – Valid Data Coverage  |  Label Pattern: {label_pattern}"
    ax.set_title(title, color='#222222', fontsize=14, fontweight='bold', pad=12)

    # --- stats annotation ---
    coverage_pct = gdf[column].mean() * 100
    zero_tiles   = int((gdf[column] == 0).sum())
    full_tiles   = int((gdf[column] == 1).sum())
    stats_text = (
        f"Tiles: {len(gdf)}  |  Mean valid: {coverage_pct:.1f}%\n"
        f"Fully valid: {full_tiles}  |  All NoData: {zero_tiles}"
    )
    ax.text(
        0.01, 0.02, stats_text,
        transform=ax.transAxes,
        fontsize=9, color='#222222',
        verticalalignment='bottom',
        bbox=dict(boxstyle='round,pad=0.4', facecolor='white', alpha=0.75, edgecolor='#aaaaaa'),
    )

    plt.tight_layout()

    if out_path:
        plt.savefig(out_path, dpi=dpi, bbox_inches='tight', facecolor='white')
        print(f"  🗺️  Map saved: {out_path}")
        plt.close(fig)
    else:
        plt.show()
        
        
###############################################################################
# CLI
###############################################################################

def main():
    parser = argparse.ArgumentParser(description="Evaluate LULC label rasters across thresholds (NODATA)")
    parser.add_argument("--raster_dir", type=Path, required=True, help="Directory containing threshold rasters")
    parser.add_argument("--tids", nargs="*", help="tile id list")
    parser.add_argument("--tid_pattern", default="^MOLCOPA_[a-zA-Z0-9]+\.tif\.tar\.gz$", help='tid pattern to help find tid')
    parser.add_argument("--label_file_pattern", nargs="*", default=["Majority", "N", "N-1"],
                        help="List of thresholds to evaluate")
    parser.add_argument("--out", type=Path, default=Path("eval_output"), help="Output directory")
    parser.add_argument("--also_plot", action='store_true', default=True, help="Whether to also generate spatial maps for each label pattern")
    parser.add_argument("--only_plot", action='store_true', default=False, help="If True, only generate plots from existing CSV/GPKG results (skip analysis)")

    args = parser.parse_args()

    if not args.only_plot:
        batch_process_directory(args.raster_dir, args.out, args.tid_pattern, args.tids, args.label_file_pattern)
    if args.also_plot:
        df_nodadta = gpd.read_file(args.out / 'nodata_spatial_analysis.gpkg')
        for pattern in df_nodadta['label_pattern'].unique():
            gdf_pattern = df_nodadta[df_nodadta['label_pattern'] == pattern]
            plot_nodata_spatial(gdf_pattern, label_pattern=pattern, out_path=args.out / f"nodata_map_{pattern}.png")

if __name__ == "__main__":
    main()   #← run the batch analysis CLI

    # Example: join CSV results to a tile index and generate one GPKG + map per label_pattern
    #join_stats_to_tiles(
    #    csv_path=r'D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCOPA\Siberia_2019_UTM\Stats\valid_data_stats/nodata_analysis.csv', 
    #    tiles_gpkg_path=r'D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCOPA\Siberia_2019_UTM/molcx_siberia_2019_s2_exist.gpkg',
    #    output_dir=r'D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing\Static_products_processing\MOLCOPA\Siberia_2019_UTM\Stats\valid_data_stats',
    #    tid_col_in_gpkg='Tile_ID',
    #    also_plot=True,
    #)