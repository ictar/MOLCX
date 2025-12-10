#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
Raster Comparison Tool (raster_diff.py)

A tool for comparing two rasters (or rasters in two directories) one by one.

Features:
- Compare CRS (projection)
- Compare Transform (resolution and range)
- Compare Bnad count and Nodata values
- Compare raster values ​​band-by-band (supports int and float)
- Automatically unzip .zip and .tar.gz files
- Compare files with the same name in two directories
- Save comparison results as a JSON file

Usage:
# Compare two files
python raster_diff.py file_a.tif file_b.tif -o report.json

# Compare two compressed files
python raster_diff.py data.zip other_data.tar.gz -o report.json

# Compare two directories
python raster_diff.py /path/to/dir_a /path/to/dir_b -o report.json

# Compare two directories and offer the suffix
python raster_diff.py /path/to/dir_a /path/to/dir_b -o report.json --suffix-a 'label_1.tif' --suffix-b 'label_2.tif'
"""

import os
import argparse
import json
import zipfile
import tarfile
import tempfile
import shutil
import numpy as np
import rasterio
from pathlib import Path
from datetime import datetime

# Supported raster and compressed file extensions
RASTER_EXTENSIONS = ('.tif', '.tiff')
COMPRESS_EXTENSIONS = ('.zip', '.tar.gz', '.gz', '.tgz')
SUPPORTED_EXTENSIONS = RASTER_EXTENSIONS + COMPRESS_EXTENSIONS

def _nan_safe_compare(val1, val2):
    """Compare two values ​​safely and handle NaN correctly."""
    if val1 is None and val2 is None:
        return True
    if val1 is None or val2 is None:
        return False
    if np.isnan(val1) and np.isnan(val2):
        return True
    return val1 == val2

def handle_compression(file_path: Path, temp_dir: Path) -> Path:
    """
    Process the input file. If it is already decompressed, return the original path.

    If it is a compressed file, decompress it to temp_dir and return the path to the first TIF file found.
    """
    if file_path.suffix.lower() in RASTER_EXTENSIONS:
        # It's already a TIF, no further action is needed.
        return file_path

    if file_path.suffix.lower() not in COMPRESS_EXTENSIONS:
        raise ValueError(f"Unsuuport file type: {file_path.name}")

    # Create a unique subdirectory for extracting this file.
    extract_dir = Path(tempfile.mkdtemp(dir=temp_dir))
    
    print(f"  Extracting: {file_path.name}...")
    try:
        if file_path.suffix == '.zip':
            with zipfile.ZipFile(file_path, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)
        
        elif file_path.suffix in ('.tar.gz', '.gz', '.tgz'):
            with tarfile.open(file_path, 'r:*') as tar_ref:
                tar_ref.extractall(extract_dir)
        
    except Exception as e:
        raise IOError(f"Uncompressing file failed {file_path.name}: {e}")

    # Locate the extracted TIF file
    # Use rglob for recursive search
    tif_files = list(extract_dir.rglob('*.tif')) + list(extract_dir.rglob('*.tiff'))
    
    if not tif_files:
        raise FileNotFoundError(f"Cannot find .tif file in {file_path.name}.")
    
    if len(tif_files) > 1:
        print(f"  Warning: multiple .tif files found in {file_path.name} and the first one would be used: {tif_files[0].name}")

    return tif_files[0]

def compare_rasters(raster_path1: str, raster_path2: str) -> dict:
    """
    Compare all attributes of two raster files.
    """
    results = {
        'file_a': str(raster_path1),
        'file_b': str(raster_path2),
        'is_same': True,
        'differences': []
    }

    try:
        with rasterio.open(raster_path1) as src1, rasterio.open(raster_path2) as src2:
            
            # 1. Compare the number of bands
            if src1.count != src2.count:
                results['is_same'] = False
                results['differences'].append({
                    "type": "BandCount",
                    "A": src1.count,
                    "B": src2.count,
                    "message": f"Band count mismatch: A={src1.count}, B={src2.count}"
                })
                # This is a fundamental difference, and further comparisons may be meaningless, but we will continue to examine the metadata.
            
            # 2. Compare CRS
            if src1.crs != src2.crs:
                results['is_same'] = False
                results['differences'].append({
                    "type": "CRS",
                    "A": str(src1.crs),
                    "B": str(src2.crs),
                    "message": f"CRS mismatch: A={src1.crs}, B={src2.crs}"
                })

            # 3. Compare Transform (resolution and origin points)
            # Use allclose to handle floating-point precision issues.
            if not np.allclose(src1.transform, src2.transform):
                results['is_same'] = False
                results['differences'].append({
                    "type": "Transform",
                    "A": tuple(src1.transform), # Convert to tuple for JSON serialization
                    "B": tuple(src2.transform),
                    "message": f"Transform mismatch: A={src1.transform}, B={src2.transform}"
                })
            
            # 4. Compare Nodata (per band)
            # src.nodatavals: a tuple containing nodata values ​​for all bands.
            if len(src1.nodatavals) != len(src2.nodatavals):
                results['is_same'] = False
                results['differences'].append({
                    "type": "Nodata",
                    "A": src1.nodatavals,
                    "B": src2.nodatavals,
                    "message": "Length of Nodata tuple mismatch"
                })
            else:
                for i in range(len(src1.nodatavals)):
                    if not _nan_safe_compare(src1.nodatavals[i], src2.nodatavals[i]):
                        results['is_same'] = False
                        results['differences'].append({
                            "type": "Nodata",
                            "band": i + 1,
                            "A": src1.nodatavals[i],
                            "B": src2.nodatavals[i],
                            "message": f"Band {i+1} Nodata mismatch: A={src1.nodatavals[i]}, B={src2.nodatavals[i]}"
                        })
            # 4b. Comopare data type (Dtype)
            if src1.dtypes != src2.dtypes:
                results['is_same'] = False
                results['differences'].append({
                    "type": "Dtype",
                    "A": src1.dtypes, # (e.g., 'uint8', ...)
                    "B": src2.dtypes, # (e.g., 'float32', ...)
                    "message": f"Data type (dtypes) mismatch: A={src1.dtypes}, B={src2.dtypes}"
                })
            # 5. Compare value per band
            # ​​only if the band counts are the same.
            if src1.count != src2.count:
                results['differences'].append({
                    "type": "ValueMismatch",
                    "message": "Skip the raster value comparison due to a mismatch in the number of bands."
                })
                return results

            for i in range(1, src1.count + 1):
                # use masked=True to handle nodata automatically
                data1 = src1.read(i, masked=True)
                data2 = src2.read(i, masked=True)
                
                # Check if the nodata mask positions are consistent,
                # that is, if the valid data regions are consistent
                mask_diff_pixels = np.count_nonzero(data1.mask != data2.mask)

                # Check if the values ​​are consistent
                # We've promoted the data type to float64 for safe subtraction
                # (e.g., to prevent uint8(10) - uint8(20) overflow)
                diff_array = data1.astype(np.float64) - data2.astype(np.float64)
                
                # `diff_array` will mask the areas where either `data1` or `data2` is nodata.
                # `value_diff_pixels` only calculates the differences within the *valid data region*.
                value_diff_pixels = (diff_array != 0).sum()
                #print((diff_array != 0).sum(), " v.s. ", np.count_nonzero(~np.isnan(diff_array)))

                if value_diff_pixels > 0 or mask_diff_pixels > 0:
                    results['is_same'] = False
                    
                    # prepare detailed stats dict
                    stats = {
                        "type": "ValueMismatch",
                        "band": i,
                        "pixels_with_different_values": int(value_diff_pixels),
                        "pixels_with_different_nodata_mask": int(mask_diff_pixels),
                        "nodata_pixels_in_A": int(data1.mask.sum()),
                        "nodata_pixels_in_B": int(data2.mask.sum())
                    }

                    # Statistics are only calculated when there are numerical differences.
                    if value_diff_pixels > 0:
                        stats["max_difference"] = float(np.ma.filled(diff_array.max(), np.nan))
                        stats["min_difference"] = float(np.ma.filled(diff_array.min(), np.nan))
                        stats["mean_difference"] = float(np.ma.filled(diff_array.mean(), np.nan))
                        stats["mean_absolute_difference"] = float(np.ma.filled(np.ma.abs(diff_array).mean(), np.nan))
                        stats["std_dev_of_difference"] = float(np.ma.filled(diff_array.std(), np.nan))
                    
                    results['differences'].append(stats)
            
    except Exception as e:
        results['is_same'] = False
        results['differences'] = [{
            "type": "Error",
            "message": f"Error when comparing: {e}"
        }]

    return results

def compare_directories(dir_a: Path, dir_b: Path, temp_dir: Path, suffix_a: str = None, suffix_b: str = None) -> list:
    """
    Compare the two directories and find and compare files with the same name.
    """
    print(f"Begin to compare directories:\n  A: {dir_a}\n  B: {dir_b}")
    
    all_results = []
    # mode 1: match basic name + suffix
    if suffix_a and suffix_b:
        print(f"Mode: match --suffix-a '{suffix_a}' and --suffix-b '{suffix_b}'")
        
        # 1. find all matched basic name
        # {str(f.relative_to(dir_a)).removesuffix(suffix_a) for ...}
        # use rglob(f"*{suffix_a}") to find all match file
        files_a_bases = set()
        for f in dir_a.rglob(f"*{suffix_a}"):
            if f.name.startswith('.'): continue
            rel_path_str = str(f.relative_to(dir_a))
            if rel_path_str.endswith(suffix_a):
                files_a_bases.add(rel_path_str[:-len(suffix_a)]) # 'removesuffix' 兼容性

        files_b_bases = set()
        for f in dir_b.rglob(f"*{suffix_b}"):
            if f.name.startswith('.'): continue
            rel_path_str = str(f.relative_to(dir_b))
            if rel_path_str.endswith(suffix_b):
                files_b_bases.add(rel_path_str[:-len(suffix_b)])

        common_bases = files_a_bases.intersection(files_b_bases)
        bases_only_in_a = files_a_bases.difference(files_b_bases)
        bases_only_in_b = files_b_bases.difference(files_b_bases)

        print(f"\n--- Comparing {len(common_bases)} files with same prefix ---")
        for base in sorted(list(common_bases)):
            path_a = dir_a / (base + suffix_a)
            path_b = dir_b / (base + suffix_b)
            print(f"Comparing: {path_a.name} <-> {path_b.name}")
            
            try:
                tif_a = handle_compression(path_a, temp_dir)
                tif_b = handle_compression(path_b, temp_dir)
                result = compare_rasters(tif_a, tif_b)
                result['file_a'] = str(path_a)
                result['file_b'] = str(path_b)
                all_results.append(result)
            except Exception as e:
                all_results.append({
                    'file_a': str(path_a),
                    'file_b': str(path_b),
                    'is_same': False,
                    'differences': [f"Error occurred during processing or comparison: {e}"]
                })
        
        # report mismatch
        if bases_only_in_a:
            print(f"\n--- {len(bases_only_in_a)} files cannot find matched in B ---")
            for base in sorted(list(bases_only_in_a)):
                all_results.append({
                    'file_a': str(dir_a / (base + suffix_a)), 'file_b': None,
                    'is_same': False, 'differences': [{"type": "MissingPair", "message": f"Cannot find corresponding '{base + suffix_b}' in {dir_b.name}."}]
                })
        if bases_only_in_b:
            print(f"\n--- {len(bases_only_in_b)} files cannot find matched in A ---")
            for base in sorted(list(bases_only_in_b)):
                all_results.append({
                    'file_a': None, 'file_b': str(dir_b / (base + suffix_b)),
                    'is_same': False, 'differences': [{"type": "MissingPair", "message": f"Cannot find corresponding '{base + suffix_a}' in {dir_a.name}."}]
                })
    else: # mode 2: match with the same name
        print("Mode: match files with same name (--suffix-a/b are not provided)")
        # Recursively search for all supported files
        files_a = set(f.relative_to(dir_a) for f in dir_a.rglob('*') if f.suffix.lower() in SUPPORTED_EXTENSIONS and not f.name.startswith('.'))
        files_b = set(f.relative_to(dir_b) for f in dir_b.rglob('*') if f.suffix.lower() in SUPPORTED_EXTENSIONS and not f.name.startswith('.'))
        
        common_files = files_a.intersection(files_b)
        files_only_in_a = files_a.difference(files_b)
        files_only_in_b = files_b.difference(files_a)

        # 1. Compare files with the same name
        print(f"\n--- Comparing {len(common_files)} files with same name ---")
        for rel_path in sorted(list(common_files)):
            print(f"Comparing: {rel_path}")
            
            path_a = dir_a / rel_path
            path_b = dir_b / rel_path
            
            try:
                # Process possible compressed files
                tif_a = handle_compression(path_a, temp_dir)
                tif_b = handle_compression(path_b, temp_dir)
                
                # Compare the decompressed TIF
                result = compare_rasters(tif_a, tif_b)
                # Use the original path in the report
                result['file_a'] = str(path_a)
                result['file_b'] = str(path_b)
                all_results.append(result)
                
            except Exception as e:
                all_results.append({
                    'file_a': str(path_a),
                    'file_b': str(path_b),
                    'is_same': False,
                    'differences': [f"Error occurred during processing or comparison: {e}"]
                })
        
        # 2. The report only found the file in A.
        if files_only_in_a:
            print(f"\n--- {len(files_only_in_a)} files are only found in path 1 {dir_a} ---")
            for rel_path in sorted(list(files_only_in_a)):
                all_results.append({
                    'file_a': str(dir_a / rel_path),
                    'file_b': None,
                    'is_same': False,
                    'differences': [f"Files that are missing in {dir_b.name}."]
                })

        # 3. The report only found the file in B.
        if files_only_in_b:
            print(f"\n--- {len(files_only_in_b)} files are only found in path 2 {dir_b} ---")
            for rel_path in sorted(list(files_only_in_b)):
                all_results.append({
                    'file_a': None,
                    'file_b': str(dir_b / rel_path),
                    'is_same': False,
                    'differences': [f"Files that are missing in {dir_a.name}."]
                })
            
    return all_results

def main():
    parser = argparse.ArgumentParser(
        description="Compare two raster files or raster files in a directory.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("input1", help="The first raster file or directory (A)")
    parser.add_argument("input2", help="The second raster file or directory (B)")
    parser.add_argument(
        "-o", "--output", 
        required=True, 
        help="Path to the JSON report file that saves the comparison results"
    )
    parser.add_argument(
        "--suffix-a",
        help="[Only in DIR mod] suffix of file in directory (A) (e.g., '_uncompressed.tif')"
    )
    parser.add_argument(
        "--suffix-b",
        help="[Only in DIR mod] suffix of file in directory (A) (e.g., '_compressed.tif')"
    )
    parser.add_argument(
        "--ignore-missing",
        help="Ignore the case when there is no corresponding pair.",
        action="store_true"
    )
    args = parser.parse_args()

    print(f"If ignore missing pairs: {args.ignore_missing}")
    # Standardize path
    path1 = Path(args.input1).resolve()
    path2 = Path(args.input2).resolve()
    output_path = Path(args.output).resolve()
    if (args.suffix_a and not args.suffix_b) or (not args.suffix_a and args.suffix_b):
        parser.error("--suffix-a and --suffix-b should be provided in the same time.")
    meta = {
            'path1': str(path1),
            'path2': str(path2),
            'out_path': str(output_path),
            'compare_ts': str(datetime.today()),
        }

    if not path1.exists():
        print(f"Error: input 1 is not found: {path1}")
        return
    if not path2.exists():
        print(f"Error: input 2 is not found: {path2}")
        return

    # Create a temporary directory for decompression.
    temp_dir = tempfile.mkdtemp(prefix="raster_diff_")
    print(f"Create a temporary directory: {temp_dir}")
    
    results = []
    
    try:
        if path1.is_file() and path2.is_file():
            # --- Mod 1: file vs file ---
            print("Mode: Compare two files")
            tif1 = handle_compression(path1, temp_dir)
            tif2 = handle_compression(path2, temp_dir)
            result = compare_rasters(tif1, tif2)
            # The report still uses the original filename.
            result['file_a'] = str(path1)
            result['file_b'] = str(path2)
            results.append(result)

        elif path1.is_dir() and path2.is_dir():
            # --- Mod 2: dictory vs dictory ---
            print("Mod 2: Compare two directories")
            results = compare_directories(path1, path2, temp_dir, args.suffix_a, args.suffix_b)
            
        else:
            print("Error: Both inputs must be either files or directories.")
            return
            
        print("\n" + "="*30)
        print(f"Comparison complete. Report saved to: {output_path}")

        # Check for any differences.
        total_same = sum(1 for r in results if 'is_same' in r and r['is_same'])
        missing_pair_count = 0
        for r in results:
            for diff in r['differences']:
                if diff['type'] == 'MissingPair':
                    missing_pair_count += 1
            
        meta['number_of_compared_files'] = len(results)
        meta['number_of_inconsistent_files'] = len(results) - total_same
        if (len(results) == total_same) or (args.ignore_missing and len(results) == total_same+missing_pair_count):
            print(f"✅ All comparison items are completely identical. ({total_same} pairs are same; {missing_pair_count} cannot find corresponding.)")
            meta['is_same'] = True
        else:
            print(f"❌ Discover the differences! {len(results) - total_same} / {len(results)} items are inconsistent.")
            meta['is_same'] = False

        # append meta information
        results.append(meta)
        # --- Save result ---
        # Ensure the output directory exists.
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=4, ensure_ascii=False)
        
    finally:
        # --- Clean up temporary directories ---
        try:
            print(f"Clean up temporary directories: {temp_dir}")
            shutil.rmtree(temp_dir)
        except Exception as e:
            print(f"⚠️ Warning: Failed to clean up temporary directory: {e}")

if __name__ == "__main__":
    main()