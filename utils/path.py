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
    tmp = target_dir.rglob(pattern)
    ret = []
    for tf in tmp:
        for ele in ignore_prefixes:
            if tf.name.startswith(ele): break
        else:
            ret.append(tf)
    return ret
        

if __name__ == '__main__':
    p = r"C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCAP\matcher\tmp/result\Static_products_processing/Africa/gpkg_africa_static_prod_exist.csv"
    make_sure_dir_exist(p)