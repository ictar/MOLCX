"""
GeoPackage Spatial Filtering & Clipping Tool
===========================================

This tool extracts or clips features from a GeoPackage (GPKG) based on an Area of Interest (AOI) 
defined in a GeoJSON file. It is optimized for large spatial datasets.

MODES OF OPERATION:
1. Intersects (Default): Keeps whole polygons that have ANY overlap with the AOI.
2. Within (--within): Keeps only polygons that are COMPLETELY contained inside the AOI.
3. Clip (--clip): Physically cuts the polygons at the AOI boundary (modifies geometry).

KEY FEATURES:
- Automatic CRS Alignment: Detects GPKG projection and reprojects AOI automatically.
- Efficient Reading: Uses spatial indexing (via mask=) to only load relevant data from disk.
- Multi-AOI Handling: 
    - Default: Merges all features in GeoJSON into one AOI.
    - Split Mode (--split): Processes each feature in GeoJSON separately, creating individual output files.
- QGIS Compatibility: Cleans up GeometryCollections and ensures valid (Multi)Polygon output.

USAGE EXAMPLES:
---------------
1. Simple Filter (Combine AOIs):
   python tools/extract_gpkg_by_aoi.py -i world.gpkg -a aoi.geojson -o ./output

2. Precise Extraction (Only fully inside):
   python tools/extract_gpkg_by_aoi.py -i world.gpkg -a aoi.geojson -o ./output --within

3. Independent Outputs for Each Region:
   python tools/extract_gpkg_by_aoi.py -i world.gpkg -a regions.geojson -o ./output --split

4. Specify Layer for Multi-layer GPKG:
   python tools/extract_gpkg_by_aoi.py -i tiling.gpkg -a region.geojson -o ./output -l Features
"""

import json
import argparse
import geopandas as gpd
import pandas as pd
import os
import shutil
import logging
from pathlib import Path
import re

try:
    from colorama import Fore, Style, init
    init(autoreset=True)
    HAS_COLOR = True
except ImportError:
    HAS_COLOR = False

class ColoredFormatter(logging.Formatter):
    COLORS = {
        'INFO': Fore.GREEN,
        'WARNING': Fore.YELLOW,
        'ERROR': Fore.RED,
    }
    def format(self, record):
        if HAS_COLOR and record.levelname in self.COLORS:
            record.levelname = f"{self.COLORS[record.levelname]}{record.levelname}{Style.RESET_ALL}"
        return super().format(record)

handler = logging.StreamHandler()
handler.setFormatter(ColoredFormatter('%(levelname)s: %(message)s'))
logger = logging.getLogger(__name__)
logger.addHandler(handler)
logger.setLevel(logging.INFO)
logger.propagate = False

def filter_gpkg_by_aoi_single(input_gpkg, aoi_gdf, output_dir, aoi_label, clip=False, within=False, layer=None):
    """
    Internal function to process a single AOI geometry.
    """
    logger.info(f"Checking CRS of {input_gpkg}")
    # Get GPKG CRS without loading full data
    temp_gdf = gpd.read_file(input_gpkg, rows=1, layer=layer)
    gpkg_crs = temp_gdf.crs
    
    if aoi_gdf.crs != gpkg_crs:
        logger.info(f"Reprojecting AOI from {aoi_gdf.crs} to {gpkg_crs}")
        aoi_gdf = aoi_gdf.to_crs(gpkg_crs)

    logger.info(f"Loading GPKG with spatial mask: {input_gpkg}")
    # Efficiently load only features within the AOI bounding box
    gpkg_gdf = gpd.read_file(input_gpkg, mask=aoi_gdf, layer=layer)
    
    if len(gpkg_gdf) == 0:
        logger.warning(f"No polygons found within the AOI area '{aoi_label}'.")
        return
    
    if clip:
        logger.info(f"Clipping geometries to AOI '{aoi_label}'...")
        result_gdf = gpd.clip(gpkg_gdf, aoi_gdf)
    else:
        predicate = 'within' if within else 'intersects'
        logger.info(f"Filtering polygons using predicate: {predicate} for '{aoi_label}'...")
        # Use spatial join to find intersections/containment
        result_gdf = gpd.sjoin(gpkg_gdf, aoi_gdf, how='inner', predicate=predicate)
        
        # KEY FIX: Ensure we only keep original columns from the GPKG to avoid schema conflicts
        # This removes index_right and any other attributes from the AOI GeoJSON
        result_gdf = result_gdf[gpkg_gdf.columns]
            
    logger.info(f"Filtered from {len(gpkg_gdf)} to {len(result_gdf)} polygons.")
    
    if len(result_gdf) == 0:
        logger.warning(f"No polygons matched the criteria for '{aoi_label}'. No file will be saved.")
        return

    # Diagnostic info for debugging QGIS visibility
    logger.info(f"Resulting GeoDataFrame CRS: {result_gdf.crs}")
    geom_types = result_gdf.geom_type.unique()
    logger.info(f"Resulting Geometry types: {geom_types}")

    # KEY FIX: GPKG doesn't like GeometryCollections. If they exist, convert to MultiPolygon
    if 'GeometryCollection' in geom_types:
        logger.warning("GeometryCollection detected. Filtering for Polygons/MultiPolygons to ensure GPKG compatibility.")
        from shapely.geometry import MultiPolygon, Polygon
        def extract_polygons(geom):
            if geom.geom_type in ['Polygon', 'MultiPolygon']:
                return geom
            if geom.geom_type == 'GeometryCollection':
                # Extract only polygon parts
                polys = [g for g in geom.geoms if g.geom_type in ['Polygon', 'MultiPolygon']]
                if not polys: return None
                return polys[0] if len(polys) == 1 else MultiPolygon(polys)
            return None # Drop points/lines if any
        
        result_gdf.geometry = result_gdf.geometry.map(extract_polygons)
        # Remove any features that became None
        result_gdf = result_gdf[result_gdf.geometry.notnull()]
        logger.info(f"Cleaned geometry types: {result_gdf.geom_type.unique()}")

    if len(result_gdf) == 0:
        logger.warning(f"No valid polygon geometries remaining for '{aoi_label}'.")
        return

    # Prepare output path
    os.makedirs(output_dir, exist_ok=True)
    input_filename = Path(input_gpkg).stem
    
    if clip:
        suffix = "_clipped"
    elif within:
        suffix = "_within"
    else:
        suffix = "_intersects"
        
    output_filename = f"{input_filename}_{aoi_label}{suffix}.gpkg"
    output_path = os.path.join(output_dir, output_filename)
    
    logger.info(f"Saving result to: {output_path}")
    # Remove explicit crs= parameter as pyogrio/new geopandas handles it via the GDF metadata
    result_gdf.to_file(output_path, driver="GPKG")
    logger.info(f"Successfully created '{output_path}'.")

