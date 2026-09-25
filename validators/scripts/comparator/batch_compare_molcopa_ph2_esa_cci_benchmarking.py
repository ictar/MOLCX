import os
import argparse
import subprocess as sp
import sys
import logging
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

# --- Log Configuration ---
# Use timestamped filenames to avoid overwriting previous runs
log_dir = Path(__file__).resolve().parent / "logs"
log_dir.mkdir(exist_ok=True) # Automatically create the log directory
log_filename = f"batch_compare_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
log_path = log_dir / log_filename
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_path, encoding='utf-8'),
        logging.StreamHandler(sys.stdout),
    ]
)
logger = logging.getLogger(__name__)

# --- Configuration & Paths ---
# Use environment variables or local defaults for base paths to improve portability
CCI_DATA_DIR = Path(os.getenv("CCI_DATA_DIR", r"D:/CCI_HRLC/Phase2/Processing_and_data_descriptions/CCI_products"))
MOLCA_DATA_DIR = Path(os.getenv("MOLCA_DATA_DIR", r"D:/CCI_HRLC/Phase2/Processing_and_data_descriptions"))
IS_BENCHMARKING = os.getenv("IS_BENCHMARKING", False)

CCI_PRODUCTS_BASE = CCI_DATA_DIR / "products_ph2_cycle1_v1"

MOLCA_HISTORIC_BASE = MOLCA_DATA_DIR / "MOLCX_processing" / "Historic_products_processing" / "MOLCOPA"
MOLCA_STATIC_BASE = MOLCA_DATA_DIR / "MOLCX_processing" / "Static_products_processing" / "MOLCOPA"

MOLCA_CYCLE1_BASE = MOLCA_DATA_DIR / "MOLCX_processing" / "Cycle1_processing" / "MOLCOPA"
if IS_BENCHMARKING:
    MOLCA_HISTORIC_BASE = MOLCA_CYCLE1_BASE
    MOLCA_STATIC_BASE = MOLCA_CYCLE1_BASE


legend_path = MOLCA_DATA_DIR / "MOLCA_legend.csv"
cci_hrlc_reclassify_rule_path = CCI_DATA_DIR / "reclassify_rules" / "CCI_phase2_to_molca.csv"

# Global settings
cci_hrlc_nodata = 0
cci_hrlc_file_pattern = "ESACCI-HRLC-L4-MAP-*{tid}*.tif"
molcx_file_patterns = [
    "MOLCOPA_{tid}_label_N.tif", 
    "MOLCOPA_{tid}_label_N-1.tif", 
    "MOLCOPA_{tid}_label_Majority_3_0.tif", "MOLCOPA_{tid}_label_Majority_3_05.tif","MOLCOPA_{tid}_label_Majority_3_067.tif", "MOLCOPA_{tid}_label_Majority_3_07.tif", "MOLCOPA_{tid}_label_Majority_3_08.tif", "MOLCOPA_{tid}_label_Majority_3_09.tif",
    "MOLCOPA_{tid}_label_MixOAMajor_3_067.tif"
]
skip_years = [1990, 1995, 2000, 2005, 2010, 2015, 2024]
DEFAULT_SKIP_REGIONS = ['Amazon', 'Siberia']  # Example of regions to skip, can be overridden with --skip-regions

# Number of MOLCOPA variants to compare concurrently. Each one shells out to a separate
# comparator.py subprocess, so this is bound by disk I/O and CPU cores, not just count of variants.
MAX_WORKERS = int(os.getenv("MOLCOPA_COMPARE_WORKERS", "1"))

# --- Data Structure ---
infos = {
    'Amazon': {
        'tids': '24KUE 22KCB 18MYS 19LEL 20KPF 20KQF 20LRP 20MQB 20MRB 20NQG 20NQJ 21KWB 21LTJ 21LZE 21MWV 22LBK 22LGJ 22MCT 22MHB 22MHT 22NEG 23KPQ 23LNE 23LRF 23MKN 23MKS 23MLU 24MVV'.split(),
        'dir_info': {
            1990: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A02_Amazonia/1990", 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_1990_UTM"},
            1995: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A02_Amazonia/1995", 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_1995_UTM"},
            2000: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A02_Amazonia/2000", 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_2000_UTM"},
            2005: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A02_Amazonia/2005", 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_2005_UTM"},
            2010: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A02_Amazonia/2010", 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_2010_UTM"},
            2015: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A02_Amazonia/2015", 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_2015_UTM"},
            2024: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A02_Amazonia/2024", 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_2024_UTM"},
            2019: {'cci': CCI_PRODUCTS_BASE / "HRLC10/A02_Amazonia/2019",      'molca': MOLCA_STATIC_BASE / "Amazon_Extension_2019_UTM"},
        }
    },
    'Siberia': {
        'tids': '42VXN 42WWD 42WXS 42WXU 42WXT 41WPR 45WVR 45WVS 44WPA 44VNN 44VNQ 43VCH 45XVB'.split(),
        'dir_info': {
            2000: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A03_Siberia/2000", 'molca': MOLCA_HISTORIC_BASE / "Siberia_2000_UTM"},
            2010: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A03_Siberia/2010", 'molca': MOLCA_HISTORIC_BASE / "Siberia_2010_UTM"},
            2015: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A03_Siberia/2015", 'molca': MOLCA_HISTORIC_BASE / "Siberia_2015_UTM"},
            2024: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A03_Siberia/2024", 'molca': MOLCA_HISTORIC_BASE / "Siberia_2024_UTM"},
            2019: {'cci': CCI_PRODUCTS_BASE / "HRLC10/A03_Siberia/2019",    'molca': MOLCA_STATIC_BASE / "Siberia_2019_UTM"},
        }
    },
    'Africa': {
        'tids': '35PRS 36NXP 36NYP 36NZL 36PTQ 36PVB 37PES 37PGN 37PHL'.split(),
        'dir_info': {
            2000: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A01_Africa/2000", 'molca': MOLCA_HISTORIC_BASE / "Africa_2000_UTM"},
            2010: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A01_Africa/2010", 'molca': MOLCA_HISTORIC_BASE / "Africa_2010_UTM"},
            2015: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A01_Africa/2015", 'molca': MOLCA_HISTORIC_BASE / "Africa_2015_UTM"},
            2024: {'cci': CCI_PRODUCTS_BASE / "HRLC30/A01_Africa/2024", 'molca': MOLCA_HISTORIC_BASE / "Africa_2024_UTM"},
            2019: {'cci': CCI_PRODUCTS_BASE / "HRLC10/A01_Africa/2019",      'molca': MOLCA_STATIC_BASE / "Africa_2019_UTM"},
        }
    }
}

