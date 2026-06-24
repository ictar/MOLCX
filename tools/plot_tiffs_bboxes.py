#!/usr/bin/env python3
"""
Tool for reading TIFF bounding boxes with potentially different CRSs,
reprojecting them, adding a basemap, and plotting them for PowerPoint presentation.
"""

import os
import re
import glob
import argparse
import logging
import rasterio
import pandas as pd
import geopandas as gpd
from shapely.geometry import box
import matplotlib.pyplot as plt
import matplotlib.patheffects as path_effects
import contextily as ctx

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def parse_args():
    parser = argparse.ArgumentParser(
        description="Read TIFF files, extract bounding boxes (handling different CRSs), and plot them on a basemap for PPT slides."
    )
    parser.add_argument(
        "--dir", "-d",
        type=str,
        default=".",
        help="Directory to search for TIFF files (default: current directory)."
    )
    parser.add_argument(
        "--pattern", "-p",
        type=str,
        default="*.tif",
        help="Filename pattern/glob to match (default: *.tif). For recursive search, use '**/*.tif'."
    )
    parser.add_argument(
        "--output", "-o",
        type=str,
        default="tiff_bboxes_map.png",
        help="Path to save the generated map image (default: tiff_bboxes_map.png)."
    )
    parser.add_argument(
        "--basemap", "-b",
        type=str,
        default="Esri.WorldImagery",
        choices=["CartoDB.Positron", "CartoDB.DarkMatter", "OpenStreetMap.Mapnik", "Esri.WorldImagery", "Esri.WorldTopoMap"],
        help="Contextily basemap provider to use (default: Esri.WorldImagery)."
    )
    parser.add_argument(
        "--fontsize",
        type=int,
        default=8,
        help="Font size of the labels (default: 8)."
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=300,
        help="DPI of the output image (default: 300 for high quality slides)."
    )
    parser.add_argument(
        "--alpha",
        type=float,
        default=0.15,
        help="Opacity/alpha of the fill inside bounding boxes (default: 0.15)."
    )
    parser.add_argument(
        "--linewidth",
        type=float,
        default=2.0,
        help="Width of bounding box borders (default: 2.0)."
    )
    parser.add_argument(
        "--title",
        type=str,
        default=None,
        help="Title of the plot (optional)."
    )
    parser.add_argument(
        "--no-labels",
        action="store_true",
        help="Disable plotting filename labels next to bounding boxes."
    )
    return parser.parse_args()

def get_basemap_provider(name):
    providers = {
        "CartoDB.Positron": ctx.providers.CartoDB.Positron,
        "CartoDB.DarkMatter": ctx.providers.CartoDB.DarkMatter,
        "OpenStreetMap.Mapnik": ctx.providers.OpenStreetMap.Mapnik,
        "Esri.WorldImagery": ctx.providers.Esri.WorldImagery,
        "Esri.WorldTopoMap": ctx.providers.Esri.WorldTopoMap,
    }
    return providers.get(name, ctx.providers.Esri.WorldImagery)

