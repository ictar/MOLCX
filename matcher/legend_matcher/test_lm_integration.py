import unittest
import pandas as pd
from lm_integration import strict_mode

class TestLmIntegration(unittest.TestCase):

    def test_strict_mode(self):
        match_infos = [
            {'map_pair': ('Map1', 'Map2'), 'csv_path': r"test_files/Map1_Map2.csv"},
            {'map_pair': ('Map1', 'Map3'), 'csv_path': r"test_files/Map1_Map3.csv"},
            {'map_pair': ('Map2', 'Map3'), 'csv_path': r"test_files/Map2_Map3.csv"},
        ]
        result_df = strict_mode(match_infos)
        print(result_df)
        expected_data = {
            'Map1_Class_Code': 'A', 'Map1_Label': 'Alpha',
            'Map2_Class_Code': '1', 'Map2_Label': 'One',
            'Map3_Class_Code': 'X', 'Map3_Label': 'Ten',
        }
        self.assertDictEqual(result_df.to_dict(), expected_data)


if __name__ == '__main__':
    unittest.main()