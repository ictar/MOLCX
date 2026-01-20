import os, sys, io
import unittest
import tempfile

from clsfied_ref_matcher import s2_grid_reference_matcher
from utils.path import make_sure_dir_exist
from utils import compare
from config import consts


class TestS2GridReferenceMatcher(unittest.TestCase):
    def setUp(self):
        self.maxDiff = None  # To see full diff when assertEqual fails
        # create a temp output directory for test outputs
        self.test_output_dir = tempfile.mkdtemp(prefix="s2_grid_reference_matcher_test_output_")
        self.test_data_dir = "./test_data"
        self.output_dir = os.path.join(self.test_output_dir, "matcher", "s2_grid_reference_matcher")
        make_sure_dir_exist(self.output_dir)
        print(f"Test output directory: {self.output_dir}")
    
    def _compare_only_expected_tiles(self, dst_csv, expected_csv, column_name='Existing_data_location'):
        import pandas as pd
        df_out = pd.read_csv(dst_csv)
        df_exp = pd.read_csv(expected_csv)
        
        print(f"Comparing {df_out.shape[0]} output rows with {df_exp.shape[0]} expected rows.")
        
        # set Tile_ID value for df_exp
        df_exp["Tile_ID"] = df_exp["CCI_location"].apply(lambda x: os.path.basename(os.path.normpath(x)).split('-')[7])
        # filter only rows with Tile_ID in expected_csv
        list_expected_tile_ids = df_exp["Tile_ID"].tolist()
        
        df_out_filtered = df_out[df_out['Tile_ID'].isin(list_expected_tile_ids)]
        df_exp_filtered = df_exp[df_exp['Tile_ID'].isin(list_expected_tile_ids)]
        # print the tile ids that are in expected but not in output
        missing_tile_ids = set(df_exp['Tile_ID']).difference(set(df_out['Tile_ID']))
        if missing_tile_ids:
            print(f"Missing Tile_IDs in output: {sorted(missing_tile_ids)}")
        # print the tile ids that are in output but not in expected
        extra_tile_ids = set(df_out['Tile_ID']).difference(set(df_exp['Tile_ID']))
        if extra_tile_ids:
            print(f"Extra Tile_IDs in output: {sorted(extra_tile_ids)}")
        
        # begin comparison
        def row_handler(row):
            p1 = row['Tile_ID'] if 'Tile_ID' in row else os.path.basename(os.path.normpath(row['CCI_location'])).split('-')[7]
            p2 = os.path.basename(os.path.normpath(row[column_name]))
            return f"{p1};{p2};{row['layer']}"
        
        ok = compare.csv(io.StringIO(df_out_filtered.to_csv(index=False)), io.StringIO(df_exp_filtered.to_csv(index=False)), row_handler)
        return ok
    
    def test_s2_grid_reference_matcher_africa_static(self):
        """Test the S2 Grid Reference Matcher with Africa Static region."""
        test_name = "s2_grid_reference_matcher_test_africa_static"
        print(f"\nRunning test: {test_name}")

        s2_grid_path = os.path.join(self.test_data_dir, "s2_grids", "S2_Grid_Africa_Static.gpkg")
        ref_data_dir = r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products\Africa\2019"

        dst_csv = os.path.join(self.output_dir, f"{test_name}_output.csv")
        dst_gpkg = os.path.join(self.output_dir, f"{test_name}_output.gpkg")

        s2_grid_reference_matcher(s2_grid_path, ref_data_dir, dst_csv, dst_gpkg=dst_gpkg, geo_column_name='geometry', origin_tile_id_column='Name', new_tile_id_column='Tile_ID', ref_column_name='Existing_data_location')

        # Compare output with expected result
        expected_csv = os.path.join(self.test_data_dir, "matchers", "molcx_africa_2019_prod_exist.csv")
        # only compare the rows with Tile_ID in expected_csv
        ok = self._compare_only_expected_tiles(dst_csv, expected_csv)
        self.assertTrue(ok, msg=f"Output CSV does not match expected.")
        
    def test_s2_grid_reference_matcher_siberia_static(self):
        """Test the S2 Grid Reference Matcher with Siberia Static region."""
        test_name = "s2_grid_reference_matcher_test_siberia_static"
        print(f"\nRunning test: {test_name}")

        s2_grid_path = os.path.join(self.test_data_dir, "s2_grids", "S2_Grid_Siberia_Static.gpkg")
        ref_data_dir = r"D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products\Siberia\2019"

        dst_csv = os.path.join(self.output_dir, f"{test_name}_output.csv")
        dst_gpkg = os.path.join(self.output_dir, f"{test_name}_output.gpkg")

        s2_grid_reference_matcher(s2_grid_path, ref_data_dir, dst_csv, dst_gpkg=dst_gpkg, geo_column_name='geometry', origin_tile_id_column='Name', new_tile_id_column='Tile_ID', ref_column_name='Existing_data_location')

        # Compare output with expected result
        expected_csv = os.path.join(self.test_data_dir, "matchers", "molcx_siberia_2019_prod_exist.csv")
        # only compare the rows with Tile_ID in expected_csv
        ok = self._compare_only_expected_tiles(dst_csv, expected_csv)
        self.assertTrue(ok, msg=f"Output CSV does not match expected.")
    
    def tearDown(self):
        # remove test_output_dir if every test passed
        if self._outcome.result.wasSuccessful():
            import shutil
            shutil.rmtree(self.test_output_dir)
            print(f"Removed test output directory: {self.test_output_dir}")
        return super().tearDown()
        
        
if __name__ == '__main__':
    unittest.main()