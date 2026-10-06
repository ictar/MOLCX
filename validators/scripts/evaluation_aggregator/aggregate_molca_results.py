#!/usr/bin/env python3
import os
import sys
import re
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
import seaborn as sns

# Ensure workspace root is in sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))))
from config import consts
from utils.path import extract_tid, parse_region_year_from_dir
from utils.str_ops import normalize_label_name
from plot_molca_accuracy import plot_all as plot_accuracy_figures
from plot_molca_valid_ratio import plot_all as plot_valid_ratio_figures

def to_legend_label(name, code2label):
    """
    Map a class name as written in any input file ('Lichens_and_Mosses', 'Lichens and mosses')
    to the legend label. Returns None for 'No data'; raises for names not in the legend, which
    would otherwise end up as separate columns that never match the legend classes.
    """
    lookup = {normalize_label_name(label): label for label in code2label.values()}
    key = normalize_label_name(name)
    if key in lookup:
        return lookup[key]
    if key == normalize_label_name('No data'):
        return None
    raise ValueError(f"Class name '{name}' not in the legend: {list(code2label.values())}")

def standardize_cm_labels(cm_df, code2label):
    """Standardize confusion matrix index and columns to class labels robustly"""
    def to_label(value):
        try:
            val = int(float(value))
            return code2label.get(val, str(value))
        except (ValueError, TypeError):
            return to_legend_label(value, code2label)

    cm_df.index = [to_label(idx) for idx in cm_df.index]
    cm_df.columns = [to_label(col) for col in cm_df.columns]
    return cm_df

def product_name(dataset_dir):
    """
    Product a region / year folder belongs to: .../Static_products_processing/MOLCA/Africa_2019_UTM -> 'Static'.
    Products differ in resolution and validation samples, so the figures do not join them in one trend line.
    """
    name = Path(dataset_dir).parent.parent.name
    return name[:-len('_products_processing')] if name.endswith('_products_processing') else name

VALID_RATIO_QUANTILES = {'min': 0.0, 'p10': 0.1, 'p25': 0.25, 'p50': 0.5, 'p75': 0.75, 'p90': 0.9, 'max': 1.0}

def pixel_summary(tile_stats_df, area_df, code2label, keys):
    """
    Valid pixel ratio and class distribution of one region / year from the tile pixel counts.
    Returns (one valid ratio row, one class distribution row per legend class plus 'NoData').
    The tiles of a dataset have the same size, so the overall ratio (pixel-weighted) equals the tile mean;
    the tile quantiles show how unevenly the valid pixels are spread.
    """
    total = float(tile_stats_df['total_pixels'].sum())
    valid = float(tile_stats_df['valid_pixels'].sum())
    nodata = float(tile_stats_df['nodata_pixels'].sum())
    # Pixel size from the class areas (area_m2 / count): 30 m for historic, 10 m for static products
    pixel_area_m2 = np.nan
    if not area_df.empty:
        a = area_df[area_df['count'] > 0]
        if not a.empty:
            pixel_area_m2 = float((a['area_m2'] / a['count']).median())
    tile_ratio = tile_stats_df['valid_ratio']
    valid_row = {
        **keys,
        'pixel_size_m': round(np.sqrt(pixel_area_m2), 2) if not np.isnan(pixel_area_m2) else np.nan,
        'tiles': len(tile_stats_df),
        'total_pixels': total,
        'valid_pixels': valid,
        'nodata_pixels': nodata,
        'valid_ratio': valid / total if total > 0 else np.nan,
        'nodata_ratio': nodata / total if total > 0 else np.nan,
        **{f'tile_valid_ratio_{name}': float(tile_ratio.quantile(q)) for name, q in VALID_RATIO_QUANTILES.items()},
        'tiles_valid_ratio_below_10pct': int((tile_ratio < 0.1).sum()),
    }
    class_rows = []
    for cls in list(code2label.values()) + ['NoData']:
        col = f'px_cnt_{cls}'
        if cls == 'NoData':
            pixels = nodata
        else:
            pixels = float(tile_stats_df[col].sum()) if col in tile_stats_df.columns else 0.0
        class_rows.append({
            **keys,
            'class': cls,
            'pixels': pixels,
            'area_ha': pixels * pixel_area_m2 / 1e4,
            'ratio_of_total': pixels / total if total > 0 else np.nan,
            # NoData is not part of the valid pixels
            'ratio_of_valid': (pixels / valid if valid > 0 else np.nan) if cls != 'NoData' else np.nan,
        })
    return valid_row, class_rows

def round_or_none(value, ndigits=4):
    """Round for the dashboard JSON; NaN becomes None (null), which the dashboard shows as '--'"""
    return None if pd.isna(value) else round(float(value), ndigits)

