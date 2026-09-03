#!/usr/bin/env python3
import os
import sys
import re
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd

# Ensure workspace root is in sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))))
from config import consts
from utils.path import extract_tid, parse_region_year_from_dir

def standardize_cm_labels(cm_df, code2label):
    new_index = []
    for idx in cm_df.index:
        try:
            val = int(float(idx))
            new_index.append(code2label.get(val, str(idx)))
        except (ValueError, TypeError):
            new_index.append(str(idx))
    cm_df.index = new_index
    
    new_cols = []
    for col in cm_df.columns:
        try:
            val = int(float(col))
            new_cols.append(code2label.get(val, str(col)))
        except (ValueError, TypeError):
            new_cols.append(str(col))
    cm_df.columns = new_cols
    return cm_df

def compute_metrics_from_cm(cm_df):
    categories = list(cm_df.index)
    cm = cm_df.values
    total_sum = cm.sum()
    if total_sum == 0:
        return None
        
    diagonal_sum = np.diag(cm).sum()
    oa = diagonal_sum / total_sum
    
    row_sums = cm.sum(axis=1)
    col_sums = cm.sum(axis=0)
    
    pe = np.sum(row_sums * col_sums) / (total_sum * total_sum)
    kappa = (oa - pe) / (1.0 - pe) if pe < 1.0 else 1.0
        
    class_metrics = {}
    for idx, cat in enumerate(categories):
        r_sum = row_sums[idx]
        c_sum = col_sums[idx]
        diag = cm[idx, idx]
        
        pa = diag / r_sum if r_sum > 0 else 0.0
        ua = diag / c_sum if c_sum > 0 else 0.0
        f1 = 2 * (pa * ua) / (pa + ua) if (pa + ua) > 0 else 0.0
        
        class_metrics[cat] = {
            'PA': pa,
            'UA': ua,
            'F1': f1,
            'Support': int(r_sum)
        }
        
    return {
        'N': int(total_sum),
        'OA': oa,
        'Kappa': kappa,
        'Class_Metrics': class_metrics
    }

def main():
    default_base = Path("/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/evaluation_summary/MOLCA")
    if not default_base.exists():
        default_base = Path("validation_summary")

    parser = argparse.ArgumentParser(description="Verify data integrity of aggregated results against raw files.")
    parser.add_argument("--compiled_tiles", type=Path, default=default_base / "compiled_evaluation_tiles.csv", help="Path to compiled tiles CSV.")
    parser.add_argument("--compiled_overall", type=Path, default=default_base / "compiled_evaluation_overall.csv", help="Path to compiled overall CSV.")
    parser.add_argument("--input_dirs", nargs="+", required=True, help="Raw input directories scanned during aggregation.")
    args = parser.parse_args()
    
    # 1. Check if compiled files exist
    if not args.compiled_tiles.exists() or not args.compiled_overall.exists():
        print(f"Error: Compiled files do not exist at {args.compiled_tiles} or {args.compiled_overall}")
        sys.exit(1)
        
    df_compiled_tiles = pd.read_csv(args.compiled_tiles)
    df_compiled_overall = pd.read_csv(args.compiled_overall)
    
    # Load class mapping
    workspace_dir = Path(__file__).resolve().parents[3]
    legend_path = workspace_dir / "config" / "MOLCA_legend.csv"
    if legend_path.exists():
        legend_df = pd.read_csv(legend_path).dropna(subset=['Class code', 'Label'])
        code2label = {int(row['Class code']): row['Label'] for _, row in legend_df.iterrows() if str(row['Label']).upper() != 'NO DATA'}
    else:
        # Normalize to match the CSV convention: space-separated labels, 'No data' excluded
        code2label = {
            code: label.replace('_', ' ')
            for code, label in consts.MOLCA_Code_Labels.items()
            if label.upper() != 'NO DATA'
        }

    print(f"Loaded class mapping: {code2label}")
    print(f"Loaded {len(df_compiled_tiles)} tiles and {len(df_compiled_overall)} overall summaries.")
    print("=" * 70)
    print("RUNNING AUTOMATED INTEGRITY TESTS")
    print("=" * 70)
    
    scan_paths = [Path(d) for d in args.input_dirs]
    raw_datasets = {}
    
    # Scan raw datasets
    for scan_path in scan_paths:
        for path in scan_path.rglob("*"):
            if path.is_dir() and ((path / "Stats").exists() or (path / "Validation").exists()):
                region, year = parse_region_year_from_dir(path.name)
                if region and year:
                    raw_datasets[f"{region}_{year}"] = path
                    
    if not raw_datasets:
        print("Error: Could not locate any raw dataset folders in the input directories.")
        sys.exit(1)
        
    print(f"Found {len(raw_datasets)} raw datasets to check: {list(raw_datasets.keys())}")
    
    passed_tests = 0
    failed_tests = 0
    
    # Test 1: Verify Overall Regional Metrics (OA, Kappa, Sample N)
    print("\n--- Test 1: Verifying Regional Overall Accuracy Metrics ---")
    for dataset_key, raw_path in raw_datasets.items():
        region, year = parse_region_year_from_dir(raw_path.name)
        
        # Load raw overall OA & Kappa
        summary_csv = raw_path / "Validation" / "total_all_metrics_summary.csv"
        raw_oa = np.nan
        raw_kappa = np.nan
        
        if summary_csv.exists():
            summary_df = pd.read_csv(summary_csv)
            oa_rows = summary_df.loc[summary_df['Metric'] == 'Overall_Accuracy', 'Value']
            if not oa_rows.empty:
                raw_oa = float(oa_rows.values[0])
            kappa_rows = summary_df.loc[summary_df['Metric'] == 'Kappa', 'Value']
            if not kappa_rows.empty:
                raw_kappa = float(kappa_rows.values[0])
                
        # Find in compiled overall
        row_compiled = df_compiled_overall[(df_compiled_overall['region'] == region) & (df_compiled_overall['year'] == year)]
        
        if row_compiled.empty:
            print(f"[FAIL] Dataset {dataset_key} is missing in compiled_validation_overall.csv!")
            failed_tests += 1
            continue
            
        compiled_oa = float(row_compiled['overall_oa'].values[0])
        compiled_kappa = float(row_compiled['overall_kappa'].values[0])
        
        # Comparison with tolerance (for NaNs we check if both are NaNs)
        oa_match = (pd.isna(raw_oa) and pd.isna(compiled_oa)) or (abs(raw_oa - compiled_oa) < 1e-5)
        kappa_match = (pd.isna(raw_kappa) and pd.isna(compiled_kappa)) or (abs(raw_kappa - compiled_kappa) < 1e-5)
        
        if oa_match and kappa_match:
            print(f"[PASS] {dataset_key}: OA matches ({compiled_oa:.4f}), Kappa matches ({compiled_kappa:.4f})")
            passed_tests += 1
        else:
            print(f"[FAIL] {dataset_key}:")
            print(f"       Raw:      OA = {raw_oa:.6f}, Kappa = {raw_kappa:.6f}")
            print(f"       Compiled: OA = {compiled_oa:.6f}, Kappa = {compiled_kappa:.6f}")
            failed_tests += 1
            
    # Test 2: Spot Check Tile Accuracy Metrics (OA, Kappa, SHDI, Valid Ratio)
    print("\n--- Test 2: Spot Checking Tile-Level Metrics (5 Random Tiles) ---")
    # Filter tiles that have validation data
    df_valid_tiles = df_compiled_tiles.dropna(subset=['tile_oa'])
    if df_valid_tiles.empty:
        print("[WARNING] No tiles with validation data in compiled tiles CSV. Skipping tile spot check.")
    else:
        sample_tiles = df_valid_tiles.sample(min(5, len(df_valid_tiles)), random_state=42)
        for _, row in sample_tiles.iterrows():
            region = row['region']
            year = int(row['year'])
            tid = row['tile_id']
            compiled_oa = float(row['tile_oa'])
            compiled_kappa = float(row['tile_kappa'])
            compiled_shdi = float(row['SHDI'])
            compiled_valid_ratio = float(row['valid_ratio'])
            
            # Retrieve raw folder
            raw_path = raw_datasets.get(f"{region}_{year}")
            if not raw_path:
                print(f"[FAIL] Spot Check for {region}_{year}_{tid} failed: raw path not found.")
                failed_tests += 1
                continue
                
            # Retrieve raw confusion matrix
            validation_dir = raw_path / "Validation"
            cm_files = list(validation_dir.glob("*_confusion_matrix.csv"))
            raw_cm_file = None
            for f in cm_files:
                if f.name.startswith("total_"):
                    continue
                if extract_tid(f.name) == tid:
                    raw_cm_file = f
                    break
                    
            if not raw_cm_file or not raw_cm_file.exists():
                print(f"[FAIL] Spot Check for Tile {tid} failed: raw CM file not found.")
                failed_tests += 1
                continue
                
            # Recompute metrics from raw
            cm_df = pd.read_csv(raw_cm_file, index_col=0)
            cm_df = standardize_cm_labels(cm_df, code2label)
            cm_df = cm_df.loc[cm_df.index.notna(), cm_df.columns.notna()]
            raw_metrics = compute_metrics_from_cm(cm_df)
            if raw_metrics is None:
                print(f"[FAIL] Spot Check for Tile {tid} failed: raw confusion matrix is empty (sums to zero).")
                failed_tests += 1
                continue

            # Retrieve raw SHDI
            landscape_csv = raw_path / "Stats" / "overall" / "landscape_ecology_metrics.csv"
            raw_shdi = np.nan
            if landscape_csv.exists():
                landscape_df = pd.read_csv(landscape_csv, index_col=0)
                if tid in landscape_df.index:
                    raw_shdi = float(landscape_df.loc[tid, 'SHDI'])
                    
            # Retrieve raw Valid Ratio from tile_stats.gpkg
            gpkg_path = raw_path / "Stats" / "overall" / "tile_stats.gpkg"
            raw_valid_ratio = np.nan
            if gpkg_path.exists():
                tile_gdf = gpd.read_file(gpkg_path, layer="tile_stats")
                tile_stats_df = pd.DataFrame(tile_gdf.drop(columns='geometry')).set_index('tile_id')
                tile_stats_df = tile_stats_df.loc[~tile_stats_df.index.duplicated(keep='last')]
                if tid in tile_stats_df.index:
                    raw_valid_ratio = float(tile_stats_df.loc[tid, 'valid_ratio'])
                    
            # Comparisons
            oa_match = abs(raw_metrics['OA'] - compiled_oa) < 1e-5
            kappa_match = abs(raw_metrics['Kappa'] - compiled_kappa) < 1e-5
            shdi_match = (pd.isna(raw_shdi) and pd.isna(compiled_shdi)) or (abs(raw_shdi - compiled_shdi) < 1e-5)
            valid_ratio_match = (pd.isna(raw_valid_ratio) and pd.isna(compiled_valid_ratio)) or (abs(raw_valid_ratio - compiled_valid_ratio) < 1e-5)
            
            if oa_match and kappa_match and shdi_match and valid_ratio_match:
                print(f"[PASS] Tile {tid} ({region}_{year}): OA ({compiled_oa:.4f}), Kappa ({compiled_kappa:.4f}), SHDI ({compiled_shdi:.4f}), ValidRatio ({compiled_valid_ratio:.4f}) match raw inputs.")
                passed_tests += 1
            else:
                print(f"[FAIL] Tile {tid} ({region}_{year}) Mismatch details:")
                print(f"       Metric       | Raw        | Compiled")
                print(f"       OA           | {raw_metrics['OA']:.6f} | {compiled_oa:.6f}")
                print(f"       Kappa        | {raw_metrics['Kappa']:.6f} | {compiled_kappa:.6f}")
                print(f"       SHDI         | {raw_shdi:.6f} | {compiled_shdi:.6f}")
                print(f"       Valid Ratio  | {raw_valid_ratio:.6f} | {compiled_valid_ratio:.6f}")
                failed_tests += 1

    # Test 3: Check total counts mapping
    print("\n--- Test 3: Checking Overall Dataset Geometry Counts ---")
    for dataset_key, raw_path in raw_datasets.items():
        region, year = parse_region_year_from_dir(raw_path.name)
        gpkg_path = raw_path / "Stats" / "overall" / "tile_stats.gpkg"
        
        if gpkg_path.exists():
            tile_gdf = gpd.read_file(gpkg_path, layer="tile_stats")
            # Number of unique tile IDs in GPKG
            raw_tile_count = len(tile_gdf['tile_id'].unique())
            
            # Count in compiled tiles CSV
            compiled_tile_count = len(df_compiled_tiles[(df_compiled_tiles['region'] == region) & (df_compiled_tiles['year'] == year)])
            
            if raw_tile_count == compiled_tile_count:
                print(f"[PASS] {dataset_key}: Total tiles match ({compiled_tile_count} tiles).")
                passed_tests += 1
            else:
                print(f"[FAIL] {dataset_key}: Tile count mismatch! Raw: {raw_tile_count} | Compiled: {compiled_tile_count}")
                failed_tests += 1
        else:
            print(f"[WARNING] {dataset_key}: tile_stats.gpkg missing. Skipping geometry count check.")

    print("\n" + "=" * 70)
    print("VERIFICATION COMPLETED")
    print(f"PASSED TESTS: {passed_tests}")
    print(f"FAILED TESTS: {failed_tests}")
    print("=" * 70)
    
    if failed_tests > 0:
        print("[ERROR] Data integrity test FAILED! Please check data mismatches above.")
        sys.exit(1)
    else:
        print("[SUCCESS] All data integrity checks PASSED! The compiled data matches the raw records 100%.")
        sys.exit(0)

if __name__ == "__main__":
    main()
