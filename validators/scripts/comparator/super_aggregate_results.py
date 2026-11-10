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

def derive_strategy(comparison_group):
    """
    Extracts a human-readable strategy name from a Comparison_Group folder name
    like 'compare_molcx_Majority_3_05_esa_cci_ph2' -> 'Majority_3_05'; the single MOLCA run
    'compare_molca_esa_cci_ph2' -> 'MOLCA'. Falls back to the raw group name otherwise.
    """
    match = re.match(r'^compare_molcx_(.+)_esa_cci_ph2$', str(comparison_group))
    if match:
        return match.group(1)
    if str(comparison_group) == 'compare_molca_esa_cci_ph2':
        return 'MOLCA'
    return str(comparison_group)

def compute_coverage(df_counts):
    """
    Derives per (Region, Year, Comparison_Group, TID) coverage from the raw class-pixel
    counts already collected in compiled_all_counts.csv: Coverage_Pct is the fraction of
    Map1 (MOLCOPA) pixels that are NOT in a "No Data" class.
    """
    group_cols = ['Region', 'Year', 'Comparison_Group', 'TID']
    if df_counts.empty:
        return pd.DataFrame(columns=group_cols + ['Coverage_Pct'])

    df = df_counts.copy()
    df['Map1_Count'] = pd.to_numeric(df['Map1_Count'], errors='coerce').fillna(0)
    is_nodata = df['Class Label'].astype(str).str.contains(r'No\s*Data|NODATA|unknown', case=False, na=False)

    total = df.groupby(group_cols)['Map1_Count'].sum().rename('Total_Count')
    nodata = df[is_nodata].groupby(group_cols)['Map1_Count'].sum().rename('NoData_Count')
    cov = pd.concat([total, nodata], axis=1).fillna(0)
    cov['Coverage_Pct'] = 1 - (cov['NoData_Count'] / cov['Total_Count'].replace(0, pd.NA))
    return cov.reset_index()[group_cols + ['Coverage_Pct']]

def aggregate_super(base_dirs, output_dir=None, comparison_set=None):
    if output_dir is None:
        # Default output to the first base directory's super_aggregated_results
        output_dir = Path(base_dirs[0]) / "super_aggregated_results"
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    all_metrics_list = []
    all_ious_list = []
    all_pa_list, all_ua_list, all_f1_list, all_support_list = [], [], [], []
    all_counts_list = []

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
            "compiled_all_support.csv": all_support_list,
            "compiled_all_counts.csv": all_counts_list
        }

        for filename, lst in mapping.items():
            files = list(b_dir.glob(f"**/{filename}"))
            if comparison_set:  # <set>/aggregated_results/<file>: keep one comparison set only
                files = [f for f in files if f.parent.parent.name == comparison_set]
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
    df_m_counts = pd.concat(all_counts_list, ignore_index=True) if all_counts_list else pd.DataFrame()

    df_ry_metrics = df_m_metrics
    df_ry_ious = df_m_ious
    df_ry_pa = df_m_pa
    df_ry_ua = df_m_ua
    df_ry_f1 = df_m_f1
    df_ry_sup = df_m_sup

    # Derive Coverage_Pct from the raw class-pixel counts and merge it into the metrics
    # table, so it flows into every downstream sheet (region/year/tile + global summaries).
    df_coverage = compute_coverage(df_m_counts)
    if not df_coverage.empty:
        df_ry_metrics = df_ry_metrics.merge(
            df_coverage, on=['Region', 'Year', 'Comparison_Group', 'TID'], how='left'
        )

    # Add a human-readable Strategy column next to Comparison_Group.
    strategy_col_pos = df_ry_metrics.columns.get_loc('Comparison_Group') + 1
    df_ry_metrics.insert(
        strategy_col_pos, 'Strategy', df_ry_metrics['Comparison_Group'].apply(derive_strategy)
    )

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
            df_trend.to_excel(writer, sheet_name=sheet, index=False)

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

        # 3. Strategy Ranking: a decision-level summary answering "which strategy wins
        # overall / per region", combining accuracy metrics with pixel Coverage_Pct.
        if not df_ry_metrics.empty and 'Strategy' in df_ry_metrics.columns:
            num_cols = df_ry_metrics.select_dtypes(include='number').columns
            rank_metric = 'Overall_Accuracy' if 'Overall_Accuracy' in num_cols else num_cols[0]

            df_strategy_rank = df_ry_metrics.groupby('Strategy')[num_cols].mean()
            df_strategy_rank['N'] = df_ry_metrics.groupby('Strategy').size()
            df_strategy_rank = df_strategy_rank.reset_index().sort_values(by=rank_metric, ascending=False)
            df_strategy_rank.insert(0, 'Rank', range(1, len(df_strategy_rank) + 1))
            df_strategy_rank.to_excel(writer, sheet_name='Strategy_Ranking', index=False)
            print(f"-> Added sheet: Strategy_Ranking (ranked by {rank_metric})")

            df_region_rank = df_ry_metrics.groupby(['Region', 'Strategy'])[num_cols].mean()
            df_region_rank['N'] = df_ry_metrics.groupby(['Region', 'Strategy']).size()
            df_region_rank = df_region_rank.reset_index().sort_values(
                by=['Region', rank_metric], ascending=[True, False]
            )
            df_region_rank.to_excel(writer, sheet_name='Strategy_Ranking_By_Region', index=False)
            print("-> Added sheet: Strategy_Ranking_By_Region")
    print(f"-> Saved: {final_file}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Super-aggregate benchmark results across different regions and years.")
    parser.add_argument("--base_dirs", type=str, nargs='+', required=True, help="Base directory or directories to scan for aggregated_results.")
    parser.add_argument("--output_dir", type=str, default=None, help="Directory to save super-aggregated results.")
    parser.add_argument("--comparison_set", type=str, default=None, help="Only <Region>_<Year>_UTM/Comparison/<comparison_set>/aggregated_results (e.g. benchmark_tiles). Default: every set.")
    args = parser.parse_args()
    
    aggregate_super(args.base_dirs, args.output_dir, args.comparison_set)