def run_one_variant(working_dir, comparator_script, aoi, year, cci_dir, molca_dir, cur_tids, molcx_file_pattern):
    logger.info(f"  --> [{aoi} {year}] Using MOLCX file pattern: {molcx_file_pattern}")

    try:
        molcx_label_type = molcx_file_pattern.split("_label_")[-1].replace(".tif", "")
        out_dir = molca_dir / f"Comparison/benchmark_tiles/compare_molcx_{molcx_label_type}_esa_cci_ph2"

        # Construct command
        cmd = [
            sys.executable, "-u",str(comparator_script),
            '--compare_molca_esa_cci',
            '--tids'
        ] + list(cur_tids) + [
            '--compared_raster_dir', str(cci_dir),
            '--molca_ph2_raster_dir', str(molca_dir/"Tiffs"),
            '--legend', str(legend_path),
            '--out', str(out_dir),
            '--compared_raster_nodata', str(cci_hrlc_nodata),
            '--compared_raster_recrule', str(cci_hrlc_reclassify_rule_path),
            '--compared_raster_file_pattern', cci_hrlc_file_pattern,
            '--molca_ph2_raster_file_pattern', molcx_file_pattern,
            '--molca_name', f"MOLCOPA_{molcx_label_type}",
        ]

        # Run subprocess. stdout stays inherited so progress prints are visible live;
        # stderr is captured so a failure's traceback can be logged below.
        sp.run(cmd, check=True, cwd=working_dir, stderr=sp.PIPE, text=True)
        logger.info(f"  --> [{aoi} {year}] Successfully completed variant {molcx_label_type}")

    except sp.CalledProcessError as e:
        logger.error(f"  --> [{aoi} {year}] Subprocess failed for variant {molcx_file_pattern} with return code {e.returncode} and error message: {e.stderr}")
    except Exception as e:
        logger.error(f"  --> [{aoi} {year}] Unexpected error for variant {molcx_file_pattern}: {e}")

def main(skip_regions=DEFAULT_SKIP_REGIONS):
    # Base directory for the script (3 levels up from current file)
    working_dir = Path(__file__).resolve().parent.parent.parent
    comparator_script = working_dir / "comparator.py"

    if not comparator_script.exists():
        logger.error(f"Comparator script not found at: {comparator_script}")
        return

    for aoi, ainfo in infos.items():
        if aoi in skip_regions:
            logger.info(f"Skipping region: {aoi}")
            continue
        tids = ainfo.get('tids', [])
        logger.info(f"Processing AOI: {aoi} (Tiles: {len(tids)})")

        for year, paths in ainfo['dir_info'].items():
            if year in skip_years:
                logger.info(f"  --> Skipping year {year}")
                continue

            logger.info(f"  --> Comparing for {aoi} in {year}...")

            cci_dir = paths['cci']
            molca_dir = paths['molca']

            # search the tids in the cci directory to check if they exist before running the subprocesses.
            # This is shared across all MOLCOPA variants for this (aoi, year), so it's only done once.
            cur_tids = set(tids.copy())
            for td in cci_dir.iterdir():
                if td.is_dir(): cur_tids.add(td.name.strip())

            logger.info(f"  --> Found {len(cur_tids)} tiles in CCI directory {cci_dir} and the molca directory is {molca_dir}. Aligned with input tids? {cur_tids == set(tids)}")

            # Run all MOLCOPA variants for this (aoi, year) concurrently, since each is an independent
            # subprocess reading/writing its own output dir.
            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                futures = [
                    executor.submit(run_one_variant, working_dir, comparator_script, aoi, year, cci_dir, molca_dir, cur_tids, molcx_file_pattern)
                    for molcx_file_pattern in molcx_file_patterns
                ]
                for future in as_completed(futures):
                    future.result()  # re-raise any unexpected exception not already caught in run_one_variant

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Batch compare MOLCOPA ph2 products against ESA CCI HRLC for benchmarking.")
    parser.add_argument(
        "--skip-regions", nargs="*", default=DEFAULT_SKIP_REGIONS, metavar="REGION",
        help=f"AOI region names to skip. Choices: {list(infos.keys())}. Default: {DEFAULT_SKIP_REGIONS}"
    )
    args = parser.parse_args()

    unknown_regions = set(args.skip_regions) - set(infos.keys())
    if unknown_regions:
        logger.warning(f"--skip-regions contains unknown region(s) {sorted(unknown_regions)}; known regions are {list(infos.keys())}")

    main(skip_regions=args.skip_regions)
