import os

def get_folder_size(folder_path):
    total_size = 0
    # 遍历文件夹及其子文件夹中的所有文件
    for dirpath, dirnames, filenames in os.walk(folder_path):
        for f in filenames:
            fp = os.path.join(dirpath, f)
            # 检查文件是否存在，避免出现中途删除文件的情况
            if os.path.exists(fp):
                total_size += os.path.getsize(fp)
    return total_size

def get_all_subfolders_size(root_dir):
    folder_sizes = []
    # 遍历所有文件夹，包括子文件夹
    for dirpath, dirnames, filenames in os.walk(root_dir):
        folder_size = get_folder_size(dirpath)
        folder_sizes.append((dirpath, folder_size))
    
    # 按文件夹大小从大到小排序
    folder_sizes.sort(key=lambda x: x[1], reverse=True)
    return folder_sizes

def print_folder_sizes(folder_sizes):
    for folder, size in folder_sizes:
        print(f"Folder: {folder}, Size: {size / (1024 **3):.4f} GB")


# 指定要遍历的目录
directory_path = r'S:\InPolimi\ResearchProjects\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products'

# 获取并打印文件夹大小
folder_sizes = get_all_subfolders_size(directory_path)
print_folder_sizes(folder_sizes)
