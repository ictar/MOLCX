import os
import re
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
log_filename = f"batch_compare_molcopa_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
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
# os.getenv returns a string: "False" would be truthy, so parse it explicitly
IS_BENCHMARKING = os.getenv("IS_BENCHMARKING", "").strip().lower() in ("1", "true", "yes")

# CCI HRLC product folder and the layout of one region/year below it. Placeholders: {products}, {res} (HRLC10 /
# HRLC30), {area} (A01_Africa, A02_Amazonia, A03_Siberia) and {year}. Default: the cycle 1 layout; cycle 2 static, e.g.
#   CCI_PRODUCTS_DIR=.../CCI_products/products_ph2_cycle2_v1 CCI_DIR_TEMPLATE='{products}/{area}/static/v2.1/geotiff/{res}/tiles/{year}'
CCI_PRODUCTS_BASE = Path(os.getenv("CCI_PRODUCTS_DIR", str(CCI_DATA_DIR / "products_ph2_cycle1_v1")))
CCI_DIR_TEMPLATE = os.getenv("CCI_DIR_TEMPLATE", "{products}/{res}/{area}/{year}")


def cci_dir(res, area, year):
    return Path(CCI_DIR_TEMPLATE.format(products=CCI_PRODUCTS_BASE, res=res, area=area, year=year))

# Folder that holds Historic_ / Static_ / Cycle1_processing (on CINECA there is no MOLCX_processing level)
PROCESSING_ROOT = Path(os.getenv("MOLCX_PROCESSING_ROOT", str(MOLCA_DATA_DIR / "MOLCX_processing")))

MOLCA_HISTORIC_BASE = PROCESSING_ROOT / "Historic_products_processing" / "MOLCOPA"
MOLCA_STATIC_BASE = PROCESSING_ROOT / "Static_products_processing" / "MOLCOPA"

MOLCA_CYCLE1_BASE = PROCESSING_ROOT / "Cycle1_processing" / "MOLCOPA"
if IS_BENCHMARKING:
    MOLCA_HISTORIC_BASE = MOLCA_CYCLE1_BASE
    MOLCA_STATIC_BASE = MOLCA_CYCLE1_BASE


legend_path = Path(os.getenv("LEGEND_CSV", str(MOLCA_DATA_DIR / "MOLCA_legend.csv")))
cci_hrlc_reclassify_rule_path = Path(os.getenv("CCI_RECLASS_RULE", str(CCI_DATA_DIR / "reclassify_rules" / "CCI_phase2_to_molca.csv")))

# Global settings
cci_hrlc_nodata = 0
cci_hrlc_file_pattern = "ESACCI-HRLC-L4-MAP-*{tid}*.tif"
STRATEGIES = [
    "N", "N-1",
    "Majority_3_0", "Majority_3_05", "Majority_3_067", "Majority_3_07", "Majority_3_08", "Majority_3_09",
    "MixOAMajor_3_067",
]
MOLCX_FILE_PATTERN = "MOLCOPA_{{tid}}_label_{strategy}.tif"
# Sub-folder of <Region>_<Year>_UTM/Comparison/ for the outputs: benchmark_tiles for the benchmarking on the
# benchmark tiles, another name (e.g. cci_ph2_cycle2) for other comparisons, so they never mix
COMPARISON_SET = os.getenv("COMPARISON_SET", "benchmark_tiles")
DEFAULT_SKIP_YEARS = [1990, 1995, 2000, 2005, 2010, 2015, 2024]  # override with --skip-years (empty = all years)
DEFAULT_SKIP_REGIONS = ['Amazon', 'Siberia']  # Example of regions to skip, can be overridden with --skip-regions

# Number of MOLCOPA variants to compare concurrently. Each one shells out to a separate
# comparator.py subprocess, so this is bound by disk I/O and CPU cores, not just count of variants.
MAX_WORKERS = int(os.getenv("MOLCOPA_COMPARE_WORKERS", "1"))

