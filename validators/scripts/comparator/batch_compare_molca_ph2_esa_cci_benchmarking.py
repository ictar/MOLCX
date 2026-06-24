import os
import subprocess as sp
import sys
import logging
from pathlib import Path
from datetime import datetime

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
CCI_DATA_DIR = Path(os.getenv("CCI_DATA_DIR", r"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions/CCI_products"))
MOLCA_DATA_DIR = Path(os.getenv("MOLCA_DATA_DIR", r"/Volumes/CCI HRLC/CCI_HRLC/Phase2/Processing_and_data_descriptions"))
IS_BENCHMARKING = os.getenv("IS_BENCHMARKING", False)

CCI_PRODUCTS_BASE = CCI_DATA_DIR / "products_ph2_cycle1_v1"

MOLCA_HISTORIC_BASE = MOLCA_DATA_DIR / "MOLCX_processing" / "Historic_products_processing" / "MOLCA"
MOLCA_STATIC_BASE = MOLCA_DATA_DIR / "MOLCX_processing" / "Static_products_processing" / "MOLCA"

MOLCA_CYCLE1_BASE = MOLCA_DATA_DIR / "MOLCX_processing" / "Cycle1_processing" / "MOLCA"
if IS_BENCHMARKING:
    MOLCA_HISTORIC_BASE = MOLCA_CYCLE1_BASE
    MOLCA_STATIC_BASE = MOLCA_CYCLE1_BASE


legend_path = MOLCA_DATA_DIR / "MOLCA_legend.csv"
cci_hrlc_reclassify_rule_path = CCI_DATA_DIR / "reclassify_rules" / "CCI_phase2_to_molca.csv"

# Global settings
cci_hrlc_nodata = 0
cci_hrlc_file_pattern = "ESACCI-HRLC-L4-MAP-*{tid}*.tif"
skip_years = []
skip_regions = []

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

def main():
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
            
            try:
                cci_dir = paths['cci']
                molca_dir = paths['molca']
                out_dir = molca_dir / "Comparison/benchmark_tiles/compare_molca_esa_cci_ph2"

                # search the tids in the cci directory to check if they exist before running the subprocess
                cur_tids = set(tids.copy())
                for td in cci_dir.iterdir():
                    if td.is_dir(): cur_tids.add(td.name.strip())
                
                logger.info(f"  --> Found {len(cur_tids)} tiles in CCI directory {cci_dir} and the molca directory is {molca_dir}. Aligned with input tids? {cur_tids == set(tids)}")
                # Construct command
                cmd = [
                    sys.executable, str(comparator_script),
                    '--compare_molca_esa_cci',
                    '--tids'
                ] + list(cur_tids) + [
                    '--compared_raster_dir', str(cci_dir),
                    '--molca_ph2_raster_dir', str(molca_dir/"Tiffs"),
                    '--legend', str(legend_path),
                    '--out', str(out_dir),
                    '--compared_raster_nodata', str(cci_hrlc_nodata),
                    '--compared_raster_recrule', str(cci_hrlc_reclassify_rule_path),
                    '--compared_raster_file_pattern', cci_hrlc_file_pattern
                ]

                # Run subprocess
                sp.run(cmd, check=True, cwd=working_dir)
                logger.info(f"  --> Successfully completed {aoi} {year}")

            except sp.CalledProcessError as e:
                logger.error(f"  --> Subprocess failed for {aoi} in {year} with return code {e.returncode}")
            except Exception as e:
                logger.error(f"  --> Unexpected error for {aoi} in {year}: {e}")

if __name__ == "__main__":
    main()