def main():
    args = parse_args()
    
    # 1. Scan for TIFF files
    search_path = os.path.join(args.dir, args.pattern)
    recursive = "**" in args.pattern
    logger.info(f"Scanning for files matching: {search_path} (recursive={recursive})")
    
    tiff_files = glob.glob(search_path, recursive=recursive)
    if not tiff_files:
        logger.error(f"No TIFF files found matching pattern: {search_path}")
        return

    logger.info(f"Found {len(tiff_files)} TIFF files. Extracting bounding boxes...")
    
    # 2. Extract bounding boxes and CRSs
    gdfs = []
    for filepath in tiff_files:
        filename = os.path.basename(filepath)
        try:
            with rasterio.open(filepath) as src:
                bounds = src.bounds
                crs = src.crs
                
                if crs is None:
                    logger.warning(f"File {filename} has no CRS defined. Skipping.")
                    continue
                
                # Extract Sentinel-2 style Tile ID (e.g. 43VCH)
                tid_match = re.search(r'(\d{2}[A-Z]{3})', filename, re.IGNORECASE)
                tid = tid_match.group(1).upper() if tid_match else filename
                
                # Create geometry box
                geom = box(bounds.left, bounds.bottom, bounds.right, bounds.top)
                
                # Create a temporary GeoDataFrame for reprojection
                gdf_temp = gpd.GeoDataFrame(
                    {"filename": [filename], "path": [filepath], "tid": [tid]},
                    geometry=[geom],
                    crs=crs
                )
                
                # Reproject to Web Mercator (EPSG:3857) for Contextily basemaps
                gdf_reprojected = gdf_temp.to_crs(epsg=3857)
                gdfs.append(gdf_reprojected)
                
                logger.info(f"Successfully processed {filename} (TID: {tid}) | CRS: {crs.to_string()}")
        except Exception as e:
            logger.error(f"Error reading {filename}: {e}")
            
    if not gdfs:
        logger.error("No valid bounding boxes extracted. Exiting.")
        return

    # Combine all GeoDataFrames
    gdf_all = gpd.GeoDataFrame(pd.concat(gdfs, ignore_index=True), crs="EPSG:3857")
    
    # 3. Plotting Setup (16:9 ratio for slides)
    fig, ax = plt.subplots(figsize=(13.33, 7.5)) # 16:9 standard PowerPoint slide dimensions
    
    # Distinct color palette from matplotlib (e.g. neon/bright colors look best on dark satellite imagery)
    colors = plt.cm.rainbow([i / len(gdf_all) for i in range(len(gdf_all))])
    
    # Plot bounding boxes
    for idx, row in gdf_all.iterrows():
        color = colors[idx]
        # Plot outline and fill
        gpd.GeoSeries([row.geometry]).plot(
            ax=ax,
            facecolor=color,
            edgecolor=color,
            alpha=args.alpha,
            linewidth=args.linewidth,
            label=row['tid']
        )
        
        # Plot outline only for clear border definition
        gpd.GeoSeries([row.geometry]).boundary.plot(
            ax=ax,
            color=color,
            linewidth=args.linewidth
        )

    # Add labels with collision avoidance (preventing overlap)
    if not args.no_labels:
        placed_positions = []
        
        for idx, row in gdf_all.iterrows():
            geom_bbox = row.geometry.bounds  # (minx, miny, maxx, maxy)
            w = geom_bbox[2] - geom_bbox[0]
            h = geom_bbox[3] - geom_bbox[1]
            cx, cy = row.geometry.centroid.x, row.geometry.centroid.y
            
            # Local threshold based on the tile size (approx 35% of tile dimension)
            threshold = min(w, h) * 0.38
            
            # Candidate positions within the bounding box to keep labels inside their footprint
            candidates = [
                (cx, cy),                      # Center
                (cx - w * 0.22, cy + h * 0.22), # Top-Left
                (cx + w * 0.22, cy - h * 0.22), # Bottom-Right
                (cx + w * 0.22, cy + h * 0.22), # Top-Right
                (cx - w * 0.22, cy - h * 0.22), # Bottom-Left
                (cx, cy + h * 0.25),           # Top-Center
                (cx, cy - h * 0.25),           # Bottom-Center
                (cx - w * 0.25, cy),           # Left-Center
                (cx + w * 0.25, cy),           # Right-Center
            ]
            
            # Find the first candidate that doesn't overlap with any placed labels
            best_pos = candidates[0]
            for cand_x, cand_y in candidates:
                overlap = False
                for px, py in placed_positions:
                    dist = ((cand_x - px)**2 + (cand_y - py)**2)**0.5
                    if dist < threshold:
                        overlap = True
                        break
                if not overlap:
                    best_pos = (cand_x, cand_y)
                    break
            
            placed_positions.append(best_pos)
            final_x, final_y = best_pos
            
            # Draw label with high contrast drop shadow/border for satellite map readability
            txt = ax.text(
                final_x, final_y,
                row['tid'],
                fontsize=args.fontsize,
                fontweight='bold',
                color='white',
                ha='center',
                va='center'
            )
            txt.set_path_effects([
                path_effects.withStroke(linewidth=2, foreground='black')
            ])

    # 4. Add Basemap
    basemap_provider = get_basemap_provider(args.basemap)
    try:
        ctx.add_basemap(ax, source=basemap_provider, zoom="auto", attribution="")
        logger.info(f"Added basemap: {args.basemap}")
        
        # Draw a clean, small custom attribution that fits inside the map layout
        ax.text(
            0.99, 0.01,
            "Tiles (C) Esri | Source: Esri, i-cubed, USDA, USGS",
            transform=ax.transAxes,
            fontsize=6,
            color='white',
            ha='right',
            va='bottom',
            alpha=0.75,
            path_effects=[path_effects.withStroke(linewidth=1.2, foreground='black')]
        )
    except Exception as e:
        logger.warning(f"Failed to add basemap: {e}. Plotting without basemap.")
    
    # Beautify the presentation style
    if args.title:
        ax.set_title(args.title, fontsize=16, fontweight='bold', pad=15)
        
    ax.set_axis_off()
    plt.tight_layout()
    
    # Save target output
    try:
        output_dir = os.path.dirname(os.path.abspath(args.output))
        os.makedirs(output_dir, exist_ok=True)
        plt.savefig(args.output, dpi=args.dpi, bbox_inches='tight', transparent=True)
        logger.info(f"Successfully saved PPT map to {args.output}")
    except Exception as e:
        logger.error(f"Error saving file {args.output}: {e}")
    finally:
        plt.close()

if __name__ == "__main__":
    main()
