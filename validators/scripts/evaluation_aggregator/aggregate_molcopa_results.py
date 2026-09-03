#!/usr/bin/env python
import os, sys
import re
import json
import argparse
import pandas as pd
import geopandas as gpd
from pathlib import Path
from shapely.geometry import mapping

# Ensure workspace root is in sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))))
from config import consts
from utils.path import parse_region_year_from_dir
from utils.str_ops import get_class_ratio_col, get_class_count_col

# Class mapping definitions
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

CLASS_TO_CODE = {v: k for k, v in CODE_TO_CLASS.items()}

# Standard class colors for Leaflet visualization
CLASS_COLORS = consts.MOLCA_Labels_Colors

def main():
    parser = argparse.ArgumentParser(description="Aggregate MOLCOPA threshold-level evaluation results.")
    parser.add_argument("--input_dirs", nargs="+", required=True, help="Raw input directories containing MOLCOPA results.")
    parser.add_argument("--out_dir", required=True, help="Output directory to save compiled results.")
    args = parser.parse_args()

    out_path = Path(args.out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    scan_paths = [Path(d) for d in args.input_dirs]
    
    overall_records = []
    class_area_records = []
    nodata_summary_records = []
    
    # Store aggregated dashboard data
    dashboard_data = {}

    for scan_path in scan_paths:
        print(f"Scanning directory: {scan_path}")
        if not scan_path.exists():
            print(f"Warning: path {scan_path} does not exist.")
            continue

        # Look for [Region]_[Year]_UTM directories
        for path in scan_path.rglob("*"):
            if not path.is_dir():
                continue
            
            region, year = parse_region_year_from_dir(path.name)
            if not region or not year:
                continue

            stats_dir = path / "Stats"
            if not stats_dir.exists():
                continue

            print(f"Found MOLCOPA directory: {path.name} (Region: {region}, Year: {year})")
            
            # 1. Parse valid_data_stats if it exists
            valid_data_dir = stats_dir / "valid_data_stats"
            nodata_summary_df = pd.DataFrame()
            tile_geoms = {}
            tile_threshold_props = {}
            
            if valid_data_dir.exists():
                # Read total no-data summary
                nodata_summary_csv = valid_data_dir / "nodata_analysis_summary.csv"
                if nodata_summary_csv.exists():
                    try:
                        ns_df = pd.read_csv(nodata_summary_csv)
                        for _, row in ns_df.iterrows():
                            thr_name = row['label_pattern']
                            val_total = int(row['valid_pixel_total'])
                            nd_total = int(row['nodata_pixel_total'])

                            nodata_ratio = nd_total / (val_total + nd_total) if (val_total + nd_total) > 0 else 0.0
                            nodata_summary_records.append({
                                'region': region,
                                'year': year,
                                'threshold': thr_name,
                                'valid_pixels': val_total,
                                'nodata_pixels': nd_total,
                                'nodata_ratio': float(nodata_ratio),
                                'validata_ratio': float(1.0 - nodata_ratio),
                            })
                    except Exception as e:
                        print(f"Error parsing nodata_analysis_summary.csv in {path.name}: {e}")

                # Read geopackage for tile geometries and ratios
                gpkg_path = valid_data_dir / "nodata_spatial_analysis.gpkg"
                if gpkg_path.exists():
                    try:
                        gdf = gpd.read_file(gpkg_path)
                        if not gdf.empty:
                            # Reproject to EPSG:4326 for Leaflet map
                            gdf = gdf.to_crs(epsg=4326)
                            
                            for _, row in gdf.iterrows():
                                tid = str(row['tid'])
                                thr = row['label_pattern']
                                
                                # Store geometry once (since it's constant across thresholds)
                                if tid not in tile_geoms and row['geometry'] is not None:
                                    tile_geoms[tid] = mapping(row['geometry'])
                                    
                                if tid not in tile_threshold_props:
                                    tile_threshold_props[tid] = {}
                                    
                                # Compile threshold ratios for this tile
                                ratios = {}
                                for code, cls_name in CODE_TO_CLASS.items():
                                    col_name = get_class_ratio_col(cls_name)
                                    if col_name in gdf.columns:
                                        r_val = row[col_name]
                                        ratios[cls_name] = float(r_val) if not pd.isna(r_val) else 0.0
                                
                                tile_threshold_props[tid][thr] = {
                                    'nodata_ratio': float(row['nodata_ratio']) if not pd.isna(row['nodata_ratio']) else 0.0,
                                    'valid_ratio': float(row['valid_ratio']) if not pd.isna(row['valid_ratio']) else 0.0,
                                    'class_ratios': ratios
                                }
                    except Exception as e:
                        print(f"Error loading spatial grid from {gpkg_path.name} in {path.name}: {e}")

            # 2. Parse evaluate_threshold_eval_report_{SetName} subfolders
            for sub_path in stats_dir.glob("evaluate_threshold_eval_report_*"):
                if not sub_path.is_dir():
                    continue
                
                val_set = sub_path.name.replace("evaluate_threshold_eval_report_", "")
                print(f"  - Parsing reference set: {val_set}")
                
                # A. Read threshold_metrics.csv
                metrics_csv = sub_path / "threshold_metrics.csv"
                if metrics_csv.exists():
                    try:
                        m_df = pd.read_csv(metrics_csv)
                        if 'set' in m_df.columns:
                            m_df = m_df[m_df['set'] == 'test']
                        for _, row in m_df.iterrows():
                            thr = row['threshold']
                            
                            # Build database overall record
                            overall_rec = {
                                'region': region,
                                'year': year,
                                'validation_set': val_set,
                                'threshold': thr,
                                'supports': int(row['supports']),
                                'coverage': float(row['coverage']),
                                'overall_acc': float(row['overall_acc']) if not pd.isna(row['overall_acc']) else None,
                                'kappa': float(row['Kappa']) if not pd.isna(row['Kappa']) else None
                            }
                            
                            # Add class-specific accuracies dynamically
                            for cls_name in CODE_TO_CLASS.values():
                                f1_col = f'F1_{cls_name}'
                                pa_col = f'Rec_{cls_name}'
                                ua_col = f'Prec_{cls_name}'
                                support_col = f'Support_{cls_name}'
                                
                                overall_rec[f'F1_{cls_name}'] = float(row[f1_col]) if f1_col in row and not pd.isna(row[f1_col]) else None
                                overall_rec[f'PA_{cls_name}'] = float(row[pa_col]) if pa_col in row and not pd.isna(row[pa_col]) else None
                                overall_rec[f'UA_{cls_name}'] = float(row[ua_col]) if ua_col in row and not pd.isna(row[ua_col]) else None
                                overall_rec[f'samples_{cls_name}'] = int(row[support_col]) if support_col in row and not pd.isna(row[support_col]) else 0
                                
                            overall_records.append(overall_rec)
                    except Exception as e:
                        print(f"Error reading metrics CSV in {sub_path.name}: {e}")

                # B. Read threshold_class_areas.csv
                areas_csv = sub_path / "threshold_class_areas.csv"
                if areas_csv.exists():
                    try:
                        a_df = pd.read_csv(areas_csv)
                        # columns: class, pixels, area_m2, area_ha, threshold
                        for _, row in a_df.iterrows():
                            c_code = int(row['class'])
                            c_name = CODE_TO_CLASS.get(c_code, f"Class_{c_code}")
                            thr = row['threshold']
                            
                            class_area_records.append({
                                'region': region,
                                'year': year,
                                'validation_set': val_set,
                                'threshold': thr,
                                'class': c_name,
                                'pixels': int(row['pixels']),
                                'area_ha': float(row['area_ha'])
                            })
                    except Exception as e:
                        print(f"Error reading class areas CSV in {sub_path.name}: {e}")

                # C. Read points from samples_full_with_pred.geojson
                points_geojson = sub_path / "samples_full_with_pred.geojson"
                points_list = []
                if points_geojson.exists():
                    try:
                        with open(points_geojson, 'r') as f:
                            p_data = json.load(f)
                        
                        for feat in p_data.get('features', []):
                            geom = feat.get('geometry', {})
                            if geom.get('type') == 'Point':
                                coords = geom.get('coordinates', [0.0, 0.0])
                                props = feat.get('properties', {})
                                
                                # Extract threshold prediction codes
                                preds = {}
                                for pk, pv in props.items():
                                    if pk.startswith('pred_thr_'):
                                        thr_key = pk.replace('pred_thr_', '')
                                        preds[thr_key] = int(float(pv)) if pv is not None and not pd.isna(pv) else None
                                        
                                points_list.append([
                                    float(coords[0]), # lon
                                    float(coords[1]), # lat
                                    int(float(props.get('molca_code'))) if props.get('molca_code') is not None else -1,
                                    preds
                                ])
                        
                        # Downsample points for Leaflet visualization performance
                        if len(points_list) > 10000:
                            import random
                            random.seed(42)
                            points_list = random.sample(points_list, 10000)
                            print(f"    - Downsampled points from {len(p_data.get('features', []))} to 10,000")
                    except Exception as e:
                        print(f"Error loading point samples from {points_geojson.name}: {e}")

                # D. Store in Dashboard structures
                dataset_key = f"{region}_{year}_{val_set}"
                
                # Re-parse overall metrics and class areas for this dataset
                ds_overall_metrics = {}
                if metrics_csv.exists():
                    try:
                        m_df = pd.read_csv(metrics_csv)
                        if 'set' in m_df.columns:
                            m_df = m_df[m_df['set'] == 'test']
                        for _, row in m_df.iterrows():
                            thr = row['threshold']
                            
                            class_perf = {}
                            for cls_name in CODE_TO_CLASS.values():
                                f1_col = f'F1_{cls_name}'
                                pa_col = f'Rec_{cls_name}'
                                ua_col = f'Prec_{cls_name}'
                                support_col = f'Support_{cls_name}'
                                
                                class_perf[cls_name] = {
                                    'pa': float(row[pa_col]) if pa_col in row and not pd.isna(row[pa_col]) else None,
                                    'ua': float(row[ua_col]) if ua_col in row and not pd.isna(row[ua_col]) else None,
                                    'f1': float(row[f1_col]) if f1_col in row and not pd.isna(row[f1_col]) else None,
                                    'support': int(row[support_col]) if support_col in row and not pd.isna(row[support_col]) else 0
                                }
                                
                            ds_overall_metrics[thr] = {
                                'supports': int(row['supports']),
                                'coverage': float(row['coverage']),
                                'oa': float(row['overall_acc']) if not pd.isna(row['overall_acc']) else None,
                                'kappa': float(row['Kappa']) if not pd.isna(row['Kappa']) else None,
                                'class_performance': class_perf
                            }
                    except Exception as e:
                        print(f"Error building dashboard metrics from {metrics_csv.name} in {sub_path.name}: {e}")

                # Fetch NoData summary list for this dataset
                ds_nodata_summary = {}
                if len(nodata_summary_records) > 0:
                    for rec in nodata_summary_records:
                        if rec['region'] == region and rec['year'] == year:
                            ds_nodata_summary[rec['threshold']] = {
                                'valid_pixels': rec['valid_pixels'],
                                'nodata_pixels': rec['nodata_pixels'],
                                'nodata_ratio': rec['nodata_ratio']
                            }

                # Construct grid features
                grid_features = []
                for tid, geom_dict in tile_geoms.items():
                    grid_features.append({
                        'type': 'Feature',
                        'geometry': geom_dict,
                        'properties': {
                            'tile_id': tid,
                            'thresholds': tile_threshold_props.get(tid, {})
                        }
                    })

                # Store fully aggregated dictionary entry
                dashboard_data[dataset_key] = {
                    'region': region,
                    'year': year,
                    'validation_set': val_set,
                    'overall': ds_overall_metrics,
                    'nodata_summary': ds_nodata_summary,
                    'points': points_list,
                    'grid_geojson': {
                        'type': 'FeatureCollection',
                        'features': grid_features
                    }
                }

            # Fallback: if no validation reports exist, but valid_data_stats is present (e.g. for 2024), register anyway
            val_reports = list(stats_dir.glob("evaluate_threshold_eval_report_*"))
            if not val_reports:
                ds_nodata_summary = {}
                for rec in nodata_summary_records:
                    if rec['region'] == region and rec['year'] == year:
                        ds_nodata_summary[rec['threshold']] = {
                            'valid_pixels': rec['valid_pixels'],
                            'nodata_pixels': rec['nodata_pixels'],
                            'nodata_ratio': rec['nodata_ratio']
                        }

                if valid_data_dir.exists() and (len(tile_geoms) > 0 or len(ds_nodata_summary) > 0):
                    val_set = "No_Validation"
                    print(f"  - No validation reports found, but valid_data_stats exists. Registering empty validation set for {region}_{year}")

                    dataset_key = f"{region}_{year}_{val_set}"

                    grid_features = []
                    for tid, geom_dict in tile_geoms.items():
                        grid_features.append({
                            'type': 'Feature',
                            'geometry': geom_dict,
                            'properties': {
                                'tile_id': tid,
                                'thresholds': tile_threshold_props.get(tid, {})
                            }
                        })
                        
                    dashboard_data[dataset_key] = {
                        'region': region,
                        'year': year,
                        'validation_set': val_set,
                        'overall': {},
                        'nodata_summary': ds_nodata_summary,
                        'points': [],
                        'grid_geojson': {
                            'type': 'FeatureCollection',
                            'features': grid_features
                        }
                    }

                    # Parse class areas for fallback (e.g., 2024) from nodata_analysis.csv
                    nodata_analysis_csv = valid_data_dir / "nodata_analysis.csv"
                    if nodata_analysis_csv.exists():
                        try:
                            na_df = pd.read_csv(nodata_analysis_csv)
                            grouped = na_df.groupby('label_pattern')
                            for thr_name, group in grouped:
                                for code, cls_name in CODE_TO_CLASS.items():
                                    col = get_class_count_col(cls_name)
                                    if col in group.columns:
                                        total_pixels = int(group[col].sum())
                                        area_m2 = total_pixels * 100.0
                                        area_ha = area_m2 / 10000.0
                                        
                                        class_area_records.append({
                                            'region': region,
                                            'year': year,
                                            'validation_set': val_set,
                                            'threshold': thr_name,
                                            'class': cls_name,
                                            'pixels': total_pixels,
                                            'area_ha': area_ha
                                        })
                        except Exception as e:
                            print(f"  - Error parsing nodata_analysis.csv for fallback class areas: {e}")

                    # Parse overall records for fallback (e.g., 2024) to populate coverage
                    for thr_name, rec in ds_nodata_summary.items():
                        overall_records.append({
                            'region': region,
                            'year': year,
                            'validation_set': val_set,
                            'threshold': thr_name,
                            'supports': 0,
                            'coverage': 1.0 - rec['nodata_ratio'],
                            'overall_acc': None,
                            'kappa': None
                        })

    # Save consolidated CSV databases
    if not overall_records and not class_area_records and not nodata_summary_records:
        print("Error: No MOLCOPA results found in the given input directories.")
        return

    if overall_records:
        df_overall = pd.DataFrame(overall_records)
        df_overall = df_overall.drop_duplicates(subset=['region', 'year', 'validation_set', 'threshold'])
        df_overall.to_csv(out_path / "compiled_molcopa_overall.csv", index=False)
        print(f"Saved compiled overall metrics database to: {out_path / 'compiled_molcopa_overall.csv'}")

    if class_area_records:
        df_areas = pd.DataFrame(class_area_records)
        df_areas = df_areas.drop_duplicates(subset=['region', 'year', 'validation_set', 'threshold', 'class'])
        df_areas.to_csv(out_path / "compiled_molcopa_class_areas.csv", index=False)
        print(f"Saved compiled class area distributions to: {out_path / 'compiled_molcopa_class_areas.csv'}")

    if nodata_summary_records:
        df_nodata = pd.DataFrame(nodata_summary_records)
        df_nodata = df_nodata.drop_duplicates(subset=['region', 'year', 'threshold'])
        df_nodata.to_csv(out_path / "compiled_molcopa_nodata_summary.csv", index=False)
        print(f"Saved compiled region-level nodata summaries to: {out_path / 'compiled_molcopa_nodata_summary.csv'}")

    # Build interactive HTML Dashboard
    build_dashboard_html(dashboard_data, out_path / "molcopa_dashboard.html")

def build_dashboard_html(dashboard_data, output_filepath):
    # Serialize dashboard data into JSON
    raw_data_json = json.dumps(dashboard_data)

    html_content = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MOLCOPA Threshold Confidence Dashboard</title>
    <!-- Tailwind CSS -->
    <script src="https://cdn.tailwindcss.com"></script>
    <!-- Leaflet JS & CSS -->
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <!-- Chart.js -->
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <!-- Font -->
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght=300;400;500;600;700&display=swap" rel="stylesheet">
    <style>
        body {
            font-family: 'Plus Jakarta Sans', sans-serif;
            background-color: #f8fafc;
        }
        .custom-scrollbar::-webkit-scrollbar {
            width: 5px;
        }
        .custom-scrollbar::-webkit-scrollbar-track {
            background: #f1f5f9;
        }
        .custom-scrollbar::-webkit-scrollbar-thumb {
            background: #cbd5e1;
            border-radius: 4px;
        }
        .custom-scrollbar::-webkit-scrollbar-thumb:hover {
            background: #94a3b8;
        }
        #map {
            height: 100%;
            width: 100%;
        }
        .legend-color-box {
            width: 14px;
            height: 14px;
            border-radius: 4px;
            display: inline-block;
            margin-right: 6px;
        }
        /* Resizer styles */
        #resize-handle {
            transition: background-color 0.2s;
        }
        #resize-handle:hover, #resize-handle.active {
            background-color: #3b82f6; /* Blue-500 handle on active drag */
        }
    </style>
