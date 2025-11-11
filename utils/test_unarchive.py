# MOLCX/utils/test_unarchive.py

import os
import tarfile
import shutil
import tempfile
import unittest
from pathlib import Path

from unarchive import compress_to_tar_gz

class TestCompressToTarGz(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = "./test_compress_to_tar_gz_tmp"
        os.makedirs(self.tmp_dir, exist_ok=True)
        # Create several sample files
        self.sample_files = [os.path.join(self.tmp_dir, f"sample_{i}.txt") for i in range(3)]
        for i, sample_file in enumerate(self.sample_files):
            with open(sample_file, "w") as f:
                f.write(f"hello world, {i}")
        # Create a sample directory with a file
        self.sample_dir = os.path.join(self.tmp_dir, "sample_dir")
        os.makedirs(self.sample_dir)
        self.sample_dir_file = os.path.join(self.sample_dir, "file.txt")
        with open(self.sample_dir_file, "w") as f:
            f.write("dir file content")

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_compress_file(self):
        to_compress_file = self.sample_files[0]
        # read original content
        with open(to_compress_file, "r") as f:
            compressed_content = f.read()
        tar_path = os.path.join(self.tmp_dir, "file.tar.gz")
        compress_to_tar_gz(to_compress_file, tar_path)
        self.assertTrue(os.path.exists(tar_path))
        # Extract and check content
        extract_dir = os.path.join(self.tmp_dir, "extract_file")
        os.makedirs(extract_dir)
        with tarfile.open(tar_path, "r:gz") as tar:
            tar.extractall(extract_dir)
        extracted_file = os.path.join(extract_dir, Path(to_compress_file).name)
        self.assertTrue(os.path.exists(extracted_file))
        # compare content
        with open(extracted_file, "r") as f:
            content = f.read()
        self.assertEqual(content, compressed_content)

    def test_compress_directory(self):
        tar_path = os.path.join(self.tmp_dir, "dir.tar.gz")
        compress_to_tar_gz(self.sample_dir, tar_path)
        self.assertTrue(os.path.exists(tar_path))
        # Extract and check content
        extract_dir = os.path.join(self.tmp_dir, "extract_dir")
        os.makedirs(extract_dir)
        with tarfile.open(tar_path, "r:gz") as tar:
            tar.extractall(extract_dir)
        extracted_dir = os.path.join(extract_dir, "sample_dir")
        extracted_file = os.path.join(extracted_dir, "file.txt")
        self.assertTrue(os.path.exists(extracted_file))
        with open(extracted_file, "r") as f:
            content = f.read()
        self.assertEqual(content, "dir file content")
        
    def test_compress_file_list(self):
        tar_path = os.path.join(self.tmp_dir, "dir.tar.gz")
        # read original content
        compressed_contents = {}
        for path in self.sample_files:
            with open(path, "r") as f:
                compressed_contents[Path(path).name] = f.read()
        tar_path = os.path.join(self.tmp_dir, "file.tar.gz")
        compress_to_tar_gz(self.sample_files, tar_path)
        self.assertTrue(os.path.exists(tar_path))
        # Extract and check content
        extract_dir = os.path.join(self.tmp_dir, "extract_file")
        os.makedirs(extract_dir)
        with tarfile.open(tar_path, "r:gz") as tar:
            tar.extractall(extract_dir)
        extracted_files = [os.path.join(extract_dir, Path(path).name) for path in self.sample_files]
        for path in extracted_files:
            self.assertTrue(os.path.exists(path))
            # compare content
            path_name =  Path(path).name
            with open(path, "r") as f:
                content = f.read()
            self.assertEqual(content, compressed_contents[path_name])

    def test_remove_original_file(self):
        tar_path = os.path.join(self.tmp_dir, "file_rm.tar.gz")
        file_path = os.path.join(self.tmp_dir, "to_remove.txt")
        with open(file_path, "w") as f:
            f.write("remove me")
        compress_to_tar_gz(file_path, tar_path, remove_original=True)
        self.assertTrue(os.path.exists(tar_path))
        self.assertFalse(os.path.exists(file_path))
        
    def test_remove_original_files(self):
        tar_path = os.path.join(self.tmp_dir, "file_rm.tar.gz")
        file_paths = [os.path.join(self.tmp_dir, f"to_remove_{i}.txt") for i in range(3)]
        for i, file_path in enumerate(file_paths):
            with open(file_path, "w") as f:
                f.write(f"remove me, {i}")
        compress_to_tar_gz(file_paths, tar_path, remove_original=True)
        self.assertTrue(os.path.exists(tar_path))
        for file_path in file_paths:
            self.assertFalse(os.path.exists(file_path))

    def test_remove_original_directory(self):
        tar_path = os.path.join(self.tmp_dir, "dir_rm.tar.gz")
        dir_path = os.path.join(self.tmp_dir, "dir_to_remove")
        os.makedirs(dir_path)
        with open(os.path.join(dir_path, "a.txt"), "w") as f:
            f.write("bye")
        compress_to_tar_gz(dir_path, tar_path, remove_original=True)
        self.assertTrue(os.path.exists(tar_path))
        self.assertFalse(os.path.exists(dir_path))
        

if __name__ == "__main__":
    unittest.main()