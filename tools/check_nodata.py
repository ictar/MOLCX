import os
import csv
import argparse
import rasterio
import numpy as np
from pathlib import Path
from tqdm import tqdm

def get_tiff_nodata_info(tif_path):
    """
    Extract set nodata and check for possible nodata values in a TIFF file.
    """
    try:
        with rasterio.open(tif_path) as src:
            set_nodata = src.nodata
            
            # Common nodata candidates to look for
            candidates = {0, 255, -9999, -32768, 65535, -1}
            if set_nodata is not None:
                candidates.discard(set_nodata)
            
            found_candidates = set()
            
            # Use windowed reading to save memory
            for _, window in src.block_windows(1):
                # Read the chunk
                data = src.read(1, window=window)
                
                # Check for candidates in this chunk
                to_remove = set()
                for val in candidates:
                    if val in data:
                        found_candidates.add(val)
                        to_remove.add(val)
                
                # Remove found values from candidates to stop checking them
                candidates -= to_remove
                
                # If we've found all possible candidates, we can stop early
                if not candidates:
                    break
            
            return set_nodata, sorted(list(found_candidates))
    except Exception as e:
        print(f"Error processing {tif_path}: {e}")
        return None, []

def main():
    parser = argparse.ArgumentParser(description="Scan directory for TIFF nodata values and save to CSV.")
    parser.add_argument("root_dir", type=str, help="Root directory to scan.")
    parser.add_argument("--output", "-o", type=str, default="nodata_report.csv", help="Output CSV file path.")
    
    args = parser.parse_args()
    root_path = Path(args.root_dir)
    
    if not root_path.exists():
        print(f"Error: Directory {args.root_dir} does not exist.")
        return

    output_path = Path(args.output)
    fieldnames = ["aoi", "mapname", "mapyear", "set_nodata", "possible_nodata"]
    processed_keys = set()
    
    # Load existing results to support resume
    if output_path.exists():
        print(f"Resuming from existing file: {args.output}")
        with open(output_path, "r", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                processed_keys.add((row["aoi"], row["mapname"], row["mapyear"]))
    else:
        # Create file and write header
        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()

    # Get AOIs
    aois = [d for d in root_path.iterdir() if d.is_dir() and not d.name.startswith('.')]
    
    total_new = 0
    for aoi_dir in aois:
        aoi_name = aoi_dir.name
        
        # Get Years
        year_dirs = [d for d in aoi_dir.iterdir() if d.is_dir() and not d.name.startswith('.')]
        
        print(f"\nProcessing AOI: {aoi_name} with {len(year_dirs)} year(s)")
        
        for year_dir in year_dirs:
            # Get Map directories: {map}_{mapyear}
            map_dirs = [d for d in year_dir.iterdir() if d.is_dir() and not d.name.startswith('.')]
            
            for map_dir in tqdm(map_dirs, desc=f"Processing Maps for {aoi_name} (year: {year_dir.name})"):
                map_folder_name = map_dir.name
                
                # Try to split mapname and mapyear from folder name (e.g., ESA_2020)
                if "_" in map_folder_name:
                    parts = map_folder_name.rsplit("_", 1)
                    map_name = parts[0]
                    map_year = parts[1]
                else:
                    map_name = map_folder_name
                    map_year = "unknown"
                
                # Check if already processed
                if (aoi_name, map_name, map_year) in processed_keys:
                    continue
                
                # Find all TIFF files in this map directory
                tif_files = list(map_dir.glob("*.tif")) + list(map_dir.glob("*.tiff"))
                
                if not tif_files:
                    continue
                
                all_set_nodata = set()
                all_possible_nodata = set()
                
                # Process all TIFFs in the directory to ensure consistency
                for tif_path in tif_files:
                    set_nd, pos_nd = get_tiff_nodata_info(tif_path)
                    if set_nd is not None:
                        all_set_nodata.add(set_nd)
                    for val in pos_nd:
                        all_possible_nodata.add(val)
                
                # Format the results
                set_nodata_str = ",".join(map(str, sorted(all_set_nodata))) if all_set_nodata else "None"
                possible_nodata_str = ",".join(map(str, sorted(all_possible_nodata))) if all_possible_nodata else ""

                result_row = {
                    "aoi": aoi_name,
                    "mapname": map_name,
                    "mapyear": map_year,
                    "set_nodata": set_nodata_str,
                    "possible_nodata": possible_nodata_str
                }

                # Append to CSV immediately
                with open(output_path, "a", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writerow(result_row)
                
                processed_keys.add((aoi_name, map_name, map_year))
                total_new += 1

    print(f"\nDone! Results saved/appended to {args.output}")
    print(f"Total new entries: {total_new}")
    print(f"Total entries in file: {len(processed_keys)}")

if __name__ == "__main__":
    main()