# --- Data Structure ---
infos = {
    'Amazon': {
        'tids': '24KUE 22KCB 18MYS 19LEL 20KPF 20KQF 20LRP 20MQB 20MRB 20NQG 20NQJ 21KWB 21LTJ 21LZE 21MWV 22LBK 22LGJ 22MCT 22MHB 22MHT 22NEG 23KPQ 23LNE 23LRF 23MKN 23MKS 23MLU 24MVV'.split(),
        'dir_info': {
            1990: {'cci': cci_dir("HRLC30", "A02_Amazonia", 1990), 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_1990_UTM"},
            1995: {'cci': cci_dir("HRLC30", "A02_Amazonia", 1995), 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_1995_UTM"},
            2000: {'cci': cci_dir("HRLC30", "A02_Amazonia", 2000), 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_2000_UTM"},
            2005: {'cci': cci_dir("HRLC30", "A02_Amazonia", 2005), 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_2005_UTM"},
            2010: {'cci': cci_dir("HRLC30", "A02_Amazonia", 2010), 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_2010_UTM"},
            2015: {'cci': cci_dir("HRLC30", "A02_Amazonia", 2015), 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_2015_UTM"},
            2024: {'cci': cci_dir("HRLC30", "A02_Amazonia", 2024), 'molca': MOLCA_HISTORIC_BASE / "Amazon_Extension_2024_UTM"},
            2019: {'cci': cci_dir("HRLC10", "A02_Amazonia", 2019),      'molca': MOLCA_STATIC_BASE / "Amazon_Extension_2019_UTM"},
        }
    },
    'Siberia': {
        'tids': '42VXN 42WWD 42WXS 42WXU 42WXT 41WPR 45WVR 45WVS 44WPA 44VNN 44VNQ 43VCH 45XVB'.split(),
        'dir_info': {
            2000: {'cci': cci_dir("HRLC30", "A03_Siberia", 2000), 'molca': MOLCA_HISTORIC_BASE / "Siberia_2000_UTM"},
            2010: {'cci': cci_dir("HRLC30", "A03_Siberia", 2010), 'molca': MOLCA_HISTORIC_BASE / "Siberia_2010_UTM"},
            2015: {'cci': cci_dir("HRLC30", "A03_Siberia", 2015), 'molca': MOLCA_HISTORIC_BASE / "Siberia_2015_UTM"},
            2024: {'cci': cci_dir("HRLC30", "A03_Siberia", 2024), 'molca': MOLCA_HISTORIC_BASE / "Siberia_2024_UTM"},
            2019: {'cci': cci_dir("HRLC10", "A03_Siberia", 2019),    'molca': MOLCA_STATIC_BASE / "Siberia_2019_UTM"},
        }
    },
    'Africa': {
        'tids': '35PRS 36NXP 36NYP 36NZL 36PTQ 36PVB 37PES 37PGN 37PHL'.split(),
        'dir_info': {
            2000: {'cci': cci_dir("HRLC30", "A01_Africa", 2000), 'molca': MOLCA_HISTORIC_BASE / "Africa_2000_UTM"},
            2010: {'cci': cci_dir("HRLC30", "A01_Africa", 2010), 'molca': MOLCA_HISTORIC_BASE / "Africa_2010_UTM"},
            2015: {'cci': cci_dir("HRLC30", "A01_Africa", 2015), 'molca': MOLCA_HISTORIC_BASE / "Africa_2015_UTM"},
            2024: {'cci': cci_dir("HRLC30", "A01_Africa", 2024), 'molca': MOLCA_HISTORIC_BASE / "Africa_2024_UTM"},
            2019: {'cci': cci_dir("HRLC10", "A01_Africa", 2019),      'molca': MOLCA_STATIC_BASE / "Africa_2019_UTM"},
        }
    }
}

def cci_tile_ids(tids, cci_dir):
    """Tiles of `tids` with a CCI HRLC raster anywhere below cci_dir (cycle 1: one folder per tile; cycle 2: tiles/<year>/...)."""
    if not cci_dir.is_dir():
        return set()
    return {t for t in tids if any(f for f in cci_dir.rglob(cci_hrlc_file_pattern.format(tid=t)) if not f.name.startswith(('.', '_')))}


def raster_tile_ids(raster_dir, file_pattern):
    """Tile ids of the rasters in raster_dir named like file_pattern (with {tid})."""
    if not raster_dir.is_dir():
        return set()
    head, tail = file_pattern.split("{tid}")
    regex = re.compile("^" + re.escape(head) + r"([0-9]{2}[A-Z]{3})" + re.escape(tail) + "$")
    return {m.group(1) for f in raster_dir.glob(file_pattern.format(tid="*")) if (m := regex.match(f.name))}


# Resume: comparator.py writes <out_dir>/<TID>.done as the last action of a fully compared tile. Tiles with the
# marker are skipped, unless --overwrite (every tile is recomputed).
OVERWRITE = False


def done_tile_ids(out_dir, tids):
    """Tiles of tids already fully compared in out_dir (they have the <TID>.done marker)."""
    return [t for t in tids if (Path(out_dir) / f"{t}.done").exists()]


def log_tile_report(out_dir, prefix):
    """Logs the tiles comparator.py did not compare in its last run, kept apart: missing inputs vs errors."""
    for name, kind, log in (("ignored_tids.txt", "ignored (missing inputs)", logger.warning),
                            ("failed_tids.txt", "failed (errors)", logger.error)):
        f = Path(out_dir) / name
        rows = [l for l in f.read_text().splitlines()[2:] if l.strip()] if f.exists() else []
        if rows:
            log(f"{prefix} {len(rows)} tiles {kind}: " + "; ".join(r.replace(chr(9), ': ') for r in rows))


def split_done(out_dir, tids, prefix):
    """(tiles to compare, number already done); logs the split."""
    done = [] if OVERWRITE else done_tile_ids(out_dir, tids)
    todo = [t for t in tids if t not in done]
    logger.info(f"{prefix} {len(done)} tiles already done, {len(todo)} to compare"
                + (" (--overwrite: all recomputed)" if OVERWRITE else ""))
    return todo, len(done)


def run_one_variant(working_dir, comparator_script, aoi, year, cci_dir, molca_dir, cur_tids, molcx_file_pattern):
    logger.info(f"  --> [{aoi} {year}] Using MOLCX file pattern: {molcx_file_pattern}")

    try:
        molcx_label_type = molcx_file_pattern.split("_label_")[-1].replace(".tif", "")
        out_dir = molca_dir / "Comparison" / COMPARISON_SET / f"compare_molcx_{molcx_label_type}_esa_cci_ph2"
        prefix = f"  --> [{aoi} {year} {molcx_label_type}]"
        cur_tids, n_done = split_done(out_dir, list(cur_tids), prefix)
        if not cur_tids:
            logger.info(f"{prefix} all {n_done} tiles already compared, nothing to do")
            return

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
        try:
            sp.run(cmd, check=True, cwd=working_dir, stderr=sp.PIPE, text=True)
            logger.info(f"{prefix} Successfully completed variant {molcx_label_type}")
        finally:
            log_tile_report(out_dir, prefix)

    except sp.CalledProcessError as e:
        logger.error(f"  --> [{aoi} {year}] Subprocess failed for variant {molcx_file_pattern} with return code {e.returncode} and error message: {e.stderr}")
    except Exception as e:
        logger.error(f"  --> [{aoi} {year}] Unexpected error for variant {molcx_file_pattern}: {e}")

def main(skip_regions=DEFAULT_SKIP_REGIONS, skip_years=DEFAULT_SKIP_YEARS, strategies=STRATEGIES, all_tiles=False):
    # Base directory for the script (3 levels up from current file)
    working_dir = Path(__file__).resolve().parent.parent.parent
    comparator_script = working_dir / "comparator.py"

    if not comparator_script.exists():
        logger.error(f"Comparator script not found at: {comparator_script}")
        return
    molcx_file_patterns = [MOLCX_FILE_PATTERN.format(strategy=s) for s in strategies]
    logger.info(f"MOLCOPA source: {'Cycle1_processing (benchmarking)' if IS_BENCHMARKING else 'Historic / Static products'}; "
                f"strategies: {list(strategies)}; skipped years: {sorted(skip_years)}")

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

            # benchmark tiles with a CCI HRLC raster anywhere below cci_dir (cycle 1: one folder per tile;
            # cycle 2: tiles/<year>/...). Shared across all MOLCOPA variants for this (aoi, year), so done once.
            if all_tiles:  # every tile with a raster of one of the strategies (and a CCI raster, checked below)
                tids = sorted(set().union(*[raster_tile_ids(molca_dir / "Tiffs", p) for p in molcx_file_patterns]))
            cur_tids = cci_tile_ids(tids, cci_dir)
            if set(tids) - cur_tids:
                logger.warning(f"  --> [{aoi} {year}] no CCI HRLC tile for {sorted(set(tids) - cur_tids)}")
            if not cur_tids:
                logger.error(f"  --> [{aoi} {year}] no tile to compare (CCI dir: {cci_dir})")
                continue
            logger.info(f"  --> Comparing {len(cur_tids)} tiles: CCI {cci_dir} vs MOLCOPA {molca_dir}")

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
    parser.add_argument(
        "--skip-years", nargs="*", type=int, default=DEFAULT_SKIP_YEARS, metavar="YEAR",
        help=f"Years to skip; pass the flag with no value to run every year. Default: {DEFAULT_SKIP_YEARS}"
    )
    parser.add_argument("--overwrite", action="store_true",
                        help="Recompute every tile; by default the tiles with <TID>.done in the output folder are skipped (resume).")
    parser.add_argument(
        "--all-tiles", action="store_true",
        help="Compare every tile with both a MOLCOPA and a CCI raster, not only the benchmark tiles."
    )
    parser.add_argument(
        "--strategies", nargs="+", default=STRATEGIES, choices=STRATEGIES, metavar="STRATEGY",
        help=f"MOLCOPA strategies to compare. Choices / default: {STRATEGIES}"
    )
    args = parser.parse_args()

    unknown_regions = set(args.skip_regions) - set(infos.keys())
    if unknown_regions:
        logger.warning(f"--skip-regions contains unknown region(s) {sorted(unknown_regions)}; known regions are {list(infos.keys())}")

    OVERWRITE = args.overwrite
    main(skip_regions=args.skip_regions, skip_years=args.skip_years, strategies=args.strategies, all_tiles=args.all_tiles)
