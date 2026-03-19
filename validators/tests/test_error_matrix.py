import pytest
import pandas as pd
import numpy as np
import os
from error_matrix import sum_error_matrix

def test_sum_error_matrix(tmp_path):
    # Create two mock CSV files
    df1 = pd.DataFrame([[10, 2], [1, 20]], index=[1.0, 2.0], columns=['1.0', '2.0'])
    df2 = pd.DataFrame([[5, 0], [0, 15]], index=[1.0, 2.0], columns=['1.0', '2.0'])
    
    file1 = tmp_path / "em1.csv"
    file2 = tmp_path / "em2.csv"
    
    df1.to_csv(file1)
    df2.to_csv(file2)
    
    # Run sum_error_matrix
    # Note: sum_error_matrix uses glob.glob(f"{em_dir}*.csv")
    # So we need to pass a path that ends with a separator if we want it to work as expected
    out_path = tmp_path / "overall.csv"
    classes_names = {1.0: "ClassA", 2.0: "ClassB"}
    
    # We must ensure em_dir ends with a separator for the current implementation of sum_error_matrix
    em_dir = str(tmp_path) + os.sep
    
    result = sum_error_matrix(em_dir, out_path=str(out_path), classes_names=classes_names)
    
    # Expected result:
    # 10+5=15, 2+0=2
    # 1+0=1, 20+15=35
    # Then renamed: ClassA, ClassB
    
    assert result.loc["ClassA", "ClassA"] == 15
    assert result.loc["ClassA", "ClassB"] == 2
    assert result.loc["ClassB", "ClassA"] == 1
    assert result.loc["ClassB", "ClassB"] == 35
    
    assert out_path.exists()
    saved_df = pd.read_csv(out_path, index_col=0)
    assert saved_df.iloc[0, 0] == 15
