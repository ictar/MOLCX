#!/usr/bin/env python3
"""
export_benchmark_to_gpkg.py
==========================
Export benchmarking results to a GeoPackage (.gpkg) file for use in QGIS.
Each feature represents an MGRS tile with associated performance metrics.

Usage
-----
python3 export_benchmark_to_gpkg.py --input_dir "path/to/benchmark_tiles"
"""

import argparse
import os
import re
from pathlib import Path
import pandas as pd
import geopandas as gpd
from shapely.geometry import Polygon
import mgrs as mgrs_lib
import warnings

# Suppress mgrs warnings
warnings.filterwarnings("ignore", category=RuntimeWarning, module="mgrs")

def extract_tid(filename: str) -> str:
    """Extract 5-char MGRS tile ID from filename."""
    match = re.search(r'_([0-9]{2}[A-Z]{3})_', filename)
    if match:
        return match.group(1)
    match = re.search(r'([0-9]{2}[A-Z]{3})', filename)
    return match.group(1) if match else "UNKNOWN"

def mgrs_to_polygon(tile_id: str):
    """Convert MGRS tile ID to a shapely Polygon (WGS-84)."""
    if tile_id == "UNKNOWN":
        return None
    m = mgrs_lib.MGRS()
    # Sample a 3x3 grid within the 100km square to find the envelope
    sample_offsets = [0, 50000, 99999]
    lats, lons = [], []
    for e in sample_offsets:
        for n in sample_offsets:
            try:
                lat, lon = m.toLatLon(f"{tile_id}{e:05d}{n:05d}")
                lats.append(lat)
                lons.append(lon)
            except:
                pass
    if not lats:
        return None
    
    # Bounding box of the sampled points
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)
    
    return Polygon([
        (min_lon, min_lat),
        (min_lon, max_lat),
        (max_lon, max_lat),
        (max_lon, min_lat),
        (min_lon, min_lat)
    ])

def load_all_metrics(input_dir: Path):
    """Scan and load OA, Kappa, and other overall metrics."""
    data = []
    # Scan for comparison directories
    comp_dirs = [d for d in input_dir.iterdir() if d.is_dir() and d.name.startswith("compare_")]
    
    for c_dir in comp_dirs:
        comp_group = c_dir.name.replace("compare_", "")
        # Use *_all_metrics_summary.csv which contains OA, Kappa, etc.
        metric_files = [f for f in c_dir.glob("*_all_metrics_summary.csv") if not f.name.startswith(".")]
        for f in metric_files:
            tid = extract_tid(f.name)
            try:
                df = pd.read_csv(f)
                row_data = {"Comparison": comp_group, "TileID": tid}
                # Pivot Metric/Value to columns
                for _, row in df.iterrows():
                    m_name = str(row['Metric'])
                    if m_name == "mIoU": continue # Skip mIoU as requested
                    row_data[m_name] = float(row['Value'])
                data.append(row_data)
            except Exception as e:
                print(f"Error parsing {f}: {e}")
    return data

def main():
    parser = argparse.ArgumentParser(description="Export benchmark results to GeoPackage.")
    parser.add_argument("--input_dir", required=True, help="Directory containing benchmark_tiles")
    parser.add_argument("--output", default=None, help="Output .gpkg file path")
    args = parser.parse_args()
    
    input_path = Path(args.input_dir)
    if not input_path.exists():
        print(f"Input directory not found: {input_path}")
        return

    # 1. Load Data
    print(f"Scanning metrics in: {input_path}")
    data_list = load_all_metrics(input_path)
    if not data_list:
        print("No metrics found. Check if *_all_metrics_summary.csv files exist.")
        return
        
    df = pd.DataFrame(data_list)
    print(f"Loaded {len(df)} records across {df['Comparison'].nunique()} comparison groups.")
    
    # 2. Create Geometries
    print("Generating geometries for unique MGRS tiles...")
    unique_tids = df['TileID'].unique()
    geoms = {tid: mgrs_to_polygon(tid) for tid in unique_tids}
    df['geometry'] = df['TileID'].map(geoms)
    
    # 3. Create GeoDataFrame
    gdf = gpd.GeoDataFrame(df, geometry='geometry', crs="EPSG:4326")
    gdf = gdf.dropna(subset=['geometry'])
    
    # 4. Save to GPKG
    output_path = args.output
    if not output_path:
        output_path = input_path / "aggregated_results" / "benchmark_results.gpkg"
        output_path.parent.mkdir(parents=True, exist_ok=True)
    
    output_path = str(output_path)
    print(f"Saving to: {output_path}")
    
    # Layer 1: Long format (all data) - Best for Atlas filtering or Categorized style
    gdf.to_file(output_path, driver="GPKG", layer="all_results")
    
    # Layer 2: Wide format (one row per tile) - Best for side-by-side or difference calcs
    # We pivot OA and Kappa
    try:
        # Pivot the metrics: index=TileID, columns=Comparison, values=[OA, Kappa, etc]
        metrics = [c for c in gdf.columns if c not in ['Comparison', 'TileID', 'geometry']]
        wide_df = gdf.pivot(index='TileID', columns='Comparison', values=metrics)
        # Flatten multi-index columns: 'OA_comp1', 'Kappa_comp1', etc.
        wide_df.columns = [f"{m}_{c}" for m, c in wide_df.columns]
        wide_df = wide_df.reset_index()
        # Re-attach geometry
        wide_gdf = gpd.GeoDataFrame(wide_df, geometry=wide_df['TileID'].map(geoms), crs="EPSG:4326")
        wide_gdf.to_file(output_path, driver="GPKG", layer="results_comparison_wide")
        print("Added 'results_comparison_wide' layer for direct side-by-side comparison.")
    except Exception as e:
        print(f"Could not create wide layer (might be inconsistent metrics): {e}")

    # Layer 3: Control layer for Atlas (Unique Comparisons)
    comp_list = pd.DataFrame({"Comparison": df['Comparison'].unique()})
    # Just a dummy geometry (Point 0,0) or no geometry if supported, 
    # but GPKG layers usually want a geometry. Let's skip it or make it non-spatial if possible.
    # Actually, for QGIS Atlas, it's common to use a non-spatial table.
    comp_list.to_csv(str(Path(output_path).with_suffix(".comparisons.csv")), index=False)

    print("✅ Export complete!")

if __name__ == "__main__":
    main()
