#!/usr/bin/env python3
import unittest
import tempfile
import shutil
import pandas as pd
import numpy as np
from pathlib import Path
import sys
import openpyxl

# Add tools directory to path to support running tests directly
sys.path.append(str(Path(__file__).resolve().parent))
from generate_indice_table import generate_layout_c

class TestGenerateIndiceTable(unittest.TestCase):
    def setUp(self):
        # Create a temporary directory for test files
        self.test_dir = Path(tempfile.mkdtemp())
        self.input_path = self.test_dir / "summary_region_TestRegion.xlsx"
        self.output_path = self.test_dir / "layout_c_TestRegion.xlsx"

    def tearDown(self):
        # Remove temporary directory and files
        shutil.rmtree(self.test_dir)

    def _create_mock_excel(self, pa_classes, ua_classes, sup_classes, years=[2010, 2019], tids=["T1", "T2"]):
        """Helper to create a fully simulated Excel workbook with dummy classification metrics."""
        with pd.ExcelWriter(self.input_path, engine="openpyxl") as writer:
            # 1. Generate Class_PA sheet
            pa_rows = []
            for yr in years:
                for tid in tids:
                    row = {"Year": yr, "TID": tid, "Comparison_Group": "GroupA"}
                    for cls in pa_classes:
                        # Mock Support=0 edgecase: T2 Grassland in 2019 has PA = 0.0
                        if cls == "Grassland" and tid == "T2" and yr == 2019:
                            row[cls] = 0.0
                        else:
                            row[cls] = 0.85 if yr == 2010 else 0.92
                    pa_rows.append(row)
            pd.DataFrame(pa_rows).to_excel(writer, sheet_name="Class_PA", index=False)

            # 2. Generate Class_UA sheet
            ua_rows = []
            for yr in years:
                for tid in tids:
                    row = {"Year": yr, "TID": tid, "Comparison_Group": "GroupA"}
                    for cls in ua_classes:
                        # Mock Support=0 edgecase: T2 Grassland in 2019 has UA = 0.0
                        if cls == "Grassland" and tid == "T2" and yr == 2019:
                            row[cls] = 0.0
                        else:
                            row[cls] = 0.80 if yr == 2010 else 0.88
                    ua_rows.append(row)
            pd.DataFrame(ua_rows).to_excel(writer, sheet_name="Class_UA", index=False)

            # 3. Generate Class_Support sheet
            sup_rows = []
            for yr in years:
                for tid in tids:
                    row = {"Year": yr, "TID": tid, "Comparison_Group": "GroupA"}
                    for cls in sup_classes:
                        # Mock Support=0 edgecase: T2 Grassland in 2019 has Support = 0
                        if cls == "Grassland" and tid == "T2" and yr == 2019:
                            row[cls] = 0
                        else:
                            row[cls] = 1200540 if yr == 2010 else 1500320
                    sup_rows.append(row)
            pd.DataFrame(sup_rows).to_excel(writer, sheet_name="Class_Support", index=False)

    def test_generate_layout_c_success(self):
        """Test successful execution with perfect matching class schemas and vertical cell merging."""
        classes = ["Tree Cover", "Cropland", "Grassland"]
        years = [2010, 2019]
        tids = ["T1", "T2"]

        # Create valid mock data
        self._create_mock_excel(classes, classes, classes, years=years, tids=tids)

        # Execute formatting tool
        generate_layout_c(self.input_path, self.output_path)

        # Assert output file is generated
        self.assertTrue(self.output_path.exists())

        # Load output Excel file to verify contents
        xls = pd.ExcelFile(self.output_path)
        self.assertIn("2010", xls.sheet_names)
        self.assertIn("2019", xls.sheet_names)

        # Verify layout structure of sheet '2019'
        df_2019 = pd.read_excel(xls, sheet_name="2019")
        
        # Expected column list: ['Tile ID', 'Metric'] + classes
        expected_cols = ["Tile ID", "Metric"] + classes
        self.assertEqual(list(df_2019.columns), expected_cols)

        # Expected rows: (2 tiles * 3 rows) = 6 rows
        self.assertEqual(len(df_2019), 6)

        # Verify values for first tile 'T1' in 2019
        # PA row
        self.assertEqual(df_2019.iloc[0]["Tile ID"], "T1")
        self.assertEqual(str(df_2019.iloc[0]["Metric"]), "PAb (%)")
        self.assertAlmostEqual(df_2019.iloc[0]["Tree Cover"], 92.0, places=2)
        
        # UA row
        self.assertTrue(pd.isna(df_2019.iloc[1]["Tile ID"]) or df_2019.iloc[1]["Tile ID"] == "")
        self.assertEqual(str(df_2019.iloc[1]["Metric"]), "UAb (%)")
        self.assertAlmostEqual(df_2019.iloc[1]["Tree Cover"], 88.0, places=2)

        # Support row
        self.assertEqual(df_2019.iloc[2]["Metric"], "Support (px)")
        self.assertEqual(int(df_2019.iloc[2]["Tree Cover"]), 1500320)

        # Load file directly via openpyxl to verify cell merges and formatting fills
        wb = openpyxl.load_workbook(self.output_path)
        ws = wb["2019"]
        
        # Check that A2, A3, A4 are in a merged range (Tile T1)
        merged_ranges = ws.merged_cells.ranges
        self.assertTrue(len(merged_ranges) > 0)
        
        # Let's verify that cell A2 is in the list of merged cell ranges
        merged_cells_list = [str(r) for r in merged_ranges]
        self.assertIn("A2:A4", merged_cells_list)
        self.assertIn("A5:A7", merged_cells_list)

        # Check alignment of A2 (center vertical/horizontal)
        cell_a2 = ws["A2"]
        self.assertEqual(cell_a2.alignment.vertical, "center")
        self.assertEqual(cell_a2.alignment.horizontal, "center")
        
        # Check cell A1 (Header formatting)
        cell_a1 = ws["A1"]
        self.assertEqual(cell_a1.fill.start_color.rgb, "00DCE6F1") # Light Blue (32-bit hex)
        self.assertEqual(cell_a1.font.bold, True)

        # Check cell C2 (PA value >= 90% should be colored Green)
        cell_c2 = ws["C2"]
        self.assertEqual(cell_c2.fill.start_color.rgb, "00D1E7DD") # Pastel Mint Green
        self.assertEqual(cell_c2.number_format, "0.00")

        # Check cell C3 (UA value 88% should be colored Blue)
        cell_c3 = ws["C3"]
        self.assertEqual(cell_c3.fill.start_color.rgb, "00E8F4F8") # Pastel Sky Blue

        # Support-aware coloring assert:
        # Check cell E5 (T2 Grassland PA has Support = 0, so it should NOT be colored red!)
        cell_e5 = ws["E5"]
        self.assertEqual(cell_e5.fill.fill_type, None) # No fill applied

        # Check cell E6 (T2 Grassland UA has Support = 0, so it should NOT be colored red!)
        cell_e6 = ws["E6"]
        self.assertEqual(cell_e6.fill.fill_type, None) # No fill applied

    def test_generate_layout_c_anomaly_mismatch(self):
        """Test that list mismatch in class names or order raises the expected ValueError exception."""
        # Class list mismatch (Grassland is in PA/Support, but Cropland is in UA)
        pa_classes = ["Tree Cover", "Grassland"]
        ua_classes = ["Tree Cover", "Cropland"]
        sup_classes = ["Tree Cover", "Grassland"]

        self._create_mock_excel(pa_classes, ua_classes, sup_classes)

        # Execute and assert raises ValueError
        with self.assertRaises(ValueError) as context:
            generate_layout_c(self.input_path, self.output_path)

        self.assertIn("Anomaly detected: Class names or their order are not identical", str(context.exception))

    def test_generate_layout_c_missing_file(self):
        """Test that missing input files are handled gracefully without raising exceptions."""
        non_existent_file = self.test_dir / "non_existent.xlsx"
        
        # Should complete gracefully
        try:
            generate_layout_c(non_existent_file, self.output_path)
        except Exception as e:
            self.fail(f"generate_layout_c crashed on missing file: {e}")

if __name__ == "__main__":
    unittest.main()
