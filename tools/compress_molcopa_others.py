import os, re, sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
import argparse
import concurrent.futures
from glob import glob
from pathlib import Path
from collections import defaultdict
from typing import Dict, List, Any

from utils.unarchive import compress_to_tar_gz
from utils.file_iter import find_molcopa_files


def find_molcopa_extra_files_mapping(dir):
    # find all original molcopa file
    origin_files = find_molcopa_files(dir)
    print(f"We have found {len(origin_files)} files")
    results = defaultdict(list)
    for of in origin_files:
        fname = Path(of).stem.split('.')[0]
        matched = glob(os.path.join(dir, f"{fname}_*.tif"))
        assert len(matched) >= 4, f"We should have at least 4 files for {of}, but get {len(matched)}"
        results[of] = matched
    return results
    
def process_compression_task(item: tuple[str, List[str]]) -> str:
    """
    This is a "worker" function that handles a single compression task in a child process.
    It accepts a tuple (of, matched) from .items().
    """
    of, matched = item
    
    try:
        path_dir = Path(of).parent
        
        if not matched:
            return f"skip: {path_dir.name} (No matched fiels for original file {of})"

        fname = Path(of).stem.split('.')[0]
        output_filename = path_dir / f"{fname}_extra.tar.gz"
        
        # main work
        compress_to_tar_gz(matched, output_filename, remove_original=True)
    except Exception as e:
        print(f"Error when handle {of}: {e}")
        return (of, False)

    return (of, True)

def main(dir):
    file_extra_mapping = find_molcopa_extra_files_mapping(dir)
    if not file_extra_mapping:
        print("No extra files found!")
        return
    print(f"We have found {len(file_extra_mapping)} to be compressed.")
    tasks = file_extra_mapping.items()
    cpu_count = os.cpu_count()
    max_workers = max(1, cpu_count - 1 if cpu_count else 8)
    print(f"Use {max_workers} workers.")
    results = []
    succ, fail = 0, 0
    with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as executor:
        try:
            future_results = executor.map(process_compression_task, tasks)
            
            for result in future_results:
                _, ok = result
                if ok: succ +=1
                else: fail += 1
                results.append(result)
                
        except Exception as e:
            print(f"Erro: {e}")
            
    # print result
    print("\n" + "="*30)
    print("Finish: We have {succ} tasks succeed while {fail} tasks fail.")
    print("="*30)
    
    
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Compress MOLCOPA Extra Tiffs")
    parser.add_argument("--tiff_dir", type=Path, required=True, help="Path to tiffs folder")
    
    args = parser.parse_args()
    
    main(args.tiff_dir)