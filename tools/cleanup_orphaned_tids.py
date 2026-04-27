"""
Sentinel-2 Tile Data Cleanup & Index Sync Tool
==============================================

This tool is designed to synchronize satellite data directories and index files based on spatial 
filtering results (e.g., after running extract_gpkg_by_aoi.py with --within).

CORE FUNCTIONS:
1. Identify orphaned TIDs: Finds Tile IDs present in an old GPKG/Directory but missing in a new GPKG.
2. Data Migration: Moves orphaned TID folders from the data directory to a backup location.
3. Index Update: Automatically backups and removes orphaned TIDs from associated CSV/GPKG indices 
   (files ending in *exist.csv or *exist.gpkg).
4. Artifact Tracking: Scans 'Stats', 'Comparison', and 'Validation' directories for related files 
   and records their locations in JSON reports within the backup folder.

USAGE EXAMPLES:
---------------
1. Precise Cleanup (Comparing two GPKGs):
   python tools/cleanup_orphaned_tids.py \
       --new_gpkg path/to/africa_within.gpkg \
       --old_gpkg path/to/africa_intersects.gpkg \
       --data_dir path/to/Tiffs \
       --backup_dir path/to/Backup_20240420

2. Directory Scan Cleanup (Cleanup anything NOT in the new GPKG):
   python tools/cleanup_orphaned_tids.py \
       --new_gpkg path/to/africa_within.gpkg \
       --data_dir path/to/Tiffs \
       --backup_dir path/to/Backup

3. Execute Migration (Default is dry-run):
   python tools/cleanup_orphaned_tids.py ... --execute

Note: The script looks for TID matches within filenames/foldernames using flexible wildcards.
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

def track_secondary_files(directory, orphaned_tids, label, backup_dir):
    """
    Scans a directory once and identifies files belonging to orphaned TIDs.
    Saves the info to a JSON in the backup directory.
    """
    if not directory.exists():
        return None

    logger.info(f"Scanning {label} directory for orphaned files...")
    orphaned_set = set(orphaned_tids)
    found_infos = {tid: [] for tid in orphaned_tids}
    found_any = False

    # Efficient Scan: iterate through files and match TIDs
    for file_path in directory.rglob("*"):
        if file_path.is_file():
            filename = file_path.name
            for tid in orphaned_set:
                if tid in filename: # Flexible matching
                    found_infos[tid].append(str(file_path))
                    found_any = True

    if found_any:
        final_infos = {k: v for k, v in found_infos.items() if v}
        info_path = backup_dir / f"{label.lower()}_infos.json"
        with open(info_path, "w") as f:
            json.dump(final_infos, f, indent=2)
        logger.warning(f"Saved orphaned {label} file info to {info_path}")
        return final_infos
    else:
        logger.info(f"No {label} files found for orphaned TIDs.")
        return None

def cleanup_data(new_gpkg, data_dir_str, backup_dir_str, new_id_col='Name', old_gpkg=None, old_id_col=None, dry_run=True):
    """
    Identifies and moves data folders based on a new and optionally an old GPKG file.
    Also updates associated CSV/GPKG index files and tracks secondary artifacts.
    """
    data_dir = Path(data_dir_str)
    backup_dir = Path(backup_dir_str)

    if not new_gpkg or not os.path.exists(new_gpkg):
        logger.error(f"New GPKG file not found: {new_gpkg}")
        return

    if not data_dir.exists():
        logger.error(f"Data directory not found: {data_dir}")
        return

    logger.info(f"Reading valid TIDs from NEW GPKG: {new_gpkg}")
    new_gdf = gpd.read_file(new_gpkg)
    if new_id_col not in new_gdf.columns:
        logger.error(f"Column '{new_id_col}' not found in NEW GPKG.")
        return
    valid_tids = set(new_gdf[new_id_col].astype(str).unique())
    logger.info(f"Found {len(valid_tids)} valid TIDs in the new GPKG.")

    items_to_check = []
    if old_gpkg:
        if not os.path.exists(old_gpkg):
            logger.error(f"Old GPKG file not found: {old_gpkg}")
            return
        logger.info(f"Reading list of TIDs to evaluate from OLD GPKG: {old_gpkg}")
        old_id_col = old_id_col or new_id_col
        old_gdf = gpd.read_file(old_gpkg)
        if old_id_col not in old_gdf.columns:
            logger.error(f"Column '{old_id_col}' not found in OLD GPKG.")
            return
        old_tids = set(old_gdf[old_id_col].astype(str).unique())
        items_to_check = [tid for tid in old_tids if tid not in valid_tids]
        logger.info(f"Identified {len(items_to_check)} TIDs present in OLD but missing in NEW.")
    else:
        actual_items = [d.name for d in data_dir.iterdir() if d.is_dir() and not d.name.startswith('.')]
        items_to_check = [d for d in actual_items if d not in valid_tids]
        logger.info(f"Scanned data directory and found {len(items_to_check)} items not in the new GPKG list.")

    # Optimized search for existing folders
    all_data_folders = list(data_dir.rglob("*"))
    orphaned_tids_to_items = {tid: [] for tid in items_to_check}
    orphaned_found_count = 0
    
    for item in all_data_folders:
        if not item.is_dir():
            for tid in items_to_check:
                if tid in item.name:
                    orphaned_tids_to_items[tid].append(item)
                    orphaned_found_count += 1
                    break
    
    # Flatten the list of items to move
    items_to_move = [item for sublist in orphaned_tids_to_items.values() for item in sublist]

    if not items_to_move:
        logger.info("No data folders found on disk that need to be moved.")
        return

    logger.warning(f"Found {len(items_to_move)} folders/items to be moved to backup.")
    
    # Save the list of orphaned TIDs
    backup_dir.mkdir(parents=True, exist_ok=True)
    list_path = backup_dir / "orphaned_tids.txt"
    with open(list_path, "w") as f:
        # Save unique names of items to move
        for item in items_to_move:
            f.write(f"{item.name}\n")
    logger.info(f"Saved orphans list to {list_path}")

    if dry_run:
        logger.info(f"(DRY RUN) Would move {len(items_to_move)} folders and update indices.")
        return

    # -------- Execution Phase --------
    
    # 1. Move folders
    logger.info(f"Moving data folders to {backup_dir}...")
    moved_count = 0
    for item in items_to_move:
        src = item
        dst_dir = backup_dir / data_dir.name
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / item.name
        if not dst.exists():
            try:
                shutil.move(str(src), str(dst))
                moved_count += 1
            except Exception as e:
                logger.error(f"Failed to move {src}: {e}")
        else:
            logger.warning(f"Skipped {src}, already in backup.")
    logger.info(f"Moved {moved_count} items.")

    # 2. Update CSV/GPKG indices in the parent directory
    parent_dir = data_dir.parent
    csv_files = list(parent_dir.rglob("*exist.csv"))
    gpkg_files = list(parent_dir.rglob("*exist.gpkg"))

    logger.info(f"Updating indices in {parent_dir}...")
    
    orphaned_set = set(items_to_check)
    for csv_path in csv_files:
        try:
            df = pd.read_csv(csv_path)
            if 'Tile_ID' in df.columns:
                shutil.copy(str(csv_path), str(backup_dir / csv_path.name))
                initial_len = len(df)
                df = df[~df['Tile_ID'].astype(str).isin(orphaned_set)]
                df.to_csv(csv_path, index=False)
                logger.info(f"Updated {csv_path.name}: removed {initial_len - len(df)} rows.")
        except Exception as e:
            logger.error(f"Error updating CSV {csv_path}: {e}")

    for gpkg_path in gpkg_files:
        try:
            gdf = gpd.read_file(gpkg_path)
            if 'Tile_ID' in gdf.columns:
                shutil.copy(str(gpkg_path), str(backup_dir / gpkg_path.name))
                initial_len = len(gdf)
                gdf = gdf[~gdf['Tile_ID'].astype(str).isin(orphaned_set)]
                gdf.to_file(gpkg_path, driver='GPKG')
                logger.info(f"Updated {gpkg_path.name}: removed {initial_len - len(gdf)} rows.")
        except Exception as e:
            logger.error(f"Error updating GPKG {gpkg_path}: {e}")

    # 3. Track Stats, Comparison, Validation artifacts
    track_secondary_files(parent_dir / "Stats", items_to_check, "Stats", backup_dir)
    track_secondary_files(parent_dir / "Comparison", items_to_check, "Comparison", backup_dir)
    track_secondary_files(parent_dir / "Validation", items_to_check, "Validation", backup_dir)

    logger.info("Data cleanup and index update completed.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Cleanup data and update indices based on GPKG differences.")
    parser.add_argument("--new_gpkg", required=True, help="Path to the 'within' (modern) GPKG file")
    parser.add_argument("--old_gpkg", help="Optional: Path to the 'intersects' (old) GPKG file")
    parser.add_argument("--data_dir", required=True, help="Directory containing the TID folders (e.g., Tiffs/)")
    parser.add_argument("--backup_dir", required=True, help="Directory for backup")
    parser.add_argument("--id_col", default="Name", help="TID column in the GPKGs (default: Name)")
    parser.add_argument("--old_id_col", help="TID column in OLD GPKG if different")
    parser.add_argument("--execute", action="store_true", help="Actually execute the move and updates")
    
    args = parser.parse_args()
    
    cleanup_data(
        args.new_gpkg, 
        args.data_dir, 
        args.backup_dir, 
        new_id_col=args.id_col, 
        old_gpkg=args.old_gpkg, 
        old_id_col=args.old_id_col, 
        dry_run=not args.execute
    )