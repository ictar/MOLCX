
import rasterio
import os, re
from shapely.geometry import box

def tif_file_iter(dir, exclude_parent_folder_prefixes=['.', '_']):
    #go through all directories, subdirectiories and files
    for dir, _, files in os.walk(dir):
        # ADD in 20250912: exclude some folders
        if exclude_parent_folder_prefixes and any([dir.split(os.sep)[-1].startswith(ele) for ele in exclude_parent_folder_prefixes]):
            print(f"Excluding folder {dir} ...")
            continue
        #layer = dir.split("/")[-1] # in windows, folders are seperated by \
        layer = os.path.basename(os.path.normpath(dir))
        #for get filenames
        for fname in files:
            #if filenames end with .tif perform following
            # FIX 20241228: handle error "._N35_15_2020LC030_n35_15_2020lc030.tif' not recognized as a supported file format."
            if fname.lower().endswith(".tif") and not fname.startswith('._'):
                #get path to the tile
                raster_path=os.path.join(dir, fname)
                #open raster tile with rasterio by passing the path
                raster =rasterio.open(raster_path)
                #get bounds of raster tile
                bounds=raster.bounds
                #construct bounding box from bounds
                gpd_box= box(bounds.left, bounds.bottom, bounds.right, bounds.top)
                
                yield {"path": raster_path, "geometry": gpd_box, 'crs': raster.crs, 'layer': layer}

def list_tif_files(dir):
    res = []
    for dir, _, files in os.walk(dir):
        #for get filenames
        for fname in files:
            #if filenames end with .tif perform following
            if not fname.startswith('.') and fname.lower().endswith(".tif"):
                #get path to the tile
                fpath=os.path.join(dir, fname)
                res.append(fpath)

    return res


def find_files_by_pattern(directory: str, file_pattern:str) -> list[str]:
    """
    在指定目录中查找符合 file_pattern 格式的文件。

    Args:
        directory (str): 要搜索的目标目录路径。

    Returns:
        list[str]: 包含所有匹配文件完整路径的列表。
    """
    pattern = re.compile(file_pattern)
    
    # 2. 检查目录是否存在
    if not os.path.isdir(directory):
        print(f"Erro: directory '{directory}' is invalid.")
        return []

    # 3. 遍历目录并查找匹配的文件
    matching_files = []
    print(f"Searching in directory '{directory}'...")
    
    for filename in os.listdir(directory):
        # 使用正则表达式匹配文件名
        if pattern.match(filename):
            # 构建文件的完整路径
            full_path = os.path.join(directory, filename)
            # 确保它是一个文件，而不是一个碰巧同名的目录
            if os.path.isfile(full_path):
                matching_files.append(full_path)
    
    return matching_files

def find_molcopa_files(directory: str, file_pattern:str=None) -> list[str]:
    """在指定目录中查找符合 "MOLCOPA_[number+alpha].tif.tar.gz" 格式的文件。"""
    # 1. 定义正则表达式模式
    #    ^                  - 匹配字符串的开头
    #    MOLCOPA_           - 匹配字面量 "MOLCOPA_"
    #    [a-zA-Z0-9]+       - 匹配一个或多个字母(大小写)或数字
    #    \.tif\.tar\.gz     - 匹配字面量 ".tif.tar.gz" (点'.'需要转义)
    #    $                  - 匹配字符串的结尾
    if file_pattern is None:
        file_pattern = r"^MOLCOPA_[a-zA-Z0-9]+\.tif\.tar\.gz$"
    return find_files_by_pattern(directory, file_pattern)
    