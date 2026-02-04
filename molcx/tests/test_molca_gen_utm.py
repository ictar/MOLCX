'''
Here, we test the UTM tile-based parallel processing functionality of the MOLCA module.
'''
import pytest
import os
import numpy as np
import rasterio
from rasterio.warp import reproject, Resampling
from pathlib import Path

AGREEMENT_THRESHOLD = 0.95  # Minimum acceptable spatial agreement ratio
RATIO_DIFF_TOLERANCE = 0.05
# Win
RESULT_BASE_DIR = Path(r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing")
## Africa
#CCI_DIR = Path(r"S:\InPolimi\ResearchProjects\CCI_HRLC\Phase1\CINECA_processing_and_data\CCI_production\v2\Africa_static_2019")
# Siberia
CCI_DIR = Path(r"S:\InPolimi\ResearchProjects\CCI_HRLC\Phase1\CINECA_processing_and_data\CCI_production\v2\Siberia_static_2019_v2")
# Mac
#RESULT_BASE_DIR = Path(r"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/MOLCX_processing")
# Africa
#UTM_DIR = RESULT_BASE_DIR / "Cycle1_processing" / "MOLCA" / "Africa_2019_UTM"/"Results"/"Stats"
#UTM_DIR = RESULT_BASE_DIR / "Static_products_processing" / "MOLCA" / "Africa_2019_UTM"/"Tiffs"
# Siberia
UTM_DIR = RESULT_BASE_DIR / "Static_products_processing" / "MOLCA" / "Siberia_2019_UTM"/"Tiffs"

# Baseline
## Africa
#BASELINE_DIR = RESULT_BASE_DIR / "Cycle1_processing" / "MOLCA" / "Africa_2019" /"Results"/"Stats.paral.pro.all.ph1.v2.grass840.molca_v2.compressed"
#BASELINE_DIR = RESULT_BASE_DIR / "Static_products_processing" / "MOLCA" / "Africa_2019"/"Tiffs"
## Siberia
BASELINE_DIR = RESULT_BASE_DIR / "Static_products_processing" / "MOLCA" / "Siberia_2019"/"Tiffs"

def test_utm_meta():
    """
    All exported raster files should be:
    1. Resolution: approx 10 meters
    2. CRS: Projected UTM system
    """
    # 1. Collect files
    utm_tifs = list(ele for ele in UTM_DIR.glob(f"*.tif") if not ele.name.startswith("_") and not ele.name.startswith(".") and not ele.name.endswith("_diff.tif"))
    
    if not utm_tifs:
        pytest.skip(f"No tif files found in {UTM_DIR}")

    failures = []
    print(f"\nVerifying metadata for {len(utm_tifs)} files...")

    for tif_path in utm_tifs:
        try:
            with rasterio.open(tif_path) as src:
                # === Check 1: Resolution ===
                # src.res returns (x_res, y_res)
                res_x, res_y = src.res
                
                # Use 1e-3 (0.001) as epislon for float comparison
                if abs(res_x - 10.0) > 1e-3 or abs(res_y - 10.0) > 1e-3:
                    failures.append(f"[{tif_path.name}] Invalid Resolution: ({res_x:.4f}, {res_y:.4f}). Expected (10.0, 10.0)")

                # === Check 2: CRS ===
                # 2.1 Must be projected
                if not src.crs.is_projected:
                    failures.append(f"[{tif_path.name}] CRS not projected: {src.crs}")
                    continue

                # 2.2 Check if it is UTM
                is_utm = False
                # try to get crs from dict
                crs_dict = src.crs.to_dict()
                if crs_dict.get('proj') == 'utm': is_utm = True
                elif "UTM" in src.crs.to_string().upper(): is_utm = True
                elif "UTM ZONE" in src.crs.to_wkt().upper(): is_utm = True
                
                if not is_utm:
                    failures.append(f"[{tif_path.name}] Invalid Projection. Expected 'UTM'. (Full CRS: {src.crs})")
                
                # 2.3  check if the unit is meter
                units = src.crs.linear_units
                if 'metre' not in units.lower() and 'meter' not in units.lower():
                     failures.append(f"[{tif_path.name}] Invalid Units: '{units}'. Expected 'metre'.")

        except Exception as e:
            failures.append(f"[{tif_path.name}] Critical Error reading file: {str(e)}")

    # === Final Report ===
    if failures:
        failure_msg = "\n".join(failures)
        pytest.fail(f"Metadata check failed for {len(failures)} files:\n{failure_msg}")
    
    print("SUCCESS: All files are 10m resolution and UTM projection.")

def test_molca_cci_meta_aligned():
    # 1. Collect molca
    utm_tifs = list(ele for ele in UTM_DIR.glob(f"MOLCA_*.tif") if not ele.name.endswith("_diff.tif"))
    
    if not utm_tifs:
        pytest.skip(f"No tif files found in {UTM_DIR}")

    failures, skips = [], []
    print(f"\nVerifying metadata for {len(utm_tifs)} files with CCI HRLC referenced...")

    for tif_path in utm_tifs:
        try:
            # find corresponding cci hrlc
            tid = tif_path.stem.split("_")[1]
            cci_tifs = list(ele for ele in CCI_DIR.glob(f"ESACCI*{tid}*.tif") if not ele.name.endswith("_diff.tif"))
            if len(cci_tifs) != 1:
                #failures.append(f"[{tif_path.name}] Cannot find corresponding cci hrlc ({cci_tifs})")
                skips.append(tid)
                continue
            cci_path = cci_tifs[0]
            with rasterio.open(tif_path) as molca_src, rasterio.open(cci_path) as cci_src:
                # === Check 1: CRS ===
                assert cci_src.crs == molca_src.crs, f"CRS mismatch! Ref: {cci_src.crs}, Gen: {molca_src.crs}"
                
                # === Check 2: Dimensions (Width/Height) ===
                assert cci_src.width == molca_src.width, f"Width mismatch! Ref: {cci_src.width}, Gen: {molca_src.width} (Did snapping fail?)"
                assert cci_src.height == molca_src.height, f"Height mismatch! Ref: {cci_src.height}, Gen: {molca_src.height}"
                
                # === Check 3: Transform (Origin & Pixel Size) ===
                ref_transform = cci_src.transform
                gen_transform = molca_src.transform
                assert ref_transform.c == pytest.approx(gen_transform.c, abs=0.001), f"Origin X (Left) mismatch! Ref: {ref_transform.c}, Gen: {gen_transform.c}"    
                assert ref_transform.f == pytest.approx(gen_transform.f, abs=0.001), f"Origin Y (Top) mismatch! Ref: {ref_transform.f}, Gen: {gen_transform.f}"
                
                assert ref_transform.a == pytest.approx(10.0), "Pixel width should be 10.0"
                assert ref_transform.e == pytest.approx(-10.0), "Pixel height should be -10.0"
                
                # === Check 4: Bounds (Extent) ===
                assert cci_src.bounds == pytest.approx(molca_src.bounds, abs=0.001), f"Bounds mismatch!\nRef: {cci_src.bounds}\nGen: {molca_src.bounds}"

        except Exception as e:
            failures.append(f"[{tif_path.name}] Critical Error reading file: {str(e)}")

    # === Final Report ===
    if failures:
        failure_msg = "\n".join(failures)
        pytest.fail(f"Metadata check w.r.t. CCI HRLC failed for {len(failures)} files:\n{failure_msg}")
    if skips:
        skip_msg = ", ".join(skips)
        print(f"SKIPPED: Metadata check w.r.t. CCI HRLC skipped for {len(skips)} files, tids:\n{skip_msg}")

    print(f"SUCCESS: {len(utm_tifs)-len(skips)-len(failures)} MOLCA files are aligned to CCI HRLC in terms of meta.")

def _output_raster_diff(base_raster_path, new_raster_path, output_diff):
    with rasterio.open(base_raster_path) as src_base, rasterio.open(new_raster_path) as src_new:
        base_data = src_base.read(1)
        
        # Reproject new raster to base raster
        reprojected_new = np.zeros(base_data.shape, dtype=base_data.dtype)
        reproject(
            source=rasterio.band(src_new, 1),
            destination=reprojected_new,
            src_transform=src_new.transform,
            src_crs=src_new.crs,
            dst_transform=src_base.transform,
            dst_crs=src_base.crs,
            resampling=Resampling.nearest
        )
        
        # compute diff (0=equal, 1=diff)
        valid_mask = (base_data != src_base.nodata) & (reprojected_new != src_new.nodata)
        diff = np.zeros_like(base_data, dtype=np.uint8)
        diff[valid_mask] = (base_data[valid_mask] != reprojected_new[valid_mask]).astype(np.uint8)
        
        # save diff
        profile = src_base.profile.copy()
        profile.update(dtype=rasterio.uint8, count=1, nodata=255)
        with rasterio.open(output_diff, 'w', **profile) as dst:
            dst.write(diff, 1)

    print(f"Raster for diff has already been saved to {output_diff}. Please inspect it.")

def test_compare_baseline_vs_utm():
    """
    Compare test for UTM version: Validate consistency of UTM output against WGS84 baseline
    Refactored to run ALL tiles even if some fail.
    """
    # 1. Find all tiles to compare
    utm_tifs = list(ele.name for ele in UTM_DIR.glob(f"*.tif") if not ele.name.startswith("_") and not ele.name.startswith(".") and not ele.name.endswith("_diff.tif"))
    baseline_tifs = list(ele.name for ele in BASELINE_DIR.glob(f"*.tif") if not ele.name.startswith("_") and not ele.name.startswith(".") and not ele.name.endswith("_diff.tif"))
    # obtain a list of tifs which exist in both dirs
    common_tiles = set(utm_tifs) & set(baseline_tifs)
    if not common_tiles:
        pytest.skip("No common tiles found between UTM and WGS84 results.")
    # print diff
    diff_tiles = (set(utm_tifs) - set(baseline_tifs)) & (set(baseline_tifs) - set(utm_tifs))
    if diff_tiles:
        print("Tile difference:", diff_tiles)

    failures = [] # to record any tiles that fail the tests
    # 2. Compare each tile
    print(f"\nStarting comparison for {len(common_tiles)} tiles...")
    for tif_name in common_tiles:
        try:
            baseline_tif = BASELINE_DIR / tif_name
            utm_tif = UTM_DIR / tif_name
            if not baseline_tif.exists() or not utm_tif.exists():
                failures.append(f"[{tif_name}] Skipped: Files missing")
                continue

            with rasterio.open(baseline_tif) as src_baseline, rasterio.open(utm_tif) as src_utm:
                # read data (assuming single-band classified data)
                d_baseline = src_baseline.read(1)
                d_utm = src_utm.read(1)
                nodata_baseline = src_baseline.nodata
                nodata_utm = src_utm.nodata

                # Check 1: Nodata values
                if nodata_baseline != nodata_utm:
                    failures.append(f"[{tif_name}] Nodata mismatch: Base={nodata_baseline}, UTM={nodata_utm}")
                    continue
            
                # 2.1 compare the classified maps by checking the distribution of classes (Histogram Match)
                # calculate valid pixels (non-nodata)
                valid_baseline = d_baseline[d_baseline != nodata_baseline]
                valid_utm = d_utm[d_utm != nodata_utm]
                if valid_baseline.size == 0 or valid_utm.size == 0:
                     if valid_baseline.size != valid_utm.size:
                         failures.append(f"[{tif_name}] Empty data mismatch")
                     continue
                
                # Check 2: Class Ratios
                unique_baseline, counts_baseline = np.unique(valid_baseline, return_counts=True)
                ratio_baseline = counts_baseline / counts_baseline.sum()
                unique_utm, counts_utm = np.unique(valid_utm, return_counts=True)
                ratio_utm = counts_utm / counts_utm.sum()

                print(f"\n{'Class':<10} | {'Baseline Ratio':<15} | {'UTM Ratio':<15} | {'Diff':<10} | {'Tolerance':<10}")
                print("-" * 75)
                
                require_output_diff = False
                for val in unique_utm:
                    if val in unique_baseline:
                        idx_baseline = np.where(unique_baseline == val)[0][0]
                        idx_utm = np.where(unique_utm == val)[0][0]

                        r_baseline = ratio_baseline[idx_baseline]
                        r_utm = ratio_utm[idx_utm]
                        diff = abs(r_baseline - r_utm)
                        tolerance = RATIO_DIFF_TOLERANCE
                        print(f"{val:<10} | {r_baseline:.4f}          | {r_utm:.4f}          | {diff:.4%}    | {tolerance:.2%}")
                        if diff >= tolerance:
                            require_output_diff = True
                            failures.append(f"[{tif_name}] Class {val} ratio diff too high: {diff:.2%}")

                # 2.2 spatial comparison: calculate the percentage of matching pixels
                # we need to reproject utm to baseline CRS for pixel-wise comparison
                reprojected_utm = np.zeros(d_baseline.shape, dtype=d_baseline.dtype)
                print(f"[{tif_name}] Reprojecting UTM to match WGS84 grid (using Nearest Neighbor)...")
                reproject(
                    source=rasterio.band(src_utm, 1),
                    destination=reprojected_utm,
                    src_transform=src_utm.transform,
                    src_crs=src_utm.crs,
                    dst_transform=src_baseline.transform,
                    dst_crs=src_baseline.crs,
                    resampling=Resampling.nearest
                )
                # only compare valid pixels
                valid_mask = (d_baseline != nodata_baseline) & (reprojected_utm != nodata_utm)
                total_valid_pixels = np.sum(valid_mask)
                if total_valid_pixels > 0:
                    # calculate counts of unmached pixels
                    diff_count = np.sum(d_baseline[valid_mask] != reprojected_utm[valid_mask])
                    # calculate percentage of agreement
                    agreement_ratio = 1.0 - (diff_count / total_valid_pixels)
                    print(f"Tile {tif_name} Spatial Agreement: {agreement_ratio:.2%}")
                    # Check 3: Spatial Agreement
                    if agreement_ratio <= AGREEMENT_THRESHOLD:
                        require_output_diff = True
                        failures.append(f"[{tif_name}] Spatial agreement failed: {agreement_ratio:.2%} < {AGREEMENT_THRESHOLD:.0%}")
                else:
                    failures.append(f"[{tif_name}] No valid overlapping pixels found")

                if require_output_diff:
                    _output_raster_diff(baseline_tif, utm_tif, str(utm_tif).replace(".tif", "_diff.tif"))
                    
        except Exception as e:
            failures.append(f"[{tif_name}] CRITICAL ERROR: {str(e)}")
            
    if failures:
        error_report = "\n".join(failures)
        pytest.fail(f"Comparison failed for {len(failures)} tiles/checks:\n{error_report}")
    
    print(f"\nSUCCESS: All matched tiles passed validation.")