def filter_gpkg_by_aoi(input_gpkg, aoi_geojson, output_dir, clip=False, within=False, layer=None, split=False):
    """
    Main logic to handle GeoJSON input and routing.
    """
    logger.info(f"Loading AOIs from: {aoi_geojson}")
    full_aoi_gdf = gpd.read_file(aoi_geojson)
    aoi_filename = Path(aoi_geojson).stem

    if split:
        logger.info(f"Split mode enabled. Processing {len(full_aoi_gdf)} features individually. \n -> Columns: {full_aoi_gdf.columns}")
        # Try to find a name column for better file naming
        name_col = None
        for col in ['name', 'ID', 'id', 'Label', 'label', 'Name']:
            if col in full_aoi_gdf.columns:
                name_col = col
                break
        
        for idx, row in full_aoi_gdf.iterrows():
            label = str(row[name_col]) if name_col else f"{aoi_filename}_{idx}"
            # Create a single feature GDF
            single_aoi = gpd.GeoDataFrame([row], crs=full_aoi_gdf.crs)
            filter_gpkg_by_aoi_single(input_gpkg, single_aoi, output_dir, label, clip, within, layer)
    else:
        # Merge all into one AOI as before
        if len(full_aoi_gdf) > 1:
            logger.info("Multiple features found in AOI, dissolving into a single polygon for combined processing.")
            if hasattr(full_aoi_gdf, 'union_all'):
                aoi_geometry = full_aoi_gdf.union_all()
            else:
                aoi_geometry = full_aoi_gdf.unary_union
            aoi_gdf = gpd.GeoDataFrame(geometry=[aoi_geometry], crs=full_aoi_gdf.crs)
        else:
            aoi_gdf = full_aoi_gdf
            
        filter_gpkg_by_aoi_single(input_gpkg, aoi_gdf, output_dir, aoi_filename, clip, within, layer)
    
    logger.info("All tasks completed.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Filter or clip a GeoPackage by a GeoJSON AOI.")
    parser.add_argument("-i", "--input", required=True, help="Path to input GPKG file")
    parser.add_argument("-a", "--aoi", required=True, help="Path to AOI GeoJSON file")
    parser.add_argument("-o", "--output_dir", required=True, help="Directory to save the result")
    parser.add_argument("-l", "--layer", help="Layer name to read from the GPKG")
    parser.add_argument("--clip", action="store_true", help="Clip geometries to AOI boundary (cuts polygons)")
    parser.add_argument("--within", action="store_true", help="Filter for polygons entirely contained within the AOI")
    parser.add_argument("--split", action="store_true", help="Generate a separate output file for each polygon in the AOI GeoJSON")
    
    args = parser.parse_args()
    
    if args.clip and args.within:
        logger.error("--clip and --within are mutually exclusive. Please choose one.")
    else:
        filter_gpkg_by_aoi(args.input, args.aoi, args.output_dir, args.clip, args.within, args.layer, args.split)

    # Example: python extract_gpkg_by_aoi.py -i "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/Processing_and_data_descriptions/CCI_regions/Sentinel-2_UTM_Tiling_Grid.gpkg" -a "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/Processing_and_data_descriptions/CCI_regions/Africa_Siberia_Region.geojson" -o "/Users/qiong/Library/CloudStorage/OneDrive-PolitecnicodiMilano/CCI HRLC/Phase2/Processing_and_data_descriptions/CCI_regions/Sentine-2_UTM_Tiling_Grid_By_Region" --within --split