def compute_metrics_from_cm(cm_df):
    """Compute accuracy metrics (OA, Kappa, PA, UA, F1) from confusion matrix DataFrame"""
    categories = list(cm_df.index)
    cm = cm_df.values
    total_sum = cm.sum()
    if total_sum == 0:
        return None
        
    diagonal_sum = np.diag(cm).sum()
    oa = diagonal_sum / total_sum
    
    row_sums = cm.sum(axis=1)
    col_sums = cm.sum(axis=0)
    
    # Kappa calculation. pe = 1 when reference and prediction are both a single class (typically tiles
    # with 1-2 samples): Kappa is 0/0 there, NaN as in sklearn, not 1.0 (which inflates tile-level means)
    pe = np.sum(row_sums * col_sums) / (total_sum * total_sum)
    kappa = (oa - pe) / (1.0 - pe) if pe < 1.0 else np.nan
        
    class_metrics = {}
    for idx, cat in enumerate(categories):
        r_sum = row_sums[idx]
        c_sum = col_sums[idx]
        diag = cm[idx, idx]
        
        # Undefined metrics are NaN, not 0: PA needs reference samples of the class, UA needs
        # predictions of it, F1 needs reference samples (no predictions -> PA = 0 -> F1 = 0).
        pa = diag / r_sum if r_sum > 0 else np.nan
        ua = diag / c_sum if c_sum > 0 else np.nan
        if r_sum == 0:
            f1 = np.nan
        elif c_sum == 0 or diag == 0:
            f1 = 0.0
        else:
            f1 = 2 * (pa * ua) / (pa + ua)
        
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
    parser = argparse.ArgumentParser(description="Aggregate point validation results and pixel stats across regions and years.")
    parser.add_argument("--input_dirs", nargs="+", required=True, help="Input directories to scan for results.")
    parser.add_argument("--out_dir", type=Path, default=Path("validation_summary"), help="Output directory for aggregated results.")
    args = parser.parse_args()
    
    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    
    # Load class mapping from MOLCA legend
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
    
    results = []
    overall_results = []
    valid_ratio_rows = []
    class_distribution_rows = []
    
    # Track datasets to generate dashboard
    dashboard_data = {}
    dataset_paths = {}
    
    # Scan input directories
    scan_paths = [Path(d) for d in args.input_dirs]
    for scan_path in scan_paths:
        print(f"Scanning directory: {scan_path}")
        if not scan_path.exists():
            print(f"Warning: path {scan_path} does not exist.")
            continue
            
        # Search for directories containing Stats and Validation
        for path in scan_path.rglob("*"):
            if path.is_dir() and ((path / "Stats").exists() or (path / "Validation").exists()): # note that for 2024, we don't have validation yet, but we can still process stats
                region, year = parse_region_year_from_dir(path.name)
                if not region or not year:
                    continue
                    
                print(f"Found results for Region: {region}, Year: {year}")
                dataset_key = f"{region}_{year}"
                # The same region / year in two input folders (e.g. Cycle1_processing and Historic_products_processing)
                # would be mixed: the CSVs keep the first, the dashboard the last
                if dataset_key in dataset_paths:
                    raise ValueError(f"{dataset_key} found twice: {dataset_paths[dataset_key]} and {path}. "
                                     "Pass input folders that hold each region / year once.")
                dataset_paths[dataset_key] = path
                
                # 1. Load Overall Point Validation accuracy
                overall_metrics_path = path / "Validation" / "total_classification_report.csv"
                overall_summary_path = path / "Validation" / "total_all_metrics_summary.csv"
                overall_cm_path = path / "Validation" / "total_confusion_matrix.csv"
                
                overall_oa = np.nan
                overall_kappa = np.nan
                overall_n = 0
                overall_class_metrics = {}
                overall_cm_dict = {}
                
                if overall_summary_path.exists():
                    try:
                        summary_df = pd.read_csv(overall_summary_path)
                        if 'Metric' in summary_df.columns and 'Value' in summary_df.columns:
                            oa_rows = summary_df.loc[summary_df['Metric'] == 'Overall_Accuracy', 'Value']
                            if not oa_rows.empty:
                                overall_oa = float(oa_rows.values[0])
                            kappa_rows = summary_df.loc[summary_df['Metric'] == 'Kappa', 'Value']
                            if not kappa_rows.empty:
                                overall_kappa = float(kappa_rows.values[0])
                    except Exception as e:
                        print(f"Error reading overall summary for {dataset_key}: {e}")
                        
                overall_predicted = {}
                if overall_cm_path.exists():
                    try:
                        cm_df = pd.read_csv(overall_cm_path, index_col=0)
                        cm_df = standardize_cm_labels(cm_df, code2label)
                        # Drop any NaN names
                        cm_df = cm_df.loc[cm_df.index.notna(), cm_df.columns.notna()]
                        overall_cm_dict = {
                            'classes': list(cm_df.index),
                            'matrix': cm_df.values.tolist()
                        }
                        overall_predicted = cm_df.sum(axis=0).to_dict()
                    except Exception as e:
                        print(f"Error reading overall confusion matrix for {dataset_key}: {e}")

                if overall_metrics_path.exists():
                    try:
                        metrics_df = pd.read_csv(overall_metrics_path)
                        for _, row in metrics_df.iterrows():
                            cls_name = row.get('Class')
                            if pd.isna(cls_name) or cls_name in ('macro avg', 'weighted avg', 'accuracy'):
                                continue
                            cls_name = to_legend_label(cls_name, code2label)
                            if cls_name is None:
                                continue
                            support = int(row.get('Support', 0))
                            pa = float(row.get('Producer_Accuracy', row.get('PA', 0)))
                            ua = float(row.get('User_Accuracy', row.get('UA', 0)))
                            f1 = float(row.get('F1_Score', row.get('F1', 0)))
                            # The report writes 0 for undefined metrics; store them as NaN
                            if support == 0:
                                pa, f1 = np.nan, np.nan
                            if overall_predicted and overall_predicted.get(cls_name, 0) == 0:
                                ua = np.nan
                            overall_class_metrics[cls_name] = {
                                'PA': pa,
                                'UA': ua,
                                'F1': f1,
                                'Support': support
                            }
                        # Calculate total validation samples
                        overall_n = sum(metrics['Support'] for metrics in overall_class_metrics.values())
                    except Exception as e:
                        print(f"Error reading overall class metrics for {dataset_key}: {e}")

                # 2. Load overall area stats
                overall_area_path = path / "Stats" / "overall" / "overall_pixel_counts_per_class.csv"
                overall_areas = {}
                if overall_area_path.exists():
                    try:
                        area_df = pd.read_csv(overall_area_path)
                        for _, row in area_df.iterrows():
                            label = row.get('label')
                            area_ha = float(row.get('area_ha', 0))
                            percentage = float(row.get('percentage', 0))
                            if not pd.isna(label):
                                label = to_legend_label(label, code2label)
                            if label is not None and not pd.isna(label):
                                overall_areas[label] = {
                                    'area_ha': area_ha,
                                    'percentage': percentage
                                }
                    except Exception as e:
                        print(f"Error reading overall area stats for {dataset_key}: {e}")
                
                # 3. Read tile geometries and bounds from tile_stats.gpkg
                tile_geoms = {}
                tile_stats_df = pd.DataFrame()
                gpkg_path = path / "Stats" / "overall" / "tile_stats.gpkg"
                if gpkg_path.exists():
                    try:
                        tile_gdf = gpd.read_file(gpkg_path, layer="tile_stats")
                        tile_stats_df = pd.DataFrame(tile_gdf.drop(columns='geometry'))
                        tile_stats_df.set_index('tile_id', inplace=True)
                        # Drop duplicates
                        tile_stats_df = tile_stats_df.loc[~tile_stats_df.index.duplicated(keep='last')]
                        for _, row in tile_gdf.iterrows():
                            tile_geoms[str(row['tile_id'])] = row['geometry']
                        # Class ratio columns are written with underscores (px_ratio_Lichens_and_Mosses):
                        # rename them to the legend labels used everywhere else
                        tile_stats_df = tile_stats_df.rename(columns={
                            col: f"{prefix}{to_legend_label(col[len(prefix):], code2label)}"
                            for col in tile_stats_df.columns
                            for prefix in ('px_ratio_', 'px_cnt_') if col.startswith(prefix)
                        })
                    except Exception as e:
                        print(f"Error reading GeoPackage {gpkg_path}: {e}")

                if not tile_stats_df.empty:
                    raw_areas = pd.read_csv(overall_area_path) if overall_area_path.exists() else pd.DataFrame()
                    valid_row, class_rows = pixel_summary(
                        tile_stats_df, raw_areas, code2label, {'region': region, 'year': year, 'product': product_name(path)})
                    valid_ratio_rows.append(valid_row)
                    class_distribution_rows += class_rows

                # Add to overall results list
                overall_results.append({
                    'region': region,
                    'year': year,
                    'product': product_name(path),
                    'overall_oa': overall_oa,
                    'overall_kappa': overall_kappa,
                    'total_samples': overall_n,
                    'overall_valid_ratio': tile_stats_df['valid_ratio'].mean() if not tile_stats_df.empty and 'valid_ratio' in tile_stats_df.columns else np.nan,
                    'class_performance': overall_class_metrics,
                    'class_areas': overall_areas
                })
                        
                # 4. Load Landscape Ecology Metrics
                landscape_metrics_df = pd.DataFrame()
                landscape_csv = path / "Stats" / "overall" / "landscape_ecology_metrics.csv"
                if landscape_csv.exists():
                    try:
                        landscape_metrics_df = pd.read_csv(landscape_csv, index_col=0)
                        # Drop duplicates
                        landscape_metrics_df = landscape_metrics_df.loc[~landscape_metrics_df.index.duplicated(keep='last')]
                    except Exception as e:
                        print(f"Error reading landscape metrics {landscape_csv}: {e}")
                
                # 5. Build mapping of tile_id to Validation confusion matrix files
                validation_dir = path / "Validation"
                tid2cm_fp = {}
                if validation_dir.exists():
                    cm_files = list(validation_dir.glob("*_confusion_matrix.csv"))
                    for cm_fp in cm_files:
                        if cm_fp.name.startswith(("total_", "._")):
                            continue
                        tid = extract_tid(cm_fp.name)
                        if tid != "UNKNOWN":
                            tid2cm_fp[tid] = cm_fp
                else:
                    print(f"Warning: Validation directory does not exist for {dataset_key}. Skipping tile-level validation metrics.")
                
                # Gather all tile IDs from tile_stats_df or fallback to tid2cm_fp keys
                all_tids = list(tile_stats_df.index) if not tile_stats_df.empty else list(tid2cm_fp.keys())
                all_tids = sorted(list(set(all_tids)))
                
                tile_geojson_features = []
                dataset_tiles = []
                available_classes = list(code2label.values())
                
                for tid in all_tids:
                    cm_fp = tid2cm_fp.get(tid)
                    has_val = False
                    metrics = None
                    cm_df = None
                    
                    if cm_fp is not None and cm_fp.exists():
                        try:
                            cm_df = pd.read_csv(cm_fp, index_col=0)
                            cm_df = standardize_cm_labels(cm_df, code2label)
                            cm_df = cm_df.loc[cm_df.index.notna(), cm_df.columns.notna()]
                            metrics = compute_metrics_from_cm(cm_df)
                            if metrics:
                                has_val = True
                        except Exception as e:
                            print(f"Error processing confusion matrix for tile {tid}: {e}")
                            
                    # Retrieve landscape metrics
                    shdi = np.nan
                    sidi = np.nan
                    shei = np.nan
                    if not landscape_metrics_df.empty and tid in landscape_metrics_df.index:
                        try:
                            shdi = float(landscape_metrics_df.loc[tid, 'SHDI'])
                            sidi = float(landscape_metrics_df.loc[tid, 'SIDI'])
                            shei = float(landscape_metrics_df.loc[tid, 'SHEI'])
                        except KeyError as e:
                            print(f"Warning: missing landscape metric column for tile {tid} ({dataset_key}): {e}")

                    # Retrieve valid and nodata ratios
                    valid_ratio = np.nan
                    nodata_ratio = np.nan
                    if not tile_stats_df.empty and tid in tile_stats_df.index:
                        try:
                            valid_ratio = float(tile_stats_df.loc[tid, 'valid_ratio'])
                            nodata_ratio = float(tile_stats_df.loc[tid, 'nodata_ratio'])
                        except KeyError as e:
                            print(f"Warning: missing tile stats column for tile {tid} ({dataset_key}): {e}")
                        
                    # Combine tile metrics for CSV
                    tile_prop = {
                        'region': region,
                        'year': year,
                        'tile_id': tid,
                        'samples_count': metrics['N'] if has_val else 0,
                        'tile_oa': metrics['OA'] if has_val else np.nan,
                        'tile_kappa': metrics['Kappa'] if has_val else np.nan,
                        'SHDI': shdi,
                        'SIDI': sidi,
                        'SHEI': shei,
                        'valid_ratio': valid_ratio,
                        'nodata_ratio': nodata_ratio
                    }
                    
                    # Add class proportions and validation metrics
                    class_metrics_merged = {}
                    for cls in available_classes:
                        # Retrieve class proportion
                        ratio_col = f'px_ratio_{cls}'
                        c_ratio = np.nan
                        if not tile_stats_df.empty and tid in tile_stats_df.index:
                            # tile_stats only has columns for classes present in the dataset: absent = 0 pixels
                            c_ratio = float(tile_stats_df.loc[tid, ratio_col]) if ratio_col in tile_stats_df.columns else 0.0
                        tile_prop[f'ratio_{cls}'] = c_ratio
                            
                        # Retrieve validation metrics if available
                        if has_val and metrics and cls in metrics['Class_Metrics']:
                            m_info = metrics['Class_Metrics'][cls]
                            tile_prop[f'PA_{cls}'] = m_info['PA']
                            tile_prop[f'UA_{cls}'] = m_info['UA']
                            tile_prop[f'F1_{cls}'] = m_info['F1']
                            tile_prop[f'samples_{cls}'] = m_info['Support']
                            
                            class_metrics_merged[cls] = {
                                'pa': round_or_none(m_info['PA']),
                                'ua': round_or_none(m_info['UA']),
                                'f1': round_or_none(m_info['F1']),
                                'support': m_info['Support'],
                                'ratio': round_or_none(c_ratio)
                            }
                        else:
                            tile_prop[f'PA_{cls}'] = np.nan
                            tile_prop[f'UA_{cls}'] = np.nan
                            tile_prop[f'F1_{cls}'] = np.nan
                            tile_prop[f'samples_{cls}'] = 0
                            
                            class_metrics_merged[cls] = {
                                'pa': None,
                                'ua': None,
                                'f1': None,
                                'support': 0,
                                'ratio': round_or_none(c_ratio)
                            }
                            
                    results.append(tile_prop)
                    
                    # Prepare tile properties for dashboard list & popups
                    feat_properties = {
                        'tile_id': tid,
                        'oa': round(metrics['OA'], 4) if has_val else None,
                        'kappa': round_or_none(metrics['Kappa']) if has_val else None,
                        'N': metrics['N'] if has_val else 0,
                        'shdi': round(shdi, 4) if not pd.isna(shdi) else None,
                        'valid_ratio': round(valid_ratio, 4) if not pd.isna(valid_ratio) else None,
                        'metrics': class_metrics_merged,
                        'cm': {
                            'classes': list(cm_df.index),
                            'matrix': cm_df.values.tolist()
                        } if has_val and cm_df is not None else None
                    }
                    dataset_tiles.append(feat_properties)
                    
                    # Prepare dashboard geojson feature
                    geom = tile_geoms.get(tid)
                    if geom is not None:
                        geojson_feature = {
                            'type': 'Feature',
                            'geometry': geom.__geo_interface__,
                            'properties': feat_properties
                        }
                        tile_geojson_features.append(geojson_feature)
                        
                # Store dashboard data for this region/year
                dashboard_data[dataset_key] = {
                    'region': region,
                    'year': year,
                    'overall': {
                        'oa': round(overall_oa, 4) if not pd.isna(overall_oa) else None,
                        'kappa': round(overall_kappa, 4) if not pd.isna(overall_kappa) else None,
                        'N': overall_n,
                        # NaN is not valid JSON: undefined class metrics go to the dashboard as null
                        'class_performance': {
                            cls: {k: (None if pd.isna(v) else v) for k, v in m.items()}
                            for cls, m in overall_class_metrics.items()
                        },
                        'class_areas': overall_areas,
                        'cm': overall_cm_dict
                    },
                    'tiles': dataset_tiles,
                    'geojson': {
                        'type': 'FeatureCollection',
                        'features': tile_geojson_features
                    }
                }

    if not results:
        print("Error: No tile-level validation results found.")
        return
        
    # Create final dataframes
    df_tiles = pd.DataFrame(results)
    df_tiles = df_tiles.drop_duplicates(subset=['region', 'year', 'tile_id'])
    df_tiles.to_csv(out_dir / "compiled_evaluation_tiles.csv", index=False)
    print(f"Saved compiled tile-level validation results to {out_dir / 'compiled_evaluation_tiles.csv'}")
    
    # Process overall results to write compiled overall summary
    overall_rows = []
    for item in overall_results:
        row = {
            'region': item['region'],
            'year': item['year'],
            'product': item['product'],
            'overall_oa': item['overall_oa'],
            'overall_kappa': item['overall_kappa'],
            'total_samples': item['total_samples'],
            'overall_valid_ratio': item.get('overall_valid_ratio', np.nan)
        }
        # Add class-wise F1, PA, UA, Area
        for cls_name, metrics in item['class_performance'].items():
            row[f'F1_{cls_name}'] = metrics['F1']
            row[f'PA_{cls_name}'] = metrics['PA']
            row[f'UA_{cls_name}'] = metrics['UA']
            row[f'samples_{cls_name}'] = metrics['Support']
            
        for cls_name, area_info in item['class_areas'].items():
            row[f'area_ha_{cls_name}'] = area_info['area_ha']
            row[f'ratio_{cls_name}'] = area_info['percentage'] / 100.0
            
        overall_rows.append(row)
        
    df_overall = pd.DataFrame(overall_rows)
    df_overall = df_overall.drop_duplicates(subset=['region', 'year'])
    df_overall.to_csv(out_dir / "compiled_evaluation_overall.csv", index=False)
    print(f"Saved compiled overall validation results to {out_dir / 'compiled_evaluation_overall.csv'}")

    # Valid pixel ratio (one row per region / year) and class distribution (one row per region / year / class)
    sort_keys = ['region', 'year']
    pd.DataFrame(valid_ratio_rows).sort_values(sort_keys).to_csv(out_dir / "compiled_evaluation_valid_ratio.csv", index=False)
    pd.DataFrame(class_distribution_rows).sort_values(sort_keys, kind='stable').to_csv(
        out_dir / "compiled_evaluation_class_distribution.csv", index=False)
    print(f"Saved valid ratio and class distribution to {out_dir}")
    
    # ------------------ GENERATE CHARTS ------------------
    print("Generating statistical analysis charts...")
    plot_dir = out_dir / "plots"
    plot_dir.mkdir(exist_ok=True)
    sns.set_theme(style="whitegrid", context="talk")
    
    # 1. Accuracy vs Landscape Complexity (SHDI)
    if 'SHDI' in df_tiles.columns and 'tile_oa' in df_tiles.columns:
        plt.figure(figsize=(10, 8))
        df_plot = df_tiles.dropna(subset=['SHDI', 'tile_oa'])
        if not df_plot.empty:
            sns.scatterplot(data=df_plot, x='SHDI', y='tile_oa', hue='region', style='year', s=100, alpha=0.8)
            sns.regplot(data=df_plot, x='SHDI', y='tile_oa', scatter=False, color='red', line_kws={'linestyle': '--'})
            plt.title("Tile-level Accuracy (OA) vs. Landscape Diversity (SHDI)", fontsize=14, fontweight='bold', pad=15)
            plt.xlabel("Shannon Diversity Index (SHDI)")
            plt.ylabel("Overall Accuracy (OA)")
            plt.ylim(0, 1.05)
            plt.tight_layout()
            plt.savefig(plot_dir / "accuracy_vs_landscape_diversity.png", dpi=300)
            plt.close()
            
    # 2. Class F1-Score vs Class Ratio
    melted_records = []
    for _, r in df_tiles.iterrows():
        for col in df_tiles.columns:
            if col.startswith('F1_'):
                cls_name = col.replace('F1_', '')
                f1_val = r[col]
                ratio_val = r.get(f'ratio_{cls_name}', np.nan)
                if not pd.isna(f1_val) and not pd.isna(ratio_val):
                    melted_records.append({
                        'region': r['region'],
                        'year': r['year'],
                        'class': cls_name,
                        'F1_Score': f1_val,
                        'Area_Ratio': ratio_val
                    })
    if melted_records:
        df_melted = pd.DataFrame(melted_records)
        plt.figure(figsize=(12, 9))
        sns.scatterplot(data=df_melted, x='Area_Ratio', y='F1_Score', hue='class', style='region', s=80, alpha=0.7)
        plt.title("Class-level F1-Score vs. Class Occupancy Ratio", fontsize=14, fontweight='bold', pad=15)
        plt.xlabel("Class Area Ratio in Tile")
        plt.ylabel("F1-Score")
        plt.ylim(0, 1.05)
        plt.legend(bbox_to_anchor=(1.02, 1), loc='upper left')
        plt.tight_layout()
        plt.savefig(plot_dir / "class_f1_vs_class_ratio.png", dpi=300)
        plt.close()

    # 3. Accuracy by year, class accuracy / samples and class composition (PNG + SVG) in <out_dir>/figures.
    # Replaces the former temporal_trend_* plots, which drew accuracy and area ratio on two y-axes.
    plot_accuracy_figures(out_dir, out_dir / "figures")
    # Valid pixel ratio and class distribution figures; every figure family also writes its values to figures/data
    plot_valid_ratio_figures(out_dir, out_dir / "figures")

    # ------------------ GENERATE HTML DASHBOARD ------------------
    print("Generating interactive leaflet dashboard...")
    generate_dashboard(dashboard_data, out_dir / "evaluation_dashboard.html")

