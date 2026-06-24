import re
import argparse
from pathlib import Path

def is_valid_tiff(file_path):
    try:
        from osgeo import gdal
        gdal.UseExceptions()
        ds = gdal.Open(str(file_path))
        if ds is None:
            return False
        band = ds.GetRasterBand(1)
        if band is None:
            return False
        # Read a single pixel to check if the file is readable and not corrupt
        band.ReadAsArray(0, 0, 1, 1)
        return True
    except Exception as e:
        print(f"Warning: File {file_path.name} is corrupt or unreadable: {e}")
        return False

def generate_tid_list(tiffs_dir, output_file_path, append):
    print(f"Scanning directory: {tiffs_dir}")
    tiffs_dir_path = Path(tiffs_dir)
    if not tiffs_dir_path.exists():
        print(f"Error: Directory {tiffs_dir} does not exist.")
        return

    # S2 tile ID regex: 2 digits + 3 uppercase letters (e.g., 37PGN)
    tile_pattern = re.compile(r'\b[0-9]{2}[A-Z]{3}\b')
    
    tids = set()
    for file in tiffs_dir_path.glob("*.tif"):
        filename = file.name
        
        # Verify if the TIFF file is valid and not corrupt
        if not is_valid_tiff(file):
            print(f"Skipping corrupt or incomplete file: {filename}")
            continue
        # Match S2 Tile ID anywhere in the filename
        match = tile_pattern.search(filename)
        if match:
            tid = match.group(0)
            tids.add(tid)
            print(f"Found tile ID {tid} in file {filename}")
        else:
            # Fallback split
            parts = filename.split("_")
            if len(parts) >= 2 and re.match(r'^[0-9]{2}[A-Z]{3}$', parts[1]):
                tid = parts[1]
                tids.add(tid)
                print(f"Found tile ID {tid} in file {filename} (fallback split)")

    sorted_tids = sorted(list(tids))
    print(f"Total unique tile IDs found: {len(sorted_tids)}")
    
    # Ensure parent directory of output_file_path exists
    out_path = Path(output_file_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    
    if append and out_path.exists():
        with open(out_path, "a") as f:
            f.write("\n".join(sorted_tids) + "\n")
    else:
        with open(out_path, "w") as f:
            f.write("\n".join(sorted_tids) + "\n")
    print(f"Saved tile IDs to: {out_path.resolve()}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scan a folder of TIFFs to generate an existing_tid_list.txt file")
    parser.add_argument("tiffs_dir", help="Directory containing the exported .tif files")
    parser.add_argument("output_file_path", help="Path to write the output existing_tid_list.txt file")
    parser.add_argument("append", action='store_true', help="Whether to append to the output file instead of overwriting (default: False)")
    args = parser.parse_args()
    
    generate_tid_list(args.tiffs_dir, args.output_file_path, args.append)