</head>
<body class="h-screen w-screen overflow-hidden flex flex-col">

    <!-- Header bar -->
    <header class="bg-slate-900 border-b border-slate-800 text-white px-6 py-4 flex items-center justify-between shadow-md z-30">
        <div class="flex items-center gap-3">
            <span class="text-lg font-bold tracking-tight bg-gradient-to-r from-blue-400 to-indigo-400 bg-clip-text text-transparent">MOLCOPA Threshold Evaluation</span>
        </div>
        <div class="text-xs text-slate-400 font-medium">ESA CCI HRLC Phase 2</div>
    </header>

    <!-- Main Container -->
    <div class="flex-grow flex relative w-full overflow-hidden z-10">
        
        <!-- Left Sidebar Panel -->
        <aside id="sidebar" class="w-[450px] min-w-[320px] max-w-[800px] bg-slate-50 border-r border-gray-200 flex flex-col flex-shrink-0 h-full z-10 select-text">
            <!-- Selector Header -->
            <div class="p-5 border-b border-gray-200 bg-white space-y-4 shadow-sm">
                <div class="grid grid-cols-3 gap-3">
                    <div>
                        <label class="block text-[10px] font-bold text-gray-500 uppercase tracking-wider mb-1">Region</label>
                        <select id="region-selector" class="w-full bg-slate-50 border border-gray-200 rounded-lg py-1.5 px-3 text-xs text-gray-700 font-semibold focus:outline-none focus:border-blue-500 transition-colors">
                        </select>
                    </div>
                    <div>
                        <label class="block text-[10px] font-bold text-gray-500 uppercase tracking-wider mb-1">Year</label>
                        <select id="year-selector" class="w-full bg-slate-50 border border-gray-200 rounded-lg py-1.5 px-3 text-xs text-gray-700 font-semibold focus:outline-none focus:border-blue-500 transition-colors">
                        </select>
                    </div>
                    <div>
                        <label class="block text-[10px] font-bold text-gray-500 uppercase tracking-wider mb-1">Val Set</label>
                        <select id="val-set-selector" class="w-full bg-slate-50 border border-gray-200 rounded-lg py-1.5 px-3 text-xs text-gray-700 font-semibold focus:outline-none focus:border-blue-500 transition-colors">
                        </select>
                    </div>
                </div>

                <!-- Simulation Slider -->
                <div class="space-y-1">
                    <div class="flex justify-between items-center text-xs">
                        <label class="text-[10px] font-bold text-gray-500 uppercase tracking-wider">Confidence Threshold</label>
                        <span id="threshold-label-display" class="font-bold text-blue-600 px-2 py-0.5 bg-blue-50 rounded">--</span>
                    </div>
                    <input id="threshold-slider" type="range" min="0" max="8" step="1" class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-blue-600 focus:outline-none">
                    <div class="flex justify-between text-[8px] text-gray-400 font-bold px-1">
                        <span>STRICTER (N)</span>
                        <span>MAJORITY</span>
                        <span>LOOSER (N-1)</span>
                    </div>
                </div>
            </div>

            <!-- Tab Buttons -->
            <div class="flex border-b border-gray-200 bg-white shadow-sm">
                <button id="tab-stats-btn" class="w-1/2 py-3 text-center text-xs font-semibold text-blue-600 border-b-2 border-blue-600 focus:outline-none transition-colors">
                    Stats & Matrix
                </button>
                <button id="tab-plots-btn" class="w-1/2 py-3 text-center text-xs font-semibold text-gray-500 hover:text-gray-700 border-b-2 border-transparent focus:outline-none transition-colors">
                    Curves & Trends
                </button>
            </div>

            <!-- Tab Contents -->
            <div class="flex-grow overflow-y-auto custom-scrollbar p-5 bg-white space-y-6">
                <!-- Tab 1: Stats Content -->
                <div id="tab-stats-content" class="space-y-6">
                    <!-- Core Stats Grid -->
                    <div class="grid grid-cols-2 gap-3">
                        <div class="bg-gray-50 p-3 rounded-xl border border-gray-200 text-center shadow-sm">
                            <div class="text-[9px] font-semibold text-gray-500 uppercase tracking-wider">Overall Accuracy (OA)</div>
                            <div id="stat-oa" class="text-base font-bold text-emerald-600 mt-1">--</div>
                        </div>
                        <div class="bg-gray-50 p-3 rounded-xl border border-gray-200 text-center shadow-sm">
                            <div class="text-[9px] font-semibold text-gray-500 uppercase tracking-wider">Kappa</div>
                            <div id="stat-kappa" class="text-base font-bold text-cyan-600 mt-1">--</div>
                        </div>
                        <div class="bg-gray-50 p-3 rounded-xl border border-gray-200 text-center shadow-sm">
                            <div class="text-[9px] font-semibold text-gray-500 uppercase tracking-wider">Valid Support (N)</div>
                            <div id="stat-support" class="text-base font-bold text-purple-600 mt-1">--</div>
                        </div>
                        <div class="bg-gray-50 p-3 rounded-xl border border-gray-200 text-center shadow-sm">
                            <div class="text-[9px] font-semibold text-gray-500 uppercase tracking-wider">Spatial Coverage</div>
                            <div id="stat-coverage" class="text-base font-bold text-orange-600 mt-1">--</div>
                        </div>
                    </div>

                    <!-- Map Layer Mode Selector -->
                    <div class="bg-gray-50 p-3.5 rounded-xl border border-gray-200 space-y-2">
                        <label class="block text-[9px] font-bold text-gray-500 uppercase tracking-wider">Map Layer Display</label>
                        <div class="flex gap-2">
                            <button id="layer-mode-points" class="flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold text-white bg-blue-600 shadow-sm border border-blue-600 focus:outline-none transition-all">
                                Points View
                            </button>
                            <button id="layer-mode-grids" class="flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold text-gray-600 bg-white border border-gray-200 focus:outline-none transition-all">
                                Grids View (NoData)
                            </button>
                        </div>
                    </div>

                    <!-- Class Accuracy Table -->
                    <div class="space-y-2">
                        <h3 class="text-[10px] font-bold text-gray-500 uppercase tracking-wider">Class Accuracy Metrics</h3>
                        <div class="overflow-hidden border border-gray-200 rounded-xl bg-white shadow-sm">
                            <table class="w-full text-left text-xs border-collapse">
                                <thead>
                                    <tr class="bg-gray-50 text-gray-600 font-semibold border-b border-gray-200">
                                        <th class="p-2.5">Class</th>
                                        <th class="p-2.5 text-right">PA</th>
                                        <th class="p-2.5 text-right">UA</th>
                                        <th class="p-2.5 text-right">F1</th>
                                    </tr>
                                </thead>
                                <tbody id="metrics-table-body" class="divide-y divide-gray-200/50">
                                    <!-- Dynamic -->
                                </tbody>
                            </table>
                        </div>
                    </div>

                    <!-- Confusion Matrix Panel -->
                    <div class="space-y-2">
                        <h3 class="text-[10px] font-bold text-gray-500 uppercase tracking-wider">Confusion Matrix</h3>
                        <div class="overflow-x-auto border border-gray-200 rounded-xl bg-white p-3 shadow-sm">
                            <table id="confusion-matrix-table" class="min-w-full text-center text-[10px] border-collapse">
                                <!-- Dynamic -->
                            </table>
                        </div>
                        <div class="text-[9px] text-gray-400 italic text-center">Rows: Reference (True) | Columns: Classification (Predicted)</div>
                    </div>
                </div>

                <!-- Tab 2: Plots Content -->
                <div id="tab-plots-content" class="space-y-4 hidden">
                    <!-- Unified Plot: Accuracy vs. Valid Data Ratio Trade-off -->
                    <div class="bg-gray-50 p-4 rounded-xl border border-gray-200 shadow-sm group">
                        <div class="flex justify-between items-center mb-2">
                            <div>
                                <h4 class="text-xs font-bold text-gray-800 uppercase tracking-wider">Accuracy vs. Valid Data Ratio Trade-off</h4>
                                <p class="text-[10px] text-gray-500 mt-0.5">Classification performance vs. valid spatial coverage across thresholds</p>
                            </div>
                            <button onclick="openChartModal('tradeoff')" class="opacity-0 group-hover:opacity-100 transition-opacity text-[10px] bg-white border border-gray-200 text-blue-600 font-semibold px-2 py-0.5 rounded shadow-sm hover:bg-slate-50">
                                🔍 Maximize
                            </button>
                        </div>
                        <div class="relative h-[320px] w-full bg-white rounded-lg p-2.5 border border-gray-100 shadow-inner">
                            <canvas id="chart-tradeoff"></canvas>
                        </div>
                    </div>
                </div>
            </div>
        </aside>

        <!-- Draggable splitter handler for resizing -->
        <div id="resize-handle" class="w-1 bg-gray-200 hover:w-1.5 hover:bg-blue-500 cursor-col-resize h-full flex-shrink-0 z-20 transition-all"></div>

        <!-- Map Container -->
        <main class="flex-grow relative h-full select-text">
            <div id="map"></div>
            <!-- Floating Map Legend -->
            <div class="absolute bottom-5 right-5 bg-white/90 backdrop-blur border border-gray-200 p-4 rounded-xl shadow-lg z-[1000] text-xs font-semibold text-gray-700 min-w-[150px] space-y-2 select-none pointer-events-none">
                <div class="text-[10px] font-bold text-gray-400 uppercase tracking-wider mb-1">Map Legend</div>
                <div id="legend-content" class="space-y-1.5">
                    <!-- Dynamic -->
                </div>
            </div>
        </main>
    </div>

    <!-- Modal Overlay for Plot Zoom (Root child, absolute z-[9999] overlaying everything) -->
    <div id="chart-modal" class="fixed inset-0 bg-black/60 backdrop-blur-sm z-[9999] flex items-center justify-center hidden" onclick="closeChartModal(event)">
        <div class="bg-white rounded-2xl border border-gray-200 shadow-2xl p-6 w-[90vw] h-[80vh] flex flex-col relative" onclick="event.stopPropagation()">
            <!-- Close button -->
            <button onclick="closeChartModal(null)" class="absolute top-4 right-4 bg-gray-100 hover:bg-gray-200 text-gray-700 hover:text-gray-900 rounded-full w-8 h-8 flex items-center justify-center transition-colors font-bold text-lg">
                &times;
            </button>
            <div class="flex justify-between items-center mb-4 pr-10">
                <h3 id="modal-chart-title" class="text-sm font-bold text-gray-900 uppercase tracking-wider">Chart Preview</h3>
            </div>
            <div class="flex-grow relative min-h-0">
                <canvas id="modal-chart-canvas"></canvas>
            </div>
        </div>
    </div>

    <!-- Script Area -->
    <script>
        const rawData = {raw_data_json};
        
        const CODE_TO_CLASS = {code_to_class_json};
        const CLASS_COLORS = {class_colors_json};
        
        // Leaflet setup
        const map = L.map('map', { renderer: L.canvas() }).setView([0, 0], 2);
        
        // ESRI Satellite basemap
        const satellite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
            maxZoom: 18,
            attribution: 'Tiles &copy; Esri'
        }).addTo(map);
        
        const labels = L.tileLayer('https://services.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}', {
            maxZoom: 18
        }).addTo(map);

        // Core UI DOM elements
        const regionSelector = document.getElementById('region-selector');
        const yearSelector = document.getElementById('year-selector');
        const valSetSelector = document.getElementById('val-set-selector');
        const thresholdSlider = document.getElementById('threshold-slider');
        const thresholdLabelDisplay = document.getElementById('threshold-label-display');
        
        const tabStatsBtn = document.getElementById('tab-stats-btn');
        const tabPlotsBtn = document.getElementById('tab-plots-btn');
        const tabStatsContent = document.getElementById('tab-stats-content');
        const tabPlotsContent = document.getElementById('tab-plots-content');
        
        const modePointsBtn = document.getElementById('layer-mode-points');
        const modeGridsBtn = document.getElementById('layer-mode-grids');

        let activeDatasetKey = "";
        let activeThreshold = "";
        let thresholdList = [];
        let mapDisplayMode = "points"; // "points" or "grids"

        // Map Layers
        let currentPointsLayer = null;
        let currentGridsLayer = null;

        // Chart.js Instances
        let chartTradeoff = null;

        // Populate Region dropdown
        const regions = [...new Set(Object.values(rawData).map(d => d.region))].sort();
        regions.forEach(r => {
            const opt = document.createElement('option');
            opt.value = r;
            opt.textContent = r.replace('_', ' ');
            regionSelector.appendChild(opt);
        });

        function updateLegend() {
            const content = document.getElementById('legend-content');
            if (mapDisplayMode === "points") {
                content.innerHTML = `
                    <div class="flex items-center"><span class="legend-color-box bg-emerald-500"></span>Agreement</div>
                    <div class="flex items-center"><span class="legend-color-box bg-red-500"></span>Disagreement</div>
                    <div class="flex items-center"><span class="legend-color-box bg-slate-400"></span>Masked (NoData)</div>
                `;
            } else {
                content.innerHTML = `
                    <div class="flex items-center"><span class="legend-color-box" style="background-color: #991b1b"></span>&gt; 80% NoData</div>
                    <div class="flex items-center"><span class="legend-color-box" style="background-color: #dc2626"></span>60% - 80%</div>
                    <div class="flex items-center"><span class="legend-color-box" style="background-color: #f87171"></span>40% - 60%</div>
                    <div class="flex items-center"><span class="legend-color-box" style="background-color: #fca5a5"></span>20% - 40%</div>
                    <div class="flex items-center"><span class="legend-color-box" style="background-color: #fecaca"></span>5% - 20%</div>
                    <div class="flex items-center"><span class="legend-color-box" style="background-color: #fee2e2"></span>&lt; 5% NoData</div>
                `;
            }
        }

        function updateYearSelector() {
            const selectedRegion = regionSelector.value;
            yearSelector.innerHTML = "";
            
            const years = [...new Set(Object.values(rawData)
                .filter(d => d.region === selectedRegion)
                .map(d => d.year))].sort();
                
            years.forEach(y => {
                const opt = document.createElement('option');
                opt.value = y;
                opt.textContent = y;
                yearSelector.appendChild(opt);
            });
            
            updateValSetSelector();
        }

        function updateValSetSelector() {
            const selectedRegion = regionSelector.value;
            const selectedYear = parseInt(yearSelector.value);
            valSetSelector.innerHTML = "";
            
            const sets = [...new Set(Object.values(rawData)
                .filter(d => d.region === selectedRegion && d.year === selectedYear)
                .map(d => d.validation_set))].sort();
                
            sets.forEach(s => {
                const opt = document.createElement('option');
                opt.value = s;
                opt.textContent = s;
                valSetSelector.appendChild(opt);
            });
            
            handleDatasetChange();
        }

        function handleDatasetChange() {
            const region = regionSelector.value;
            const year = yearSelector.value;
            const valSet = valSetSelector.value;
            activeDatasetKey = `${region}_${year}_${valSet}`;
            
            const ds = rawData[activeDatasetKey];
            if (!ds) return;

            // Load available thresholds
            const hasOverall = Object.keys(ds.overall).length > 0;
            const availableThresholds = hasOverall ? Object.keys(ds.overall) : Object.keys(ds.nodata_summary);
            thresholdList = availableThresholds.sort((a, b) => {
                if (a === 'N') return -1;
                if (b === 'N') return 1;
                if (a === 'N-1') return 1;
                if (b === 'N-1') return -1;
                return a.localeCompare(b);
            });

            // Adjust slider range
            thresholdSlider.max = thresholdList.length - 1;
            thresholdSlider.value = Math.floor(thresholdList.length / 2); // Default to middle
            
            // Adjust map layer view based on point availability
            if (ds.points.length === 0) {
                mapDisplayMode = "grids";
                modeGridsBtn.className = "flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold text-white bg-blue-600 shadow-sm border border-blue-600 focus:outline-none transition-all";
                modePointsBtn.className = "flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold text-gray-400 bg-gray-100 border border-gray-200 cursor-not-allowed focus:outline-none transition-all";
                modePointsBtn.disabled = true;
            } else {
                modePointsBtn.disabled = false;
                if (mapDisplayMode === "points") {
                    modePointsBtn.className = "flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold text-white bg-blue-600 shadow-sm border border-blue-600 focus:outline-none transition-all";
                    modeGridsBtn.className = "flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold text-gray-600 bg-white border border-gray-200 focus:outline-none transition-all";
                } else {
                    modeGridsBtn.className = "flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold text-white bg-blue-600 shadow-sm border border-blue-600 focus:outline-none transition-all";
                    modePointsBtn.className = "flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold text-gray-600 bg-white border border-gray-200 focus:outline-none transition-all";
                }
            }
            
            updateThresholdDisplay();
            updateCharts();
        }

        function updateThresholdDisplay() {
            const idx = parseInt(thresholdSlider.value);
            activeThreshold = thresholdList[idx] || "";
            thresholdLabelDisplay.textContent = activeThreshold.replace('_', ' ');
            
            renderActiveStats();
            renderMapLayers();
        }

        function renderActiveStats() {
            const ds = rawData[activeDatasetKey];
            if (!ds) return;
            
            const hasOverall = Object.keys(ds.overall).length > 0;
            const stats = hasOverall ? ds.overall[activeThreshold] : null;
            
            if (!stats) {
                // Clear active stats and show N/A
                document.getElementById('stat-oa').textContent = '--';
                document.getElementById('stat-kappa').textContent = '--';
                document.getElementById('stat-support').textContent = '0';
                
                if (ds.nodata_summary[activeThreshold]) {
                    const nd = ds.nodata_summary[activeThreshold];
                    document.getElementById('stat-coverage').textContent = ((1.0 - nd.nodata_ratio) * 100).toFixed(1) + '%';
                } else {
                    document.getElementById('stat-coverage').textContent = '--';
                }

                document.getElementById('metrics-table-body').innerHTML = '<tr><td colspan="4" class="p-4 text-center text-gray-500 text-xs font-semibold">No point validation data is available for this product. Use the Grids View (NoData) on the map to visualize confidence layers.</td></tr>';
                document.getElementById('confusion-matrix-table').innerHTML = '<tr><td class="p-4 text-gray-400 text-center text-xs font-medium">No point metrics available.</td></tr>';
                return;
            }

            document.getElementById('stat-oa').textContent = stats.oa !== null ? (stats.oa * 100).toFixed(1) + '%' : '--';
            document.getElementById('stat-kappa').textContent = stats.kappa !== null ? stats.kappa.toFixed(2) : '--';
            document.getElementById('stat-support').textContent = stats.supports;
            document.getElementById('stat-coverage').textContent = (stats.coverage * 100).toFixed(1) + '%';

            // Class table
            const tbody = document.getElementById('metrics-table-body');
            tbody.innerHTML = '';
            
            Object.keys(stats.class_performance).forEach(cls => {
                const info = stats.class_performance[cls];
                if (info.support === 0 && info.pa === null) return; // Skip non-existent classes in validation set
                
                const swatchColor = CLASS_COLORS[cls] || '#94a3b8';
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td class="p-2.5 text-gray-900 font-medium"><span class="inline-block w-2.5 h-2.5 rounded-full mr-2 align-middle" style="background-color: ${swatchColor}"></span>${cls}</td>
                    <td class="p-2.5 text-right text-gray-600">${info.pa !== null ? (info.pa * 100).toFixed(1) + '%' : '--'}</td>
                    <td class="p-2.5 text-right text-gray-600">${info.ua !== null ? (info.ua * 100).toFixed(1) + '%' : '--'}</td>
                    <td class="p-2.5 text-right text-emerald-600 font-bold">${info.f1 !== null ? info.f1.toFixed(3) : '--'}</td>
                `;
                tbody.appendChild(tr);
            });

            // Render Confusion Matrix
            renderConfusionMatrixTable(stats.class_performance);
        }

        function renderConfusionMatrixTable(classPerf) {
            const table = document.getElementById('confusion-matrix-table');
            table.innerHTML = '<tr><td class="p-4 text-gray-500 text-center">F1 metrics of active classes are shown above. Individual points are plotted on the map.</td></tr>';
        }

        function renderMapLayers() {
            const ds = rawData[activeDatasetKey];
            if (!ds) return;

            // Remove existing layers
            if (currentPointsLayer) map.removeLayer(currentPointsLayer);
            if (currentGridsLayer) map.removeLayer(currentGridsLayer);

            const zoomBounds = [];

            if (mapDisplayMode === "points" && ds.points && ds.points.length > 0) {
                // Render Point Validation Markers
                const markers = [];
                ds.points.forEach(pt => {
                    const [lon, lat, true_code, preds] = pt;
                    const pred_code = preds[activeThreshold];
                    
                    let markerColor = "#94a3b8"; // Omitted/Masked (Gray)
                    let statusText = "Masked (NoData)";
                    
                    if (pred_code !== undefined && pred_code !== null) {
                        if (pred_code === true_code) {
                            markerColor = "#10b981"; // Correct (Green)
                            statusText = "Agreement (Correct)";
                        } else {
                            markerColor = "#ef4444"; // Incorrect (Red)
                            statusText = "Disagreement (Incorrect)";
                        }
                    }

                    const trueLabel = CODE_TO_CLASS[true_code] || "Unknown";
                    const predLabel = pred_code !== null ? (CODE_TO_CLASS[pred_code] || "Unknown") : "Masked";

                    const marker = L.circleMarker([lat, lon], {
                        radius: 5,
                        fillColor: markerColor,
                        color: "#fff",
                        weight: 1,
                        fillOpacity: 0.85
                    }).bindTooltip(`
                        <b>Reference:</b> ${trueLabel}<br>
                        <b>Prediction:</b> ${predLabel}<br>
                        <b>Status:</b> ${statusText}
                    `);
                    
                    markers.push(marker);
                    zoomBounds.push([lat, lon]);
                });

                currentPointsLayer = L.featureGroup(markers).addTo(map);
            } 
            else if (mapDisplayMode === "grids" && ds.grid_geojson && ds.grid_geojson.features.length > 0) {
                // Render MGRS grid boundaries colored by NoData Ratio
                currentGridsLayer = L.geoJSON(ds.grid_geojson, {
                    style: function(feat) {
                        const props = feat.properties.thresholds[activeThreshold];
                        const nd_ratio = props ? props.nodata_ratio : 0.0;
                        
                        // Dynamic Red gradient for NoData ratio
                        let fillColor = "#fee2e2";
                        if (nd_ratio > 0.8) fillColor = "#991b1b";
                        else if (nd_ratio > 0.6) fillColor = "#dc2626";
                        else if (nd_ratio > 0.4) fillColor = "#f87171";
                        else if (nd_ratio > 0.2) fillColor = "#fca5a5";
                        else if (nd_ratio > 0.05) fillColor = "#fecaca";

                        return {
                            fillColor: fillColor,
                            fillOpacity: 0.6,
                            color: "#1e293b",
                            weight: 1.5
                        };
                    },
                    onEachFeature: function(feat, layer) {
                        const tid = feat.properties.tile_id;
                        const props = feat.properties.thresholds[activeThreshold];
                        const nd_ratio = props ? (props.nodata_ratio * 100).toFixed(1) + '%' : '0%';
                        const val_ratio = props ? (props.valid_ratio * 100).toFixed(1) + '%' : '100%';
                        
                        layer.bindTooltip(`
                            <b>Tile:</b> ${tid}<br>
                            <b>NoData Ratio:</b> ${nd_ratio}<br>
                            <b>Valid Ratio:</b> ${val_ratio}
                        `);
                        
                        layer.on('click', () => {
                            map.fitBounds(layer.getBounds());
                        });
                    }
                }).addTo(map);

                // Track grid bounds
                ds.grid_geojson.features.forEach(feat => {
                    if (feat.geometry && feat.geometry.coordinates) {
                        feat.geometry.coordinates[0].forEach(coord => {
                            zoomBounds.push([coord[1], coord[0]]);
                        });
                    }
                });
            }

            // Adjust map view
            if (zoomBounds.length > 0) {
                try {
                    map.fitBounds(zoomBounds);
                } catch(e) {}
            }

            updateLegend();
        }

        function updateCharts() {
            const ds = rawData[activeDatasetKey];
            if (!ds) return;

            const curve_thresholds = thresholdList;
            const hasOverall = Object.keys(ds.overall).length > 0;
            const curve_valid = curve_thresholds.map(t => ds.nodata_summary[t] ? (1.0 - ds.nodata_summary[t].nodata_ratio) * 100 : null);

            if (chartTradeoff) chartTradeoff.destroy();
            const ctx1 = document.getElementById('chart-tradeoff').getContext('2d');

            const datasets = [];
            const scales = {
                x: {
                    grid: { color: '#f1f5f9' },
                    ticks: { font: { size: 10, weight: 'bold' } }
                }
            };

            if (hasOverall) {
                const curve_oas = curve_thresholds.map(t => ds.overall[t] ? ds.overall[t].oa * 100 : null);
                datasets.push({
                    label: 'Overall Accuracy (OA %)',
                    data: curve_oas,
                    borderColor: '#10b981',
                    backgroundColor: 'rgba(16, 185, 129, 0.1)',
                    yAxisID: 'yOA',
                    tension: 0.2,
                    fill: false,
                    borderWidth: 2.5,
                    pointRadius: 4,
                    pointHoverRadius: 6
                });

                scales.yOA = {
                    type: 'linear',
                    position: 'left',
                    title: { display: true, text: 'Overall Accuracy (%)', font: { size: 10, weight: 'bold' }, color: '#10b981' },
                    min: 0,
                    max: 100,
                    grid: { color: '#f1f5f9' },
                    ticks: { color: '#10b981', font: { weight: 'bold' } }
                };
            }

            datasets.push({
                label: 'Valid Data Ratio (%)',
                data: curve_valid,
                borderColor: '#3b82f6',
                backgroundColor: 'rgba(59, 130, 246, 0.12)',
                yAxisID: hasOverall ? 'yValid' : 'yOA',
                tension: 0.2,
                fill: !hasOverall,
                borderWidth: 2.5,
                borderDash: hasOverall ? [5, 4] : [],
                pointRadius: 4,
                pointHoverRadius: 6
            });

            if (hasOverall) {
                scales.yValid = {
                    type: 'linear',
                    position: 'right',
                    title: { display: true, text: 'Valid Data Ratio (%)', font: { size: 10, weight: 'bold' }, color: '#3b82f6' },
                    min: 0,
                    max: 100,
                    grid: { drawOnChartArea: false },
                    ticks: { color: '#3b82f6', font: { weight: 'bold' } }
                };
            } else {
                scales.yOA = {
                    type: 'linear',
                    position: 'left',
                    title: { display: true, text: 'Valid Data Ratio (%)', font: { size: 10, weight: 'bold' }, color: '#3b82f6' },
                    min: 0,
                    max: 100,
                    grid: { color: '#f1f5f9' },
                    ticks: { color: '#3b82f6', font: { weight: 'bold' } }
                };
            }

            chartTradeoff = new Chart(ctx1, {
                type: 'line',
                data: {
                    labels: curve_thresholds.map(t => t.replace('_', ' ')),
                    datasets: datasets
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            display: true,
                            position: 'top',
                            labels: {
                                font: { size: 11, weight: 'bold' },
                                boxWidth: 14,
                                padding: 12
                            }
                        },
                        tooltip: {
                            mode: 'index',
                            intersect: false,
                            callbacks: {
                                label: function(context) {
                                    return `${context.dataset.label}: ${context.parsed.y !== null ? context.parsed.y.toFixed(2) + '%' : 'N/A'}`;
                                }
                            }
                        }
                    },
                    scales: scales,
                    onClick: (evt, elements) => {
                        if (elements.length > 0) {
                            const idx = elements[0].index;
                            thresholdSlider.value = idx;
                            updateThresholdDisplay();
                        }
                    }
                }
            });
        }

        // Resizable Sidebar implementation
        const sidebar = document.getElementById('sidebar');
        const resizeHandle = document.getElementById('resize-handle');
        let isResizing = false;

        resizeHandle.addEventListener('mousedown', (e) => {
            isResizing = true;
            resizeHandle.classList.add('active');
            document.body.style.cursor = 'col-resize';
            document.body.style.userSelect = 'none';
        });

        document.addEventListener('mousemove', (e) => {
            if (!isResizing) return;
            const newWidth = e.clientX;
            if (newWidth >= 320 && newWidth <= 800) {
                sidebar.style.width = `${newWidth}px`;
                map.invalidateSize();
            }
        });

        document.addEventListener('mouseup', () => {
            if (isResizing) {
                isResizing = false;
                resizeHandle.classList.remove('active');
                document.body.style.cursor = '';
                document.body.style.userSelect = '';
                map.invalidateSize();
            }
        });

        // Modal chart zooming/preview logic
        let modalChartInstance = null;

        function openChartModal(type) {
            const modal = document.getElementById('chart-modal');
            const titleEl = document.getElementById('modal-chart-title');
            const canvas = document.getElementById('modal-chart-canvas');
            
            modal.classList.remove('hidden');
            
            if (modalChartInstance) {
                modalChartInstance.destroy();
            }
            
            let sourceChart = chartTradeoff;
            let title = "Overall Accuracy vs. Valid Data Ratio Trade-off";
            
            if (!sourceChart) return;
            
            titleEl.textContent = title;
            const sourceConfig = sourceChart.config;
            
            modalChartInstance = new Chart(canvas.getContext('2d'), {
                type: sourceConfig.type,
                data: JSON.parse(JSON.stringify(sourceConfig.data)),
                options: {
                    ...sourceConfig.options,
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: sourceConfig.options.scales ? {
                        ...sourceConfig.options.scales,
                        yOA: sourceConfig.options.scales.yOA ? {
                            ...sourceConfig.options.scales.yOA,
                            ticks: { ...sourceConfig.options.scales.yOA.ticks, font: { size: 12, weight: 'bold' } },
                            title: { ...sourceConfig.options.scales.yOA.title, font: { size: 12, weight: 'bold' } }
                        } : undefined,
                        yValid: sourceConfig.options.scales.yValid ? {
                            ...sourceConfig.options.scales.yValid,
                            ticks: { ...sourceConfig.options.scales.yValid.ticks, font: { size: 12, weight: 'bold' } },
                            title: { ...sourceConfig.options.scales.yValid.title, font: { size: 12, weight: 'bold' } }
                        } : undefined,
                        x: sourceConfig.options.scales.x ? {
                            ...sourceConfig.options.scales.x,
                            ticks: { ...sourceConfig.options.scales.x.ticks, font: { size: 12, weight: 'bold' } }
                        } : undefined
                    } : undefined,
                    plugins: {
                        ...sourceConfig.options.plugins,
                        legend: {
                            ...sourceConfig.options.plugins.legend,
                            labels: { font: { size: 13, weight: 'bold' } }
                        }
                    }
                }
            });
        }
        
        function closeChartModal(event) {
            if (event && event.target !== document.getElementById('chart-modal')) return;
            const modal = document.getElementById('chart-modal');
            modal.classList.add('hidden');
            if (modalChartInstance) {
                modalChartInstance.destroy();
                modalChartInstance = null;
            }
        }

        // Tab switches
        tabStatsBtn.addEventListener('click', () => {
            tabStatsBtn.className = "w-1/2 py-3 text-center text-xs font-semibold text-blue-600 border-b-2 border-blue-600 focus:outline-none transition-colors";
            tabPlotsBtn.className = "w-1/2 py-3 text-center text-xs font-semibold text-gray-500 hover:text-gray-700 border-b-2 border-transparent focus:outline-none transition-colors";
            tabStatsContent.classList.remove('hidden');
            tabPlotsContent.classList.add('hidden');
        });

        tabPlotsBtn.addEventListener('click', () => {
            tabPlotsBtn.className = "w-1/2 py-3 text-center text-xs font-semibold text-blue-600 border-b-2 border-blue-600 focus:outline-none transition-colors";
            tabStatsBtn.className = "w-1/2 py-3 text-center text-xs font-semibold text-gray-500 hover:text-gray-700 border-b-2 border-transparent focus:outline-none transition-colors";
            tabPlotsContent.classList.remove('hidden');
            tabStatsContent.classList.add('hidden');
        });

        // Layer Mode Buttons
        modePointsBtn.addEventListener('click', () => {
            mapDisplayMode = "points";
            modePointsBtn.className = "flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold text-white bg-blue-600 shadow-sm border border-blue-600 focus:outline-none transition-all";
            modeGridsBtn.className = "flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold text-gray-600 bg-white border border-gray-200 focus:outline-none transition-all";
            renderMapLayers();
        });

        modeGridsBtn.addEventListener('click', () => {
            mapDisplayMode = "grids";
            modeGridsBtn.className = "flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold text-white bg-blue-600 shadow-sm border border-blue-600 focus:outline-none transition-all";
            modePointsBtn.className = "flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold text-gray-600 bg-white border border-gray-200 focus:outline-none transition-all";
            renderMapLayers();
        });

        // Dynamic change triggers
        regionSelector.addEventListener('change', updateYearSelector);
        yearSelector.addEventListener('change', updateValSetSelector);
        valSetSelector.addEventListener('change', handleDatasetChange);
        thresholdSlider.addEventListener('input', updateThresholdDisplay);

        // Initial setup
        updateYearSelector();
    </script>
</body>
</html>
"""

    html_content = html_content.replace("{raw_data_json}", raw_data_json)
    html_content = html_content.replace("{code_to_class_json}", json.dumps(CODE_TO_CLASS))
    html_content = html_content.replace("{class_colors_json}", json.dumps(CLASS_COLORS))

    with open(output_filepath, "w") as f:
        f.write(html_content)
    print(f"Generated threshold dashboard HTML page at {output_filepath}")

if __name__ == "__main__":
    main()