def generate_dashboard(data, output_path):
    """Generate interactive Leaflet HTML dashboard with dynamic metrics, resizable sidebar and modal charts"""
    data_json = json.dumps(data)
    
    html_content = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MOLCA Evaluation Dashboard</title>
    <!-- Tailwind CSS -->
    <script src="https://cdn.tailwindcss.com"></script>
    <!-- Google Fonts -->
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700&display=swap" rel="stylesheet">
    <!-- Leaflet -->
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    
    <!-- Chart.js and Zoom/Pan dependencies -->
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/hammerjs@2.0.8"></script>
    <script src="https://cdn.jsdelivr.net/npm/chartjs-plugin-zoom"></script>
    
    <style>
        body {
            font-family: 'Outfit', sans-serif;
            background-color: #f8fafc;
            color: #1e293b;
        }
        #map {
            height: 100%;
            width: 100%;
            background-color: #f8fafc;
        }
        .custom-scrollbar::-webkit-scrollbar {
            width: 6px;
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
        /* Color classes for cells in light mode */
        .diag-cell {
            background-color: rgba(37, 99, 235, 0.15);
            color: #1e3a8a;
        }
        .error-cell {
            background-color: rgba(220, 38, 38, 0.1);
            color: #991b1b;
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
<body class="overflow-hidden select-none h-screen w-screen relative">

    <!-- Layout Wrapper containing flex items -->
    <div class="flex h-screen w-screen overflow-hidden relative z-0">
        <!-- Sidebar Container -->
        <aside id="sidebar" class="w-[450px] min-w-[320px] max-w-[800px] bg-white border-r border-gray-200 flex flex-col flex-shrink-0 h-full z-10 shadow-xl select-text">
            <!-- Header -->
            <div class="p-5 border-b border-gray-200 bg-gray-50">
                <h1 class="text-lg font-bold text-gray-900 flex items-center gap-2">
                    <span class="w-3 h-3 rounded-full bg-blue-600 animate-pulse"></span>
                    MOLCA Evaluation
                </h1>
                <p class="text-xs text-gray-500 mt-1">Interactive Quality Evaluation Dashboard</p>
            </div>

            <!-- Selectors -->
            <div class="p-4 border-b border-gray-200 bg-white space-y-3">
                <div class="grid grid-cols-2 gap-3">
                    <div>
                        <label class="block text-[10px] font-semibold text-gray-500 uppercase tracking-wider mb-1">Select Region</label>
                        <select id="region-selector" class="w-full bg-white border border-gray-300 rounded-lg py-2 px-2.5 text-xs text-gray-800 focus:outline-none focus:border-blue-500 transition-colors">
                            <!-- Dynamic -->
                        </select>
                    </div>
                    <div>
                        <label class="block text-[10px] font-semibold text-gray-500 uppercase tracking-wider mb-1">Select Year</label>
                        <select id="year-selector" class="w-full bg-white border border-gray-300 rounded-lg py-2 px-2.5 text-xs text-gray-800 focus:outline-none focus:border-blue-500 transition-colors">
                            <!-- Dynamic -->
                        </select>
                    </div>
                </div>
                <div>
                    <label class="block text-[10px] font-semibold text-gray-500 uppercase tracking-wider mb-1">Map Color Metric</label>
                    <select id="metric-selector" class="w-full bg-white border border-gray-300 rounded-lg py-2 px-2.5 text-xs text-gray-800 focus:outline-none focus:border-blue-500 transition-colors">
                        <option value="oa">Overall Accuracy (OA)</option>
                        <option value="kappa">Kappa Score</option>
                        <option value="valid_ratio">Valid Pixel Ratio</option>
                        <!-- Dynamic class ratio options -->
                    </select>
                </div>
            </div>

            <!-- Tab Header -->
            <div class="flex border-b border-gray-200 bg-gray-50">
                <button id="tab-stats-btn" class="w-1/2 py-3 text-center text-xs font-semibold text-blue-600 border-b-2 border-blue-600 focus:outline-none transition-colors">
                    Accuracy Stats
                </button>
                <button id="tab-plots-btn" class="w-1/2 py-3 text-center text-xs font-semibold text-gray-500 hover:text-gray-700 border-b-2 border-transparent focus:outline-none transition-colors">
                    Analysis Plots
                </button>
            </div>

            <!-- Tab Contents -->
            <div class="flex-grow overflow-y-auto custom-scrollbar p-5 bg-white">
                
                <!-- Tab 1: Stats Content -->
                <div id="tab-stats-content" class="space-y-6">
                    <!-- Title Section -->
                    <div class="flex justify-between items-center">
                        <h2 id="panel-title" class="text-sm font-bold text-gray-900">Overall Statistics</h2>
                        <button id="back-to-overall-btn" class="hidden text-xs bg-blue-600 hover:bg-blue-700 text-white font-semibold py-1.5 px-3 rounded-lg transition-colors">
                            Back to Overall
                        </button>
                    </div>

                    <!-- Core Stats Grid -->
                    <div class="grid grid-cols-3 gap-3">
                        <div class="bg-gray-50 p-3 rounded-xl border border-gray-200 text-center shadow-sm">
                            <div class="text-[9px] font-semibold text-gray-500 uppercase tracking-wider">Accuracy (OA)</div>
                            <div id="stat-oa" class="text-base font-bold text-emerald-600 mt-1">--</div>
                        </div>
                        <div class="bg-gray-50 p-3 rounded-xl border border-gray-200 text-center shadow-sm">
                            <div class="text-[9px] font-semibold text-gray-500 uppercase tracking-wider">Kappa</div>
                            <div id="stat-kappa" class="text-base font-bold text-cyan-600 mt-1">--</div>
                        </div>
                        <div class="bg-gray-50 p-3 rounded-xl border border-gray-200 text-center shadow-sm">
                            <div class="text-[9px] font-semibold text-gray-500 uppercase tracking-wider">Samples (N)</div>
                            <div id="stat-n" class="text-base font-bold text-purple-600 mt-1">--</div>
                        </div>
                    </div>

                    <!-- Additional Tile Metrics (SHDI and Valid Ratio) -->
                    <div id="tile-extra-metrics" class="grid grid-cols-2 gap-3 hidden">
                        <div class="bg-gray-50 p-2.5 rounded-xl border border-gray-200 text-center shadow-sm">
                            <div class="text-[9px] font-semibold text-gray-500 uppercase tracking-wider">Landscape SHDI</div>
                            <div id="stat-shdi" class="text-sm font-bold text-gray-800 mt-1">--</div>
                        </div>
                        <div class="bg-gray-50 p-2.5 rounded-xl border border-gray-200 text-center shadow-sm">
                            <div class="text-[9px] font-semibold text-gray-500 uppercase tracking-wider">Valid Ratio</div>
                            <div id="stat-valid-ratio" class="text-sm font-bold text-gray-800 mt-1">--</div>
                        </div>
                    </div>

                    <!-- Class Performance Table -->
                    <div class="space-y-2">
                        <h3 class="text-[10px] font-semibold text-gray-500 uppercase tracking-wider">Class Accuracy Metrics</h3>
                        <div class="overflow-hidden border border-gray-200 rounded-xl bg-white shadow-sm">
                            <table class="w-full text-left text-xs border-collapse">
                                <thead id="metrics-table-header">
                                    <!-- Dynamic -->
                                </thead>
                                <tbody id="metrics-table-body" class="divide-y divide-gray-200/50">
                                    <!-- Dynamic -->
                                </tbody>
                            </table>
                        </div>
                    </div>

                    <!-- Land Cover Area Distribution Section -->
                    <div id="area-distribution-section" class="space-y-2">
                        <h3 class="text-[10px] font-semibold text-gray-500 uppercase tracking-wider">Land Cover Area Distribution</h3>
                        <div class="overflow-hidden border border-gray-200 rounded-xl bg-white shadow-sm">
                            <table class="w-full text-left text-xs border-collapse">
                                <thead>
                                    <tr class="bg-gray-50 text-gray-600 font-semibold border-b border-gray-200">
                                        <th class="p-2.5">Class</th>
                                        <th class="p-2.5 text-right">Area (ha)</th>
                                        <th class="p-2.5 text-right">Ratio</th>
                                    </tr>
                                </thead>
                                <tbody id="area-table-body" class="divide-y divide-gray-200/50">
                                    <!-- Dynamic -->
                                </tbody>
                            </table>
                        </div>
                    </div>

                    <!-- Confusion Matrix Panel -->
                    <div class="space-y-2">
                        <h3 class="text-[10px] font-semibold text-gray-500 uppercase tracking-wider">Confusion Matrix</h3>
                        <div class="overflow-x-auto border border-gray-200 rounded-xl bg-white p-3 shadow-sm">
                            <table id="confusion-matrix-table" class="min-w-full text-center text-[10px] border-collapse">
                                <!-- Dynamic -->
                            </table>
                        </div>
                        <div class="text-[9px] text-gray-400 italic text-center">Rows: Reference (True) | Columns: Classification (Predicted)</div>
                    </div>

                    <!-- Explore Tiles Section -->
                    <div id="explore-tiles-section" class="space-y-2 pt-4 border-t border-gray-100">
                        <h3 class="text-[10px] font-semibold text-gray-500 uppercase tracking-wider">Explore Individual Tiles</h3>
                        <div class="flex gap-2">
                            <select id="tile-dropdown-selector" class="flex-grow bg-white border border-gray-200 rounded-lg py-1.5 px-3 text-xs text-gray-700 focus:outline-none focus:border-blue-500 transition-colors shadow-sm">
                                <option value="">-- Select a Tile --</option>
                            </select>
                            <button id="view-tile-btn" class="bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold py-1.5 px-4 rounded-lg transition-colors shadow-sm">View</button>
                        </div>
                    </div>
                </div>

                <!-- Tab 2: Plots Content (hidden by default) -->
                <div id="tab-plots-content" class="space-y-6 hidden">
                    <div class="space-y-6">
                        <!-- Plot 1: Region Temporal Trend -->
                        <div class="bg-gray-50 p-4 rounded-xl border border-gray-200 shadow-sm cursor-pointer hover:shadow-md transition-shadow" onclick="openChartModal('temporal')">
                            <div class="flex justify-between items-center mb-3" onclick="event.stopPropagation()">
                                <div class="flex flex-col">
                                    <h4 class="text-xs font-bold text-gray-800 uppercase tracking-wider">Temporal Accuracy & Area</h4>
                                    <select id="temporal-class-selector" class="mt-1 bg-white border border-gray-200 rounded py-0.5 px-1.5 text-[9px] text-gray-600 focus:outline-none focus:border-blue-500 transition-colors">
                                        <!-- Dynamic options -->
                                    </select>
                                </div>
                                <div class="flex items-center gap-1.5">
                                    <button onclick="if(chartTemporal) chartTemporal.resetZoom()" class="text-[9px] bg-white hover:bg-gray-100 text-blue-600 border border-gray-200 font-semibold py-0.5 px-2 rounded transition-colors shadow-sm">Reset</button>
                                    <button onclick="openChartModal('temporal')" class="text-[9px] bg-blue-50 hover:bg-blue-100 text-blue-600 font-semibold py-0.5 px-2 rounded transition-colors shadow-sm">Maximize</button>
                                </div>
                            </div>
                            <div class="relative h-[250px] w-full bg-white rounded-lg p-2 border border-gray-100">
                                <canvas id="chart-temporal"></canvas>
                            </div>
                        </div>
                        
                        <!-- Plot 2: Accuracy vs. Landscape Diversity -->
                        <div class="bg-gray-50 p-4 rounded-xl border border-gray-200 shadow-sm cursor-pointer hover:shadow-md transition-shadow" onclick="openChartModal('diversity')">
                            <div class="flex justify-between items-center mb-3" onclick="event.stopPropagation()">
                                <h4 class="text-xs font-bold text-gray-800 uppercase tracking-wider">Accuracy (OA) vs. SHDI</h4>
                                <div class="flex items-center gap-1.5">
                                    <button onclick="if(chartDiversity) chartDiversity.resetZoom()" class="text-[9px] bg-white hover:bg-gray-100 text-blue-600 border border-gray-200 font-semibold py-0.5 px-2 rounded transition-colors shadow-sm">Reset</button>
                                    <button onclick="openChartModal('diversity')" class="text-[9px] bg-blue-50 hover:bg-blue-100 text-blue-600 font-semibold py-0.5 px-2 rounded transition-colors shadow-sm">Maximize</button>
                                </div>
                            </div>
                            <div class="relative h-[250px] w-full bg-white rounded-lg p-2 border border-gray-100">
                                <canvas id="chart-diversity"></canvas>
                            </div>
                            <p class="text-[9px] text-gray-400 mt-1 text-center">Click to maximize. Scroll to zoom, drag to pan.</p>
                        </div>
                        
                        <!-- Plot 3: Class Metric vs. Occupancy Ratio -->
                        <div class="bg-gray-50 p-4 rounded-xl border border-gray-200 shadow-sm cursor-pointer hover:shadow-md transition-shadow" onclick="openChartModal('f1')">
                            <div class="flex justify-between items-center mb-3" onclick="event.stopPropagation()">
                                <div class="flex flex-col">
                                    <h4 id="f1-chart-title-text" class="text-xs font-bold text-gray-800 uppercase tracking-wider">Class F1-Score vs. Occupancy Ratio</h4>
                                    <select id="f1-metric-selector" class="mt-1 bg-white border border-gray-200 rounded py-0.5 px-1.5 text-[9px] text-gray-600 focus:outline-none focus:border-blue-500 transition-colors">
                                        <option value="f1">F1-Score</option>
                                        <option value="pa">Producer's Accuracy (PA)</option>
                                        <option value="ua">User's Accuracy (UA)</option>
                                        <option value="oa">Overall Accuracy (OA)</option>
                                    </select>
                                </div>
                                <div class="flex items-center gap-1.5">
                                    <button onclick="if(chartF1Ratio) chartF1Ratio.resetZoom()" class="text-[9px] bg-white hover:bg-gray-100 text-blue-600 border border-gray-200 font-semibold py-0.5 px-2 rounded transition-colors shadow-sm">Reset</button>
                                    <button onclick="openChartModal('f1')" class="text-[9px] bg-blue-50 hover:bg-blue-100 text-blue-600 font-semibold py-0.5 px-2 rounded transition-colors shadow-sm">Maximize</button>
                                </div>
                            </div>
                            <div class="relative h-[250px] w-full bg-white rounded-lg p-2 border border-gray-100">
                                <canvas id="chart-f1-ratio"></canvas>
                            </div>
                            <p class="text-[9px] text-gray-400 mt-1 text-center">Click to maximize. Scroll to zoom, drag to pan.</p>
                        </div>
                    </div>
                </div>

            </div>
        </aside>

        <!-- Resize handle bar -->
        <div id="resize-handle" class="w-1 bg-gray-200 hover:w-1.5 hover:bg-blue-500 cursor-col-resize h-full flex-shrink-0 z-20 transition-all"></div>

        <!-- Map Container -->
        <main class="flex-grow relative h-full select-text">
            <div id="map"></div>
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
                <div class="flex items-center gap-4">
                    <h3 id="modal-chart-title" class="text-sm font-bold text-gray-900 uppercase tracking-wider">Chart Preview</h3>
                    <select id="modal-temporal-class-selector" class="hidden bg-white border border-gray-200 rounded py-1 px-2 text-xs text-gray-600 focus:outline-none focus:border-blue-500 transition-colors">
                        <!-- Synced options -->
                    </select>
                    <select id="modal-f1-metric-selector" class="hidden bg-white border border-gray-200 rounded py-1 px-2 text-xs text-gray-600 focus:outline-none focus:border-blue-500 transition-colors">
                        <option value="f1">F1-Score</option>
                        <option value="pa">Producer's Accuracy (PA)</option>
                        <option value="ua">User's Accuracy (UA)</option>
                        <option value="oa">Overall Accuracy (OA)</option>
                    </select>
                </div>
                <button id="modal-reset-zoom" class="text-xs bg-blue-50 hover:bg-blue-100 text-blue-600 font-semibold py-1 px-3 rounded transition-colors border border-gray-100 shadow-sm">Reset Zoom</button>
            </div>
            <div class="flex-grow relative min-h-0">
                <canvas id="modal-chart-canvas"></canvas>
            </div>
            <p class="text-[10px] text-gray-400 mt-2 text-center">Scroll to zoom, drag to pan inside the maximized chart.</p>
        </div>
    </div>

    <script>
        // Inject compiled datasets
        const rawData = {data_json};

        // Standardized Class Colors
        const classColors = {
            'Forest': '#10b981',
            'Grassland': '#f59e0b',
            'Cropland': '#eab308',
            'Shrubland': '#8b5cf6',
            'Wetland': '#06b6d4',
            'Built-up': '#ef4444',
            'Water': '#3b82f6',
            'Bareland': '#6b7280',
            'Permanent ice and snow': '#cbd5e1',
            'Lichens and mosses': '#0e7490'
        };
        
        // Leaflet setup
        const map = L.map('map').setView([0, 0], 2);
        
        // ESRI Satellite basemap
        const satellite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
            maxZoom: 18,
            attribution: 'Tiles &copy; Esri &mdash; Source: Esri, i-cubed, USDA, USGS, AEX, GeoEye, Getmapping, Aerogrid, IGN, IGP, UPR-EGP, and the GIS User Community'
        }).addTo(map);
        
        const labels = L.tileLayer('https://services.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}', {
            maxZoom: 18
        }).addTo(map);

        // Core UI DOM elements declared at the top to avoid hoisting order ReferenceError
        const regionSelector = document.getElementById('region-selector');
        const yearSelector = document.getElementById('year-selector');
        const metricSelector = document.getElementById('metric-selector');
        const temporalClassSelector = document.getElementById('temporal-class-selector');
        const modalTemporalClassSelector = document.getElementById('modal-temporal-class-selector');
        const f1MetricSelector = document.getElementById('f1-metric-selector');
        const modalF1MetricSelector = document.getElementById('modal-f1-metric-selector');
        const f1ChartTitleText = document.getElementById('f1-chart-title-text');
        const tileDropdownSelector = document.getElementById('tile-dropdown-selector');
        const viewTileBtn = document.getElementById('view-tile-btn');
        const tabStatsBtn = document.getElementById('tab-stats-btn');
        const tabPlotsBtn = document.getElementById('tab-plots-btn');
        const tabStatsContent = document.getElementById('tab-stats-content');
        const tabPlotsContent = document.getElementById('tab-plots-content');
        
        let currentGeoJsonLayer = null;
        let activeDatasetKey = null;
        let selectedTileProperties = null;

        // Chart instances
        let chartTemporal = null;
        let chartDiversity = null;
        let chartF1Ratio = null;
        let modalChartInstance = null;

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
        function openChartModal(type) {
            const modal = document.getElementById('chart-modal');
            const titleEl = document.getElementById('modal-chart-title');
            const canvas = document.getElementById('modal-chart-canvas');
            const modalClassSelector = document.getElementById('modal-temporal-class-selector');
            const modalF1Selector = document.getElementById('modal-f1-metric-selector');
            
            modal.classList.remove('hidden');
            
            if (type === 'temporal') {
                modalClassSelector.classList.remove('hidden');
                modalF1Selector.classList.add('hidden');
            } else if (type === 'f1') {
                modalClassSelector.classList.add('hidden');
                modalF1Selector.classList.remove('hidden');
            } else {
                modalClassSelector.classList.add('hidden');
                modalF1Selector.classList.add('hidden');
            }
            
            if (modalChartInstance) {
                modalChartInstance.destroy();
            }
            
            let sourceChart = null;
            let title = "";
            
            if (type === 'temporal') {
                sourceChart = chartTemporal;
                title = "Temporal Accuracy & Area Trends";
            } else if (type === 'diversity') {
                sourceChart = chartDiversity;
                title = "Accuracy (OA) vs. Landscape Diversity (SHDI)";
            } else if (type === 'f1') {
                sourceChart = chartF1Ratio;
                const metricLabels = {
                    'f1': 'Class F1-Score vs. Occupancy Ratio',
                    'pa': "Class Producer's Accuracy (PA) vs. Occupancy Ratio",
                    'ua': "Class User's Accuracy (UA) vs. Occupancy Ratio",
                    'oa': 'Tile Overall Accuracy (OA) vs. Occupancy Ratio'
                };
                title = metricLabels[f1MetricSelector.value] || 'Class Performance vs. Occupancy Ratio';
            }
            
            if (!sourceChart) return;
            
            titleEl.textContent = title;
            const sourceConfig = sourceChart.config;
            
            document.getElementById('modal-reset-zoom').onclick = () => {
                if (modalChartInstance) modalChartInstance.resetZoom();
            };
            
            // Re-create chart with larger fonts and labels optimized for viewport
            modalChartInstance = new Chart(canvas.getContext('2d'), {
                type: sourceConfig.type,
                data: JSON.parse(JSON.stringify(sourceConfig.data)),
                options: {
                    ...sourceConfig.options,
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        ...sourceConfig.options.scales,
                        x: {
                            ...sourceConfig.options.scales.x,
                            ticks: { font: { size: 11 } }
                        },
                        y: sourceConfig.options.scales.y ? {
                            ...sourceConfig.options.scales.y,
                            ticks: { font: { size: 11 } }
                        } : undefined,
                        yAccuracy: sourceConfig.options.scales.yAccuracy ? {
                            ...sourceConfig.options.scales.yAccuracy,
                            ticks: { font: { size: 11 } }
                        } : undefined,
                        yKappa: sourceConfig.options.scales.yKappa ? {
                            ...sourceConfig.options.scales.yKappa,
                            ticks: { font: { size: 11 } }
                        } : undefined,
                        yArea: sourceConfig.options.scales.yArea ? {
                            ...sourceConfig.options.scales.yArea,
                            ticks: { font: { size: 11 } }
                        } : undefined
                    },
                    plugins: {
                        ...sourceConfig.options.plugins,
                        legend: {
                            ...sourceConfig.options.plugins.legend,
                            labels: { font: { size: 11 } }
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

        // Color mapping helper based on active metric
        function getMetricColor(value, metricType) {
            if (value === null || value === undefined || isNaN(value)) {
                return '#cbd5e1'; // Neutral light grey for missing validation data
            }
            if (metricType === 'oa') {
                return value > 0.9 ? '#10b981' : // Emerald
                       value > 0.8 ? '#34d399' : // Green-ish
                       value > 0.7 ? '#fbbf24' : // Amber
                       value > 0.6 ? '#f59e0b' : // Orange
                                     '#ef4444';  // Red
            } else if (metricType === 'kappa') {
                return value > 0.8 ? '#10b981' :
                       value > 0.6 ? '#34d399' :
                       value > 0.4 ? '#fbbf24' :
                       value > 0.2 ? '#f59e0b' :
                                     '#ef4444';
            } else {
                // Valid ratio or Class ratios: use a premium sequential Blue color scheme
                return value > 0.8 ? '#1e3a8a' : // Dark blue
                       value > 0.6 ? '#2563eb' : // Royal blue
                       value > 0.4 ? '#3b82f6' : // Blue
                       value > 0.2 ? '#60a5fa' : // Light blue
                       value > 0.05 ? '#93c5fd' : // Pale blue
                                      '#eff6ff'; // Off-white/blue
            }
        }

        // Add Legend to map
        const legend = L.control({position: 'bottomright'});
        legend.onAdd = function (map) {
            const div = L.DomUtil.create('div', 'info legend bg-white p-3 border border-gray-200 rounded-xl shadow-lg text-[10px] text-gray-700 space-y-1.5');
            return div;
        };
        legend.addTo(map);

        function updateYearOptions(selectedRegion) {
            yearSelector.innerHTML = '';
            const years = Array.from(new Set(
                datasets.filter(d => d.region === selectedRegion).map(d => d.year)
            )).sort((a,b) => a - b);

            years.forEach(y => {
                const opt = document.createElement('option');
                opt.value = y;
                opt.textContent = y;
                yearSelector.appendChild(opt);
            });
        }

        function updateMetricSelectorOptions(ds) {
            const prevVal = metricSelector.value;
            metricSelector.innerHTML = `
                <option value="oa">Overall Accuracy (OA)</option>
                <option value="kappa">Kappa Score</option>
                <option value="valid_ratio">Valid Pixel Ratio</option>
            `;
            
            if (ds && ds.overall && ds.overall.class_performance) {
                Object.keys(ds.overall.class_performance).sort().forEach(cls => {
                    const opt = document.createElement('option');
                    opt.value = `class_${cls}`;
                    opt.textContent = `${cls} Area Ratio`;
                    metricSelector.appendChild(opt);
                });
            }

            const exists = Array.from(metricSelector.options).some(opt => opt.value === prevVal);
            if (exists) {
                metricSelector.value = prevVal;
            } else {
                metricSelector.value = 'oa';
            }
        }

        function updateLegend() {
            const metric = metricSelector.value;
            const legendContainer = document.querySelector('.info.legend');
            if (!legendContainer) return;
            
            let title = "Accuracy (OA)";
            let grades = [];
            let labels = [];
            
            if (metric === 'oa') {
                title = "Accuracy (OA)";
                grades = [0, 0.6, 0.7, 0.8, 0.9];
                labels = ['&lt; 60%', '60% - 70%', '70% - 80%', '80% - 90%', '&gt; 90%'];
            } else if (metric === 'kappa') {
                title = "Kappa Score";
                grades = [0, 0.2, 0.4, 0.6, 0.8];
                labels = ['&lt; 0.2', '0.2 - 0.4', '0.4 - 0.6', '0.6 - 0.8', '&gt; 0.8'];
            } else if (metric === 'valid_ratio') {
                title = "Valid Ratio";
                grades = [0, 0.2, 0.4, 0.6, 0.8];
                labels = ['&lt; 20%', '20% - 40%', '40% - 60%', '60% - 80%', '&gt; 80%'];
            } else {
                const cls = metric.replace('class_', '');
                title = `${cls} Ratio`;
                grades = [0, 0.05, 0.2, 0.4, 0.6, 0.8];
                labels = ['&lt; 5%', '5% - 20%', '20% - 40%', '40% - 60%', '60% - 80%', '&gt; 80%'];
            }
            
            legendContainer.innerHTML = `<h4 class="font-bold text-gray-900 border-b border-gray-100 pb-1 text-center">${title}</h4>`;
            for (let i = 0; i < grades.length; i++) {
                const testVal = i === 0 ? grades[i] : grades[i] + 0.001;
                legendContainer.innerHTML +=
                    `<div class="flex items-center gap-1.5">` +
                    `<i class="w-3.5 h-3 inline-block rounded" style="background:${getMetricColor(testVal, metric)}"></i> ` +
                    `${labels[i]}</div>`;
            }
            
            // Add a note about grey tiles if using validation metric
            if (metric === 'oa' || metric === 'kappa') {
                legendContainer.innerHTML += `
                    <div class="flex items-center gap-1.5 border-t border-gray-100 pt-1.5 mt-1.5 text-[9px] text-gray-400">
                        <i class="w-3.5 h-3 inline-block rounded bg-[#cbd5e1]"></i>
                        No Val Data
                    </div>
                `;
            }
        }

        function updateTemporalClassSelector(ds) {
            const prevVal = temporalClassSelector.value || "Forest";
            
            temporalClassSelector.innerHTML = '';
            modalTemporalClassSelector.innerHTML = '';
            
            if (ds && ds.overall && ds.overall.class_areas) {
                Object.keys(ds.overall.class_areas).sort().forEach(cls => {
                    const opt1 = document.createElement('option');
                    opt1.value = cls;
                    opt1.textContent = `${cls} Area Ratio`;
                    temporalClassSelector.appendChild(opt1);
                    
                    const opt2 = document.createElement('option');
                    opt2.value = cls;
                    opt2.textContent = `${cls} Area Ratio`;
                    modalTemporalClassSelector.appendChild(opt2);
                });
            }
            
            const exists = Array.from(temporalClassSelector.options).some(opt => opt.value === prevVal);
            if (exists) {
                temporalClassSelector.value = prevVal;
                modalTemporalClassSelector.value = prevVal;
            } else if (temporalClassSelector.options.length > 0) {
                temporalClassSelector.value = temporalClassSelector.options[0].value;
                modalTemporalClassSelector.value = temporalClassSelector.options[0].value;
            }
        }

        function triggerTemporalClassChange(selectedClass) {
            const ds = rawData[activeDatasetKey];
            if (!ds) return;
            const regionDatasets = Object.values(rawData)
                .filter(d => d.region === ds.region)
                .sort((a, b) => a.year - b.year);

            const ratios = regionDatasets.map(d => {
                const info = d.overall.class_areas[selectedClass];
                return info ? info.percentage : 0;
            });

            const classColor = classColors[selectedClass] || '#6b7280';

            if (chartTemporal) {
                chartTemporal.data.datasets[2].label = `${selectedClass} (%)`;
                chartTemporal.data.datasets[2].data = ratios;
                chartTemporal.data.datasets[2].borderColor = classColor;
                chartTemporal.data.datasets[2].backgroundColor = classColor + '1a';
                chartTemporal.update();
            }

            if (modalChartInstance) {
                modalChartInstance.data.datasets[2].label = `${selectedClass} (%)`;
                modalChartInstance.data.datasets[2].data = ratios;
                modalChartInstance.data.datasets[2].borderColor = classColor;
                modalChartInstance.data.datasets[2].backgroundColor = classColor + '1a';
                modalChartInstance.update();
            }
        }

        function getFeatureValue(properties, metric) {
            if (metric === 'oa') return properties.oa;
            if (metric === 'kappa') return properties.kappa;
            if (metric === 'valid_ratio') return properties.valid_ratio;
            if (metric.startsWith('class_')) {
                const cls = metric.replace('class_', '');
                return properties.metrics[cls]?.ratio || 0.0;
            }
            return 0.0;
        }

        function styleFeature(feature) {
            const metric = metricSelector.value;
            const val = getFeatureValue(feature.properties, metric);
            return {
                fillColor: getMetricColor(val, metric),
                weight: 1.5,
                opacity: 0.8,
                color: '#000',
                fillOpacity: 0.5
            };
        }

        function loadDataset(key) {
            activeDatasetKey = key;
            const ds = rawData[key];
            if (!ds) return;
            
            selectedTileProperties = null;
            document.getElementById('back-to-overall-btn').classList.add('hidden');
            
            if (currentGeoJsonLayer) {
                map.removeLayer(currentGeoJsonLayer);
            }
            
            showOverallStats();
            updateLegend();
            
            // Update charts dynamically
            updateTemporalChart(ds.region);
            updateDiversityChart(key);
            updateF1RatioChart(key);
            
            currentGeoJsonLayer = L.geoJSON(ds.geojson, {
                style: styleFeature,
                onEachFeature: function(feature, layer) {
                    layer.on('mouseover', () => {
                        const metric = metricSelector.value;
                        const val = getFeatureValue(feature.properties, metric);
                        let valStr = "No Data";
                        let labelName = "Accuracy (OA)";
                        
                        if (metric === 'oa') { 
                            valStr = val !== null && val !== undefined ? (val * 100).toFixed(1) + '%' : "No Validation Data"; 
                        }
                        else if (metric === 'kappa') { 
                            valStr = val !== null && val !== undefined ? val.toFixed(2) : "No Validation Data"; 
                            labelName = "Kappa"; 
                        }
                        else if (metric === 'valid_ratio') { 
                            valStr = val !== null && val !== undefined ? (val * 100).toFixed(1) + '%' : "No Data"; 
                            labelName = "Valid Ratio"; 
                        }
                        else if (metric.startsWith('class_')) {
                            const cls = metric.replace('class_', '');
                            valStr = val !== null && val !== undefined ? (val * 100).toFixed(1) + '%' : "No Data";
                            labelName = `${cls} Ratio`;
                        }
                        
                        layer.bindTooltip(`<b>Tile:</b> ${feature.properties.tile_id}<br><b>${labelName}:</b> ${valStr}`, {
                            sticky: true
                        }).openTooltip();
                    });
                    
                    layer.on('click', () => {
                        showTileStats(feature.properties);
                        currentGeoJsonLayer.eachLayer(l => {
                            currentGeoJsonLayer.resetStyle(l);
                        });
                        layer.setStyle({
                            fillOpacity: 0.8,
                            color: '#fff',
                            weight: 3
                        });
                    });
                }
            }).addTo(map);
            
            if (ds.geojson.features.length > 0) {
                try {
                    map.fitBounds(currentGeoJsonLayer.getBounds());
                } catch(e) {}
            }
            
            // Populate Tile Dropdown Selector
            tileDropdownSelector.innerHTML = '<option value="">-- Select a Tile --</option>';
            if (ds.tiles && ds.tiles.length > 0) {
                const sortedTiles = [...ds.tiles].sort((a, b) => a.tile_id.localeCompare(b.tile_id));
                sortedTiles.forEach(tile => {
                    const opt = document.createElement('option');
                    opt.value = tile.tile_id;
                    opt.textContent = `Tile ${tile.tile_id}`;
                    tileDropdownSelector.appendChild(opt);
                });
                document.getElementById('explore-tiles-section').classList.remove('hidden');
            } else {
                document.getElementById('explore-tiles-section').classList.add('hidden');
            }
        }

        viewTileBtn.onclick = () => {
            const selectedTid = tileDropdownSelector.value;
            if (!selectedTid) return;
            const ds = rawData[activeDatasetKey];
            if (!ds || !ds.tiles) return;
            const tileObj = ds.tiles.find(t => t.tile_id === selectedTid);
            if (tileObj) {
                showTileStats(tileObj);
                
                // Highlight the corresponding map feature if map has layers
                if (currentGeoJsonLayer) {
                    currentGeoJsonLayer.eachLayer(l => {
                        currentGeoJsonLayer.resetStyle(l);
                        if (l.feature && l.feature.properties && l.feature.properties.tile_id === selectedTid) {
                            l.setStyle({
                                fillOpacity: 0.8,
                                color: '#fff',
                                weight: 3
                            });
                        }
                    });
                }
            }
        };

        function showOverallStats() {
            const ds = rawData[activeDatasetKey];
            if (!ds) return;
            
            document.getElementById('panel-title').textContent = "Overall Statistics";
            document.getElementById('back-to-overall-btn').classList.add('hidden');
            document.getElementById('tile-extra-metrics').classList.add('hidden');
            document.getElementById('area-distribution-section').classList.remove('hidden');
            
            if (tileDropdownSelector) {
                tileDropdownSelector.value = "";
            }
            
            if (currentGeoJsonLayer) {
                currentGeoJsonLayer.eachLayer(l => {
                    currentGeoJsonLayer.resetStyle(l);
                });
            }
            
            const stats = ds.overall;
            document.getElementById('stat-oa').textContent = stats.oa !== null ? (stats.oa * 100).toFixed(1) + '%' : '--';
            document.getElementById('stat-kappa').textContent = stats.kappa !== null ? stats.kappa.toFixed(2) : '--';
            document.getElementById('stat-n').textContent = stats.N;
            
            // Render Table Header
            document.getElementById('metrics-table-header').innerHTML = `
                <tr class="bg-gray-50 text-gray-600 font-semibold border-b border-gray-200">
                    <th class="p-2.5">Class</th>
                    <th class="p-2.5 text-right">PA</th>
                    <th class="p-2.5 text-right">UA</th>
                    <th class="p-2.5 text-right">F1</th>
                </tr>
            `;
            
            // Populate metrics table
            const tbody = document.getElementById('metrics-table-body');
            tbody.innerHTML = '';
            
            Object.keys(stats.class_performance).forEach(cls => {
                const info = stats.class_performance[cls];
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td class="p-2.5 text-gray-900 font-medium">${cls}</td>
                    <td class="p-2.5 text-right text-gray-600">${info.PA !== null ? (info.PA * 100).toFixed(1) + '%' : '--'}</td>
                    <td class="p-2.5 text-right text-gray-600">${info.UA !== null ? (info.UA * 100).toFixed(1) + '%' : '--'}</td>
                    <td class="p-2.5 text-right text-emerald-600 font-bold">${info.F1 !== null ? info.F1.toFixed(3) : '--'}</td>
                `;
                tbody.appendChild(tr);
            });

            // Populate overall area stats
            const areaTbody = document.getElementById('area-table-body');
            areaTbody.innerHTML = '';
            Object.keys(stats.class_areas).forEach(cls => {
                const info = stats.class_areas[cls];
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td class="p-2.5 text-gray-900 font-medium">${cls}</td>
                    <td class="p-2.5 text-right text-gray-600">${info.area_ha.toLocaleString(undefined, {maximumFractionDigits: 1})} ha</td>
                    <td class="p-2.5 text-right text-blue-600 font-semibold">${info.percentage.toFixed(2)}%</td>
                `;
                areaTbody.appendChild(tr);
            });
            
            renderConfusionMatrix(stats.cm);
        }

        function showTileStats(props) {
            selectedTileProperties = props;
            document.getElementById('panel-title').textContent = `Tile: ${props.tile_id}`;
            document.getElementById('back-to-overall-btn').classList.remove('hidden');
            document.getElementById('tile-extra-metrics').classList.remove('hidden');
            document.getElementById('area-distribution-section').classList.add('hidden');
            
            document.getElementById('stat-oa').textContent = props.oa !== null ? (props.oa * 100).toFixed(1) + '%' : '--';
            document.getElementById('stat-kappa').textContent = props.kappa !== null ? props.kappa.toFixed(2) : '--';
            document.getElementById('stat-n').textContent = props.N || 0;
            
            document.getElementById('stat-shdi').textContent = props.shdi !== null ? props.shdi.toFixed(3) : '--';
            document.getElementById('stat-valid-ratio').textContent = props.valid_ratio !== null ? (props.valid_ratio * 100).toFixed(1) + '%' : '--';

            // Render Table Header
            document.getElementById('metrics-table-header').innerHTML = `
                <tr class="bg-gray-50 text-gray-600 font-semibold border-b border-gray-200">
                    <th class="p-2.5">Class</th>
                    <th class="p-2.5 text-right">PA</th>
                    <th class="p-2.5 text-right">UA</th>
                    <th class="p-2.5 text-right">F1</th>
                    <th class="p-2.5 text-right">Area Ratio</th>
                </tr>
            `;
            
            const tbody = document.getElementById('metrics-table-body');
            tbody.innerHTML = '';
            
            Object.keys(props.metrics).forEach(cls => {
                const info = props.metrics[cls];
                const paStr = info.pa !== null ? (info.pa * 100).toFixed(1) + '%' : '--';
                const uaStr = info.ua !== null ? (info.ua * 100).toFixed(1) + '%' : '--';
                const f1Str = info.f1 !== null ? info.f1.toFixed(3) : '--';
                const ratioStr = info.ratio !== null ? (info.ratio * 100).toFixed(1) + '%' : '--';
                
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td class="p-2.5 text-gray-900 font-medium">${cls}</td>
                    <td class="p-2.5 text-right text-gray-600">${paStr}</td>
                    <td class="p-2.5 text-right text-gray-600">${uaStr}</td>
                    <td class="p-2.5 text-right text-emerald-600 font-bold">${f1Str}</td>
                    <td class="p-2.5 text-right text-blue-600 font-semibold">${ratioStr}</td>
                `;
                tbody.appendChild(tr);
            });
            
            renderConfusionMatrix(props.cm);
        }

        function renderConfusionMatrix(cm) {
            const table = document.getElementById('confusion-matrix-table');
            table.innerHTML = '';
            if (!cm || !cm.classes || cm.classes.length === 0) {
                table.innerHTML = '<tr><td class="p-4 text-gray-500 text-center">No confusion matrix data for this tile.</td></tr>';
                return;
            }
            
            // Header Row
            const thead = document.createElement('tr');
            thead.innerHTML = '<th class="p-1 border border-gray-200 bg-gray-50 text-gray-500">Ref \\ Pred</th>';
            cm.classes.forEach(cls => {
                thead.innerHTML += `<th class="p-1 border border-gray-200 bg-gray-50 text-gray-500 font-semibold" title="${cls}">${cls.substring(0, 4)}</th>`;
            });
            table.appendChild(thead);
            
            // Data Rows
            cm.classes.forEach((rowClass, rIdx) => {
                const tr = document.createElement('tr');
                tr.innerHTML = `<td class="p-1 border border-gray-200 bg-gray-50 text-left text-gray-700 font-semibold" title="${rowClass}">${rowClass.substring(0, 4)}</td>`;
                
                cm.classes.forEach((colClass, cIdx) => {
                    const val = cm.matrix[rIdx][cIdx];
                    const isDiag = rIdx === cIdx;
                    const cellClass = isDiag && val > 0 ? 'diag-cell font-bold text-blue-900' : (val > 0 ? 'error-cell text-red-800' : 'text-gray-400');
                    tr.innerHTML += `<td class="p-1 border border-gray-200 ${cellClass}" title="True: ${rowClass} | Pred: ${colClass}">${val}</td>`;
                });
                table.appendChild(tr);
            });
        }

        // Tab Switching Logic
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

        // ------------------ CHART BUILDERS ------------------
        function updateTemporalChart(selectedRegion) {
            const regionDatasets = Object.values(rawData)
                .filter(d => d.region === selectedRegion)
                .sort((a, b) => a.year - b.year);

            const years = regionDatasets.map(d => d.year);
            const oas = regionDatasets.map(d => d.overall.oa !== null ? d.overall.oa * 100 : null);
            const kappas = regionDatasets.map(d => d.overall.kappa !== null ? d.overall.kappa : null);
            
            const selectedClass = temporalClassSelector.value || "Forest";
            const classRatios = regionDatasets.map(d => {
                const info = d.overall.class_areas[selectedClass];
                return info ? info.percentage : 0;
            });
            const classColor = classColors[selectedClass] || '#6b7280';

            if (chartTemporal) {
                chartTemporal.destroy();
            }

            const ctx = document.getElementById('chart-temporal').getContext('2d');
            chartTemporal = new Chart(ctx, {
                type: 'line',
                data: {
                    labels: years,
                    datasets: [
                        {
                            label: 'OA (%)',
                            data: oas,
                            borderColor: '#10b981',
                            backgroundColor: 'rgba(16, 185, 129, 0.1)',
                            yAxisID: 'yAccuracy',
                            tension: 0.25,
                            fill: false,
                            borderWidth: 2.5,
                            pointRadius: 4
                        },
                        {
                            label: 'Kappa',
                            data: kappas,
                            borderColor: '#06b6d4',
                            backgroundColor: 'rgba(6, 182, 212, 0.1)',
                            yAxisID: 'yKappa',
                            tension: 0.25,
                            fill: false,
                            borderWidth: 2,
                            borderDash: [4, 4],
                            pointRadius: 4
                        },
                        {
                            label: `${selectedClass} (%)`,
                            data: classRatios,
                            borderColor: classColor,
                            backgroundColor: classColor + '1a',
                            yAxisID: 'yArea',
                            tension: 0.25,
                            fill: false,
                            borderWidth: 2,
                            pointStyle: 'triangle',
                            pointRadius: 5
                        }
                    ]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        x: {
                            grid: { display: false },
                            ticks: { font: { size: 9 } }
                        },
                        yAccuracy: {
                            type: 'linear',
                            position: 'left',
                            title: { display: true, text: 'Accuracy (%)', font: { size: 9, weight: 'bold' } },
                            min: 0,
                            max: 100,
                            ticks: { font: { size: 8 } }
                        },
                        yKappa: {
                            type: 'linear',
                            position: 'right',
                            title: { display: true, text: 'Kappa Score', font: { size: 9, weight: 'bold' } },
                            min: 0,
                            max: 1.0,
                            grid: { drawOnChartArea: false },
                            ticks: { font: { size: 8 } }
                        },
                        yArea: {
                            type: 'linear',
                            position: 'right',
                            title: { display: true, text: 'Occupancy (Ratio %)', font: { size: 9, weight: 'bold' } },
                            min: 0,
                            max: 100,
                            grid: { drawOnChartArea: false },
                            ticks: { font: { size: 8 } }
                        }
                    },
                    plugins: {
                        legend: {
                            labels: { boxWidth: 10, font: { size: 8 }, padding: 8 }
                        },
                        zoom: {
                            zoom: {
                                wheel: { enabled: true },
                                pinch: { enabled: true },
                                mode: 'x',
                            },
                            pan: {
                                enabled: true,
                                mode: 'x',
                            }
                        }
                    }
                }
            });
        }

        function calculateRegression(points) {
            const n = points.length;
            if (n < 2) return null;
            let sumX = 0, sumY = 0, sumXY = 0, sumXX = 0;
            points.forEach(p => {
                sumX += p.x;
                sumY += p.y;
                sumXY += p.x * p.y;
                sumXX += p.x * p.x;
            });
            const denominator = n * sumXX - sumX * sumX;
            if (denominator === 0) return null;
            const slope = (n * sumXY - sumX * sumY) / denominator;
            const intercept = (sumY - slope * sumX) / n;
            
            let minX = Infinity, maxX = -Infinity;
            points.forEach(p => {
                if (p.x < minX) minX = p.x;
                if (p.x > maxX) maxX = p.x;
            });
            
            return [
                { x: minX, y: slope * minX + intercept },
                { x: maxX, y: slope * maxX + intercept }
            ];
        }

        function updateDiversityChart(activeKey) {
            const ds = rawData[activeKey];
            if (!ds) return;

            const r = ds.region;
            const y = ds.year;
            
            const regionStyles = {
                'Africa': { color: '#fb923c', style: 'circle' },
                'Amazon_Extension': { color: '#10b981', style: 'triangle' },
                'Siberia': { color: '#3b82f6', style: 'rect' }
            };
            const cfg = regionStyles[r] || { color: '#3b82f6', style: 'circle' };

            const scatterData = ds.geojson.features.map(f => {
                const shdi = f.properties.shdi;
                const oa = f.properties.oa;
                if (shdi !== null && oa !== null) {
                    return {
                        x: shdi,
                        y: oa * 100,
                        tile_id: f.properties.tile_id
                    };
                }
                return null;
            }).filter(d => d !== null);

            const datasetsList = [{
                label: `${r.replace('_', ' ')} (${y})`,
                data: scatterData,
                backgroundColor: cfg.color + 'cc',
                borderColor: cfg.color,
                borderWidth: 1,
                pointStyle: cfg.style,
                pointRadius: 5.5,
                pointHoverRadius: 7.5
            }];

            const trendlinePoints = calculateRegression(scatterData);
            if (trendlinePoints) {
                datasetsList.push({
                    label: 'Trendline',
                    type: 'line',
                    data: trendlinePoints,
                    borderColor: '#ef4444',
                    borderWidth: 2,
                    borderDash: [5, 5],
                    pointRadius: 0,
                    fill: false,
                    order: -1
                });
            }

            if (chartDiversity) {
                chartDiversity.destroy();
            }

            const ctx = document.getElementById('chart-diversity').getContext('2d');
            chartDiversity = new Chart(ctx, {
                type: 'scatter',
                data: {
                    datasets: datasetsList
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        x: {
                            title: { display: true, text: 'Shannon Diversity (SHDI)', font: { size: 9, weight: 'bold' } },
                            ticks: { font: { size: 8 } }
                        },
                        y: {
                            title: { display: true, text: 'Overall Accuracy (OA %)', font: { size: 9, weight: 'bold' } },
                            min: 0,
                            max: 100,
                            ticks: { font: { size: 8 } }
                        }
                    },
                    plugins: {
                        legend: {
                            display: true,
                            position: 'bottom',
                            labels: {
                                boxWidth: 10,
                                font: { size: 8 },
                                padding: 6,
                                usePointStyle: true
                            }
                        },
                        tooltip: {
                            callbacks: {
                                label: function(context) {
                                    const p = context.raw;
                                    if (context.dataset.type === 'line') return 'Trendline';
                                    return `Tile ${p.tile_id} | SHDI: ${p.x.toFixed(3)} | OA: ${p.y.toFixed(1)}%`;
                                }
                            }
                        },
                        zoom: {
                            zoom: {
                                wheel: { enabled: true },
                                pinch: { enabled: true },
                                mode: 'xy',
                            },
                            pan: {
                                enabled: true,
                                mode: 'xy',
                            }
                        }
                    }
                }
            });
        }

        function updateF1RatioChart(selectedDatasetKey) {
            const ds = rawData[selectedDatasetKey];
            if (!ds) return;

            const selectedMetric = f1MetricSelector.value || "f1";
            const pointsByClass = {};
            
            ds.geojson.features.forEach(f => {
                const tid = f.properties.tile_id;
                const oa = f.properties.oa;
                
                Object.keys(f.properties.metrics).forEach(cls => {
                    const info = f.properties.metrics[cls];
                    if (info.ratio !== null) {
                        let val = null;
                        if (selectedMetric === 'f1') val = info.f1;
                        else if (selectedMetric === 'pa') val = info.pa;
                        else if (selectedMetric === 'ua') val = info.ua;
                        else if (selectedMetric === 'oa') val = oa;
                        
                        if (val !== null && (selectedMetric === 'oa' || info.support > 0)) {
                            if (!pointsByClass[cls]) {
                                pointsByClass[cls] = [];
                            }
                            pointsByClass[cls].push({
                                x: info.ratio * 100,
                                y: selectedMetric === 'oa' ? val * 100 : val,
                                tile_id: tid
                            });
                        }
                    }
                });
            });

            const datasetsList = Object.keys(pointsByClass).map(cls => {
                return {
                    label: cls,
                    data: pointsByClass[cls],
                    backgroundColor: classColors[cls] || '#cbd5e1',
                    pointRadius: 4,
                    pointHoverRadius: 6
                };
            });

            if (chartF1Ratio) {
                chartF1Ratio.destroy();
            }

            const yLabel = selectedMetric === 'oa' ? 'Overall Accuracy (OA %)' :
                           selectedMetric === 'pa' ? 'Producer Accuracy (PA)' :
                           selectedMetric === 'ua' ? 'User Accuracy (UA)' :
                                                     'Class F1-Score';
            const yMax = selectedMetric === 'oa' ? 100 : 1.0;

            const ctx = document.getElementById('chart-f1-ratio').getContext('2d');
            chartF1Ratio = new Chart(ctx, {
                type: 'scatter',
                data: {
                    datasets: datasetsList
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        x: {
                            title: { display: true, text: 'Class Occupancy Ratio (%)', font: { size: 9, weight: 'bold' } },
                            ticks: { font: { size: 8 } }
                        },
                        y: {
                            title: { display: true, text: yLabel, font: { size: 9, weight: 'bold' } },
                            min: 0,
                            max: yMax,
                            ticks: { font: { size: 8 } }
                        }
                    },
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: { boxWidth: 8, font: { size: 8 }, padding: 4 }
                        },
                        tooltip: {
                            callbacks: {
                                label: function(context) {
                                    const p = context.raw;
                                    const cls = context.dataset.label;
                                    const valStr = selectedMetric === 'oa' ? p.y.toFixed(1) + '%' : p.y.toFixed(3);
                                    return `${cls} (Tile ${p.tile_id}) | Ratio: ${p.x.toFixed(1)}% | ${selectedMetric.toUpperCase()}: ${valStr}`;
                                }
                            }
                        },
                        zoom: {
                            zoom: {
                                wheel: { enabled: true },
                                pinch: { enabled: true },
                                mode: 'xy',
                            },
                            pan: {
                                enabled: true,
                                mode: 'xy',
                            }
                        }
                    }
                }
            });
        }

        // Populating the selectors from data
        const datasets = Object.values(rawData);
        const regions = Array.from(new Set(datasets.map(d => d.region))).sort();

        regions.forEach(r => {
            const opt = document.createElement('option');
            opt.value = r;
            opt.textContent = r.replace('_', ' ');
            regionSelector.appendChild(opt);
        });

        // Register Event Listeners
        regionSelector.addEventListener('change', (e) => {
            const r = e.target.value;
            const prevYear = yearSelector.value;
            updateYearOptions(r);
            
            const yearExists = Array.from(yearSelector.options).some(opt => opt.value === prevYear);
            if (yearExists) {
                yearSelector.value = prevYear;
            }
            const activeKey = `${r}_${yearSelector.value}`;
            updateMetricSelectorOptions(rawData[activeKey]);
            updateTemporalClassSelector(rawData[activeKey]);
            loadDataset(activeKey);
        });

        yearSelector.addEventListener('change', (e) => {
            const activeKey = `${regionSelector.value}_${e.target.value}`;
            updateMetricSelectorOptions(rawData[activeKey]);
            updateTemporalClassSelector(rawData[activeKey]);
            loadDataset(activeKey);
        });

        metricSelector.addEventListener('change', () => {
            if (currentGeoJsonLayer) {
                currentGeoJsonLayer.setStyle(styleFeature);
            }
            updateLegend();
        });

        temporalClassSelector.addEventListener('change', function() {
            modalTemporalClassSelector.value = this.value;
            triggerTemporalClassChange(this.value);
        });

        modalTemporalClassSelector.addEventListener('change', function() {
            temporalClassSelector.value = this.value;
            triggerTemporalClassChange(this.value);
        });

        document.getElementById('back-to-overall-btn').addEventListener('click', () => {
            showOverallStats();
        });

        function triggerF1MetricChange(selectedMetric) {
            const metricLabels = {
                'f1': 'Class F1-Score vs. Occupancy Ratio',
                'pa': "Class Producer's Accuracy (PA) vs. Occupancy Ratio",
                'ua': "Class User's Accuracy (UA) vs. Occupancy Ratio",
                'oa': 'Tile Overall Accuracy (OA) vs. Occupancy Ratio'
            };
            f1ChartTitleText.textContent = metricLabels[selectedMetric] || 'Class Performance vs. Occupancy Ratio';
            
            // Update sidebar chart
            updateF1RatioChart(activeDatasetKey);

            // If modal is currently open and showing the f1 chart, re-render it
            const modal = document.getElementById('chart-modal');
            if (modal && !modal.classList.contains('hidden')) {
                const modalF1Selector = document.getElementById('modal-f1-metric-selector');
                if (modalF1Selector && !modalF1Selector.classList.contains('hidden')) {
                    openChartModal('f1');
                }
            }
        }

        f1MetricSelector.addEventListener('change', function() {
            modalF1MetricSelector.value = this.value;
            triggerF1MetricChange(this.value);
        });

        modalF1MetricSelector.addEventListener('change', function() {
            f1MetricSelector.value = this.value;
            triggerF1MetricChange(this.value);
        });

        // Initialize first dataset after all references, variables and listeners are fully loaded
        if (regions.length > 0) {
            regionSelector.value = regions[0];
            updateYearOptions(regions[0]);
            if (yearSelector.options.length > 0) {
                const activeKey = `${regions[0]}_${yearSelector.value}`;
                updateMetricSelectorOptions(rawData[activeKey]);
                updateTemporalClassSelector(rawData[activeKey]);
                loadDataset(activeKey);
            }
        }
    </script>
</body>
</html>
"""
    html_content = html_content.replace("{data_json}", data_json)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    print(f"Generated dashboard HTML page at {output_path}")

if __name__ == "__main__":
    main()
