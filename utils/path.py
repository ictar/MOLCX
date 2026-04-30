import os
from pathlib import Path

def make_sure_dir_exist(p, is_file=False):
    if is_file:
        p = os.path.dirname(os.path.realpath(p))
    Path(p).mkdir(parents=True, exist_ok=True)

# check a list of files
def check_files_exist(file_list):
    for f in file_list:
        if not os.path.exists(f) or not os.path.isfile(f):
            return False
    return True

# find a list of file contains patterns
def search_files_by_pattern(target_dir: Path, pattern: str, ignore_prefixes:list):
    # FIX in 20260423: make sure the pattern does not start with "**/", because rglob will search all subdirs by default, and if pattern starts with "**/", it will search all subdirs again, which is redundant
    #print(f"Searching for files in {target_dir} with pattern '{pattern}' and ignoring prefixes {ignore_prefixes}...")
    if pattern.startswith("**/"):
        pattern = pattern[3:]
    tmp = target_dir.rglob(pattern)
    ret = []
    seen = set() # to avoid duplicate files
    for tf in tmp:
        abs_path = tf.resolve()
        if abs_path in seen:
            continue
        
        if any(tf.name.startswith(ele) for ele in ignore_prefixes):
            continue
            
        ret.append(tf)
        seen.add(abs_path)
        
    return ret
    
# get tid from path
def get_tid_from_path(fpath: Path, ftype: str):
    fpath = Path(fpath)
    if fpath.is_dir():
        raise Exception(f"{fpath} is a dir, only path of file is supported!!")
    
    ftype = ftype.upper()
    fname = fpath.name
    if ftype == 'MOLCA':
        # by now, name conversion of molca ph1 and ph2 is same
        return fname.split('_')[1]
    if ftype == 'ESACCI_PH2':
        # ESACCI-LC-L4-MAP-CL01-A01T35PRS-10m-P1Y-2019-fv02.0
        parts = fname.split('-')
        return parts[5][4:]
    
    raise Exception(f"Unsupport ftype: {ftype}")

def get_tid_by_molca_name(name):
    return get_tid_from_path(name, 'MOLCA')

def get_tid_by_esacci_ph2_name(name):
    return get_tid_from_path(name, 'ESACCI_PH2')
    

if __name__ == '__main__':
    p = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\tmp/result\Static_products_processing/Africa/gpkg_africa_static_prod_exist.csv"
    make_sure_dir_exist(p)