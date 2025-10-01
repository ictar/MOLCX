# MOLCX/utils/test_unarchive.py

import os
import tarfile
import shutil
import tempfile
import unittest

from unarchive import compress_to_tar_gz

class TestCompressToTarGz(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = "./test_compress_to_tar_gz_tmp"
        os.makedirs(self.tmp_dir, exist_ok=True)
        # Create a sample file
        self.sample_file = os.path.join(self.tmp_dir, "sample.txt")
        with open(self.sample_file, "w") as f:
            f.write("hello world")
        # Create a sample directory with a file
        self.sample_dir = os.path.join(self.tmp_dir, "sample_dir")
        os.makedirs(self.sample_dir)
        self.sample_dir_file = os.path.join(self.sample_dir, "file.txt")
        with open(self.sample_dir_file, "w") as f:
            f.write("dir file content")

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_compress_file(self):
        tar_path = os.path.join(self.tmp_dir, "file.tar.gz")
        compress_to_tar_gz(self.sample_file, tar_path)
        self.assertTrue(os.path.exists(tar_path))
        # Extract and check content
        extract_dir = os.path.join(self.tmp_dir, "extract_file")
        os.makedirs(extract_dir)
        with tarfile.open(tar_path, "r:gz") as tar:
            tar.extractall(extract_dir)
        extracted_file = os.path.join(extract_dir, "sample.txt")
        self.assertTrue(os.path.exists(extracted_file))
        with open(extracted_file, "r") as f:
            content = f.read()
        self.assertEqual(content, "hello world")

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

    def test_remove_original_file(self):
        tar_path = os.path.join(self.tmp_dir, "file_rm.tar.gz")
        file_path = os.path.join(self.tmp_dir, "to_remove.txt")
        with open(file_path, "w") as f:
            f.write("remove me")
        compress_to_tar_gz(file_path, tar_path, remove_original=True)
        self.assertTrue(os.path.exists(tar_path))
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