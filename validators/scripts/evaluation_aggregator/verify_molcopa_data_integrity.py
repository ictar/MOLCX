#!/usr/bin/env python3
import os
import sys
import re
import json
import argparse
from pathlib import Path
import pandas as pd
import numpy as np

# Ensure workspace root is in sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))))
from utils.path import parse_region_year_from_dir
from utils.str_ops import get_class_count_col

CODE_TO_CLASS = {
    5: 'Shrubland',
    7: 'Grassland',
    8: 'Cropland',
    13: 'Built-up',
    12: 'Bareland',
    16: 'Permanent ice and snow',
    15: 'Water',
    9: 'Wetland',
    11: 'Lichens and mosses',
    20: 'Forest'
}

def main():
    default_base = Path("/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing/evaluation_summary/MOLCOPA")
    if not default_base.exists():
        default_base = Path("validators/scripts/evaluation_summary/MOLCOPA")

    parser = argparse.ArgumentParser(description="Verify data integrity of compiled MOLCOPA results against raw files.")
    parser.add_argument("--compiled_overall", type=Path, default=default_base / "compiled_molcopa_overall.csv", help="Path to compiled overall CSV.")
    parser.add_argument("--compiled_areas", type=Path, default=default_base / "compiled_molcopa_class_areas.csv", help="Path to compiled class areas CSV.")
    parser.add_argument("--compiled_nodata", type=Path, default=default_base / "compiled_molcopa_nodata_summary.csv", help="Path to compiled nodata summary CSV.")
    parser.add_argument("--dashboard_html", type=Path, default=default_base / "molcopa_dashboard.html", help="Path to dashboard HTML.")
    parser.add_argument("--input_dirs", nargs="+", required=True, help="Raw input directories scanned during aggregation.")
    args = parser.parse_args()

    # 1. Check if compiled files exist
    files_to_check = [args.compiled_overall, args.compiled_areas, args.compiled_nodata, args.dashboard_html]
    for f in files_to_check:
        if not f.exists():
            print(f"Error: Required file does not exist: {f}")
            sys.exit(1)

    df_overall = pd.read_csv(args.compiled_overall)
    df_areas = pd.read_csv(args.compiled_areas)
    df_nodata = pd.read_csv(args.compiled_nodata)

    print("=" * 70)
    print("RUNNING AUTOMATED MOLCOPA INTEGRITY TESTS")
    print("=" * 70)

    scan_paths = [Path(d) for d in args.input_dirs]
    raw_datasets = {}

    # Scan raw datasets
    for scan_path in scan_paths:
        for path in scan_path.rglob("*"):
            if path.is_dir():
                region, year = parse_region_year_from_dir(path.name)
                if region and year and (path / "Stats").exists():
                    raw_datasets[f"{region}_{year}"] = path

    if not raw_datasets:
        print("Error: Could not locate any raw dataset folders in the input directories.")
        sys.exit(1)

    print(f"Found {len(raw_datasets)} raw MOLCOPA datasets to check: {list(raw_datasets.keys())}")

    passed_tests = 0
    failed_tests = 0

    # Test 1: Verify overall metrics per threshold
    print("\n--- Test 1: Verifying Threshold Metrics (Overall accuracy & Kappa) ---")
    for ds_key, raw_path in raw_datasets.items():
        region, year = parse_region_year_from_dir(raw_path.name)
        stats_dir = raw_path / "Stats"
        
        for sub_path in stats_dir.glob("evaluate_threshold_eval_report_*"):
            val_set = sub_path.name.replace("evaluate_threshold_eval_report_", "")
            metrics_csv = sub_path / "threshold_metrics.csv"
            
            if metrics_csv.exists():
                raw_m_df = pd.read_csv(metrics_csv)
                if 'set' in raw_m_df.columns:
                    raw_m_df = raw_m_df[raw_m_df['set'] == 'test']
                for _, row in raw_m_df.iterrows():
                    thr = row['threshold']
                    raw_oa = float(row['overall_acc'])
                    raw_kappa = float(row['Kappa'])
                    raw_support = int(row['supports'])
                    raw_coverage = float(row['coverage'])
                    
                    # Look in compiled_overall
                    comp_row = df_overall[
                        (df_overall['region'] == region) & 
                        (df_overall['year'] == year) & 
                        (df_overall['validation_set'] == val_set) & 
                        (df_overall['threshold'] == thr)
                    ]
                    
                    if comp_row.empty:
                        print(f"[FAIL] {region}_{year}_{val_set} threshold {thr} is missing in compiled metrics!")
                        failed_tests += 1
                        continue
                    
                    comp_oa = float(comp_row['overall_acc'].values[0])
                    comp_kappa = float(comp_row['kappa'].values[0])
                    comp_support = int(comp_row['supports'].values[0])
                    comp_coverage = float(comp_row['sample_coverage'].values[0])
                    
                    oa_match = abs(raw_oa - comp_oa) < 1e-5 or (pd.isna(raw_oa) and pd.isna(comp_oa))
                    kappa_match = abs(raw_kappa - comp_kappa) < 1e-5 or (pd.isna(raw_kappa) and pd.isna(comp_kappa))
                    support_match = raw_support == comp_support
                    coverage_match = abs(raw_coverage - comp_coverage) < 1e-5
                    
                    if oa_match and kappa_match and support_match and coverage_match:
                        passed_tests += 1
                    else:
                        print(f"[FAIL] Metric Mismatch for {region}_{year} ({val_set}) threshold {thr}:")
                        print(f"       Metric    | Raw        | Compiled")
                        print(f"       OA        | {raw_oa:.6f} | {comp_oa:.6f}")
                        print(f"       Kappa     | {raw_kappa:.6f} | {comp_kappa:.6f}")
                        print(f"       Support   | {raw_support}      | {comp_support}")
                        print(f"       Coverage  | {raw_coverage:.6f} | {comp_coverage:.6f}")
                        failed_tests += 1
                        
    print(f"Finished Test 1. Current Pass: {passed_tests}, Fail: {failed_tests}")

    # Test 2: Verify NoData Pixels summary
    print("\n--- Test 2: Verifying Region-Level NoData Metrics ---")
    for ds_key, raw_path in raw_datasets.items():
        region, year = parse_region_year_from_dir(raw_path.name)
        nodata_summary_csv = raw_path / "Stats" / "valid_data_stats" / "nodata_analysis_summary.csv"
        
        if nodata_summary_csv.exists():
            raw_nd_df = pd.read_csv(nodata_summary_csv)
            for _, row in raw_nd_df.iterrows():
                thr = row['label_pattern']
                raw_valid = float(row['valid_pixel_total'])
                raw_nodata = float(row['nodata_pixel_total'])
                
                # Look in compiled_nodata
                comp_row = df_nodata[
                    (df_nodata['region'] == region) & 
                    (df_nodata['year'] == year) & 
                    (df_nodata['threshold'] == thr)
                ]
                
                if comp_row.empty:
                    print(f"[FAIL] Nodata summary for {region}_{year} threshold {thr} is missing in compiled_molcopa_nodata_summary.csv!")
                    failed_tests += 1
                    continue
                
                comp_valid = float(comp_row['valid_pixels'].values[0])
                comp_nodata = float(comp_row['nodata_pixels'].values[0])
                
                valid_match = abs(raw_valid - comp_valid) < 1e-1
                nodata_match = abs(raw_nodata - comp_nodata) < 1e-1

                class_mismatches = []
                for c_name in CODE_TO_CLASS.values():
                    raw_col = get_class_count_col(c_name)
                    raw_cls = float(row[raw_col]) if raw_col in row and not pd.isna(row[raw_col]) else 0.0
                    comp_cls = float(comp_row[f'pixels_{c_name}'].values[0])
                    if abs(raw_cls - comp_cls) >= 1e-1:
                        class_mismatches.append((c_name, raw_cls, comp_cls))

                if valid_match and nodata_match and not class_mismatches:
                    passed_tests += 1
                else:
                    print(f"[FAIL] Nodata Mismatch for {region}_{year} threshold {thr}:")
                    print(f"       Valid Pixels  | Raw: {raw_valid} | Compiled: {comp_valid}")
                    print(f"       NoData Pixels | Raw: {raw_nodata} | Compiled: {comp_nodata}")
                    for c_name, raw_cls, comp_cls in class_mismatches:
                        print(f"       {c_name} Pixels | Raw: {raw_cls} | Compiled: {comp_cls}")
                    failed_tests += 1

    print(f"Finished Test 2. Current Pass: {passed_tests}, Fail: {failed_tests}")

    # Test 3: Verify Class Area Sizes (compiled from valid_data_stats/nodata_analysis.csv)
    print("\n--- Test 3: Verifying Class Area Distributions ---")

    def check_area(region, year, thr, c_name, raw_pixels, raw_ha, source):
        comp_row = df_areas[
            (df_areas['region'] == region) &
            (df_areas['year'] == year) &
            (df_areas['threshold'] == thr) &
            (df_areas['class'] == c_name)
        ]
        if comp_row.empty:
            print(f"[FAIL] Class area for {region}_{year} threshold {thr} class {c_name} ({source}) is missing in compiled_molcopa_class_areas.csv!")
            return False
        comp_pixels = int(comp_row['pixels'].values[0])
        comp_ha = float(comp_row['area_ha'].values[0])
        if raw_pixels == comp_pixels and abs(raw_ha - comp_ha) < 1e-2:
            return True
        print(f"[FAIL] Class Area Mismatch for {region}_{year} threshold {thr} class {c_name} ({source}):")
        print(f"       Pixels   | Raw: {raw_pixels} | Compiled: {comp_pixels}")
        print(f"       Area (ha)| Raw: {raw_ha:.2f} | Compiled: {comp_ha:.2f}")
        return False

    for ds_key, raw_path in raw_datasets.items():
        region, year = parse_region_year_from_dir(raw_path.name)
        stats_dir = raw_path / "Stats"

        # 3a. Against the per-tile counts; pixel size derived from the MGRS tile side (109.8 km)
        nodata_csv = stats_dir / "valid_data_stats" / "nodata_analysis.csv"
        if nodata_csv.exists():
            na = pd.read_csv(nodata_csv)
            na['pixel_area_m2'] = (109800 / np.sqrt(na['total_pixels'])).round() ** 2
            for thr, group in na.groupby('label_pattern'):
                for c_name in CODE_TO_CLASS.values():
                    col = get_class_count_col(c_name)
                    if col not in group.columns:
                        continue
                    counts = group[col].fillna(0)
                    ok = check_area(region, year, thr, c_name, int(counts.sum()),
                                    float((counts * group['pixel_area_m2']).sum() / 10000.0), "nodata_analysis.csv")
                    passed_tests, failed_tests = (passed_tests + 1, failed_tests) if ok else (passed_tests, failed_tests + 1)

        # 3b. Cross-check against the per-validation-set class area reports, where present
        for sub_path in stats_dir.glob("evaluate_threshold_eval_report_*"):
            areas_csv = sub_path / "threshold_class_areas.csv"
            if not areas_csv.exists():
                continue
            for _, row in pd.read_csv(areas_csv).iterrows():
                c_code = int(row['class'])
                ok = check_area(region, year, row['threshold'], CODE_TO_CLASS.get(c_code, f"Class_{c_code}"),
                                int(row['pixels']), float(row['area_ha']), areas_csv.parent.name)
                passed_tests, failed_tests = (passed_tests + 1, failed_tests) if ok else (passed_tests, failed_tests + 1)

    print(f"Finished Test 3. Current Pass: {passed_tests}, Fail: {failed_tests}")

    # Test 4: Spot Check Dashboard JSON Point Counts
    print("\n--- Test 4: Checking Dashboard JSON Point Count (Downsampling check) ---")
    with open(args.dashboard_html, 'r') as f:
        html = f.read()
    
    rawData_line = None
    for line in html.split('\n'):
        if 'const rawData = ' in line:
            rawData_line = line.replace('const rawData = ', '').rstrip(';').strip()
            break
            
    if not rawData_line:
        print("[FAIL] Could not locate rawData JSON definition in dashboard HTML file!")
        failed_tests += 1
    else:
        try:
            db_data = json.loads(rawData_line)
            for k, v in db_data.items():
                region = v['region']
                year = int(v['year'])
                val_set = v['validation_set']
                comp_pt_count = len(v['points'])
                
                if val_set == "No_Validation":
                    if comp_pt_count == 0:
                        print(f"[PASS] Point count for {k} is 0 as expected (No Validation)")
                        passed_tests += 1
                    else:
                        print(f"[FAIL] Point count mismatch for {k}: Expected 0 | Got {comp_pt_count}")
                        failed_tests += 1
                    continue

                # Fetch raw GeoJSON feature count
                raw_path = raw_datasets.get(f"{region}_{year}")
                if not raw_path:
                    print(f"[FAIL] Point count check for {k} failed: raw path not found.")
                    failed_tests += 1
                    continue

                geojson_path = raw_path / "Stats" / f"evaluate_threshold_eval_report_{val_set}" / "samples_full_with_pred.geojson"
                if not geojson_path.exists():
                    print(f"[FAIL] Point count check for {k} failed: raw geojson not found at {geojson_path}.")
                    failed_tests += 1
                    continue

                with open(geojson_path, 'r') as gf:
                    gj_data = json.load(gf)
                # Aggregation only counts/downsamples Point-type features (see aggregate_molcopa_results.py)
                raw_pt_count = sum(1 for feat in gj_data.get('features', []) if feat.get('geometry', {}).get('type') == 'Point')

                # Expected count is min(10000, raw_pt_count) due to aggregation downsampling
                expected_count = min(10000, raw_pt_count)

                if comp_pt_count == expected_count:
                    print(f"[PASS] Point count for {k} matches expected ({comp_pt_count} points, raw was {raw_pt_count})")
                    passed_tests += 1
                else:
                    print(f"[FAIL] Point count mismatch for {k}: Expected {expected_count} (min(10000, {raw_pt_count})) | Got {comp_pt_count} in dashboard JSON.")
                    failed_tests += 1
        except Exception as e:
            print(f"[FAIL] Error parsing dashboard rawData JSON: {e}")
            failed_tests += 1

    print("\n" + "=" * 70)
    print("MOLCOPA INTEGRITY VERIFICATION COMPLETED")
    print(f"PASSED CHECKS: {passed_tests}")
    print(f"FAILED CHECKS: {failed_tests}")
    print("=" * 70)

    if failed_tests > 0:
        print("[ERROR] MOLCOPA Data integrity test FAILED! Please verify output files.")
        sys.exit(1)
    else:
        print("[SUCCESS] All MOLCOPA data integrity checks PASSED! The compiled CSVs and HTML dashboard are 100% correct.")
        sys.exit(0)

if __name__ == "__main__":
    main()
