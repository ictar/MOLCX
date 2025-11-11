import os
import tarfile
import rarfile
import zipfile
import shutil

def extract_archive(file_path, dest_dir):
    """
    unarchive an archive file to a specified directory. Supports common formats like tar, tar.gz, zip, etc.
    
    :param file_path: path to the archive file
    :param dest_dir: directory to extract the contents to
    """
    # create destination directory if it doesn't exist
    if not os.path.exists(dest_dir):
        os.makedirs(dest_dir)
    
    # Obtain the file extension to determine the archive type
    if tarfile.is_tarfile(file_path):
        with tarfile.open(file_path) as tar:
            tar.extractall(path=dest_dir)  
    elif zipfile.is_zipfile(file_path):
        # Handle long paths on Windows by adding the \\?\ prefix
        if os.name == 'nt':  # Only for Windows
            file_path = r"\\?\\" + os.path.abspath(file_path)
            dest_dir = r"\\?\\" + os.path.abspath(dest_dir)
        with zipfile.ZipFile(file_path, 'r') as zip_ref:
            zip_ref.extractall(dest_dir)
    elif rarfile.is_rarfile(file_path):
        with rarfile.RarFile(file_path) as rf:
            rf.extractall(dest_dir)
    else:
        # For other formats, we can use shutil's unpack_archive
        try:
            shutil.unpack_archive(file_path, dest_dir)
        except shutil.ReadError as e:
            print(f"Unsupported archive format: {file_path} with error {e}")
            return False
        
    print(f"Extracted {file_path} to {dest_dir}")
    return True

def compress_to_tar_gz(input_paths, output_filename, remove_original=False):
    """
    compress a file/directory or multiple files  to a .tar.gz archive.
    :param input_paths: A single path (str) or a list/tuple of paths to compress (list[str] or tuple[str])
    :param output_filename: path to the output .tar.gz file
    :param remove_original: if True, remove the original file or directory after compression
    """
    # handle input
    paths_to_compress = None
    if isinstance(input_paths, str):
        paths_to_compress = [input_paths]
    elif isinstance(input_paths, (list, tuple)):
        paths_to_compress = input_paths
    else:
        raise TypeError("input_paths should be a string, list or tuple")
        
    compressed_paths = []
    try:
        with tarfile.open(output_filename, "w:gz") as tar:
            for path in paths_to_compress:
                if not os.path.exists(path):
                    print(f"Warning: path {path} does not exist, skip.")
                    continue
                tar.add(path, arcname=os.path.basename(path))
                compressed_paths.append(path)
        if compressed_paths:
            print(f"Compressed {len(compressed_paths)} items to {output_filename}")
        else:
            print(f"No item found. {output_filename} could be empty.")
    except Exception as e:
        print(f"Error raised when compressing: {e}")
        return
    
    if remove_original and compressed_paths:
        for path in compressed_paths:
            try:
                if os.path.isdir(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
                print(f"{path} is removed.")
            except  Exception as e:
                print(f"Error raised when deleting {path}: {e}")