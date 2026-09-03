#!/usr/bin/env python3
import pandas as pd
from pathlib import Path
import argparse
import re

def parse_region_year(path):
    """
    Extracts Region and Year from a path like:
    .../RegionName_Year_UTM/Comparison/benchmark_tiles/aggregated_results
    """
    # Structure: .../RegionName_Year_UTM/Comparison/benchmark_tiles/aggregated_results/compiled_all_metrics.csv
    # Level 1: aggregated_results
    # Level 2: benchmark_tiles
    # Level 3: Comparison
    # Level 4: RegionName_Year_UTM
    folder_name = path.parent.parent.parent.parent.name
    
    # Try to match Region_Year_UTM
    match = re.search(r'^(.*)_(\d{4})_UTM$', folder_name)
    if match:
        return match.group(1), match.group(2)
    
    # Fallback: split by underscore and look for 4-digit number
    parts = folder_name.split('_')
    year = "UNKNOWN"
    region_parts = []
    for p in parts:
        if p.isdigit() and len(p) == 4:
            year = p
        elif p != "UTM":
            region_parts.append(p)
    region = "_".join(region_parts) if region_parts else folder_name
    return region, year

def aggregate_super(base_dirs, output_dir=None):
    if output_dir is None:
        # Default output to the first base directory's super_aggregated_results
        output_dir = Path(base_dirs[0]) / "super_aggregated_results"
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    all_metrics_list = []
    all_ious_list = []
    all_pa_list, all_ua_list, all_f1_list, all_support_list = [], [], [], []

    for b_dir in base_dirs:
        b_dir = Path(b_dir)
        print(f"Scanning for compiled data in: {b_dir}")
        
        # Mapping of filenames to their corresponding list
        mapping = {
            "compiled_all_metrics.csv": all_metrics_list,
            "compiled_all_ious.csv": all_ious_list,
            "compiled_all_pa.csv": all_pa_list,
            "compiled_all_ua.csv": all_ua_list,
            "compiled_all_f1.csv": all_f1_list,
            "compiled_all_support.csv": all_support_list
        }

        for filename, lst in mapping.items():
            files = list(b_dir.glob(f"**/{filename}"))
            for f in files:
                region, year = parse_region_year(f)
                if filename == "compiled_all_metrics.csv":
                    print(f"Processing {region} ({year})...")
                df = pd.read_csv(f)
                df.insert(0, 'Region', region)
                df.insert(1, 'Year', year)
                lst.append(df)

    if not all_metrics_list:
        print("No compiled_all_metrics.csv files found in any of the specified directories.")
        return

    # Master Concatenation
    df_m_metrics = pd.concat(all_metrics_list, ignore_index=True)
    df_m_ious = pd.concat(all_ious_list, ignore_index=True)
    df_m_pa = pd.concat(all_pa_list, ignore_index=True) if all_pa_list else pd.DataFrame()
    df_m_ua = pd.concat(all_ua_list, ignore_index=True) if all_ua_list else pd.DataFrame()
    df_m_f1 = pd.concat(all_f1_list, ignore_index=True) if all_f1_list else pd.DataFrame()
    df_m_sup = pd.concat(all_support_list, ignore_index=True) if all_support_list else pd.DataFrame()

    df_ry_metrics = df_m_metrics
    df_ry_ious = df_m_ious
    df_ry_pa = df_m_pa
    df_ry_ua = df_m_ua
    df_ry_f1 = df_m_f1
    df_ry_sup = df_m_sup

    # --- Saving Results ---
    
    # A. Global Compiled Data
    df_m_metrics.to_csv(output_dir / "super_compiled_metrics_all_tiles.csv", index=False)
    df_m_ious.to_csv(output_dir / "super_compiled_ious_all_tiles.csv", index=False)

    # B. Aggregation by Region
    print("\n--- Generating Region-wise Aggregations ---")
    for region in df_ry_metrics['Region'].unique():
        reg_dir = output_dir / "summary_by_region"
        reg_dir.mkdir(exist_ok=True)
        reg_file = reg_dir / f"summary_region_{region}.xlsx"
        with pd.ExcelWriter(reg_file, engine='openpyxl') as writer:
            configs = [
                (df_ry_metrics, 'Overall_Metrics', False),
                (df_ry_ious, 'Class_IoU', False),
                (df_ry_pa, 'Class_PA', False),
                (df_ry_ua, 'Class_UA', False),
                (df_ry_f1, 'Class_F1', False),
                (df_ry_sup, 'Class_Support', True)
            ]
            for df_source, sheet, use_sum in configs:
                if df_source.empty: continue
                df_f = df_source[df_source['Region'] == region].drop(columns=['Region'])
                # sort by year and then by tile name
                df_f = df_f.sort_values(by=['Year', "TID"])
                df_f.to_excel(writer, sheet_name=sheet, index=False)
        print(f"-> Saved: {reg_file}")

    # C. Aggregation by Year
    print("\n--- Generating Year-wise Aggregations ---")
    for year in df_ry_metrics['Year'].unique():
        year_dir = output_dir / "summary_by_year"
        year_dir.mkdir(exist_ok=True)
        year_file = year_dir / f"summary_year_{year}.xlsx"
        with pd.ExcelWriter(year_file, engine='openpyxl') as writer:
            configs = [
                (df_ry_metrics, 'Overall_Metrics', False),
                (df_ry_ious, 'Class_IoU', False),
                (df_ry_pa, 'Class_PA', False),
                (df_ry_ua, 'Class_UA', False),
                (df_ry_f1, 'Class_F1', False),
                (df_ry_sup, 'Class_Support', True)
            ]
            for df_source, sheet, use_sum in configs:
                if df_source.empty: continue
                df_f = df_source[df_source['Year'] == year].drop(columns=['Year'])
                df_f = df_f.sort_values(by=['Region', "TID"])
                df_f.to_excel(writer, sheet_name=sheet, index=False)
        print(f"-> Saved: {year_file}")

    # D. Aggregation Tile-wise
    print("\n--- Generating Tile-wise Aggregations ---")
    for tile in df_ry_metrics['TID'].unique():
        tile_dir = output_dir / "summary_by_tile"
        tile_dir.mkdir(exist_ok=True)
        tile_file = tile_dir / f"summary_tile_{tile}.xlsx"
        with pd.ExcelWriter(tile_file, engine='openpyxl') as writer:
            configs = [
                (df_ry_metrics, 'Overall_Metrics', False),
                (df_ry_ious, 'Class_IoU', False),
                (df_ry_pa, 'Class_PA', False),
                (df_ry_ua, 'Class_UA', False),
                (df_ry_f1, 'Class_F1', False),
                (df_ry_sup, 'Class_Support', True)
            ]
            for df_source, sheet, use_sum in configs:
                if df_source.empty: continue
                df_f = df_source[df_source['TID'] == tile].drop(columns=['TID'])
                df_f = df_f.sort_values(by=['Region', "Year"])
                df_f.to_excel(writer, sheet_name=sheet, index=False)
        print(f"-> Saved: {tile_file}")
        
    # E. Final Super Master
    final_file = output_dir / "summary_global_performance.xlsx"
    print(f"\n--- Generating Global Performance Summary ---")
    with pd.ExcelWriter(final_file, engine='openpyxl') as writer:
        # 1. Performance Trend across Years
        configs_trend = [
            (df_ry_metrics, 'Trend_Metrics_Across_Years', False),
            (df_ry_ious, 'Trend_IoU_Across_Years', False)
        ]
        for df_source, sheet, use_sum in configs_trend:
            if df_source.empty: continue
            num_cols = df_source.select_dtypes(include='number').columns
            df_trend = df_source.groupby(['Year', 'Comparison_Group'])[num_cols].mean().reset_index()
            df_f.to_excel(writer, sheet_name=sheet, index=False)

        # 2. Global Static Performance
        configs_global = [
            (df_ry_metrics, 'Global_Metrics', False),
            (df_ry_ious, 'Global_IoUs', False),
            (df_ry_pa, 'Global_PA', False),
            (df_ry_ua, 'Global_UA', False),
            (df_ry_f1, 'Global_F1', False),
            (df_ry_sup, 'Global_Support', True)
        ]
        for df_source, sheet, use_sum in configs_global:
            if df_source.empty: continue
            num_cols = df_source.select_dtypes(include='number').columns
            df_global = df_source.groupby(['Comparison_Group'])[num_cols].agg('sum' if use_sum else 'mean').reset_index()
            if use_sum:
                for c in num_cols: df_global[c] = df_global[c].astype(int)
            df_global.to_excel(writer, sheet_name=sheet, index=False)
    print(f"-> Saved: {final_file}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Super-aggregate benchmark results across different regions and years.")
    parser.add_argument("--base_dirs", type=str, nargs='+', required=True, help="Base directory or directories to scan for aggregated_results.")
    parser.add_argument("--output_dir", type=str, default=None, help="Directory to save super-aggregated results.")
    args = parser.parse_args()
    
    aggregate_super(args.base_dirs, args.output_dir)
