import pytest
import numpy as np
import pandas as pd
from nodata import valid_data_stats, nodata_stats_by_class

def test_valid_data_stats():
    # Mock data: 100 pixels, 20 are nodata(255), rest are class 1 (30) and class 2 (50)
    data = np.full((10, 10), 1)
    data[0:2, :] = 255 # 20 pixels are nodata
    data[2:7, :] = 2 # 50 pixels are class 2
    # rest are class 1: 100 - 20 - 50 = 30
    
    # We should also mock consts.MOLCA_Code_Labels if needed,
    # but currently valid_data_stats just gets it from config.consts which we can't easily overide without mocking everything.
    # Let's see if we can just test the numeric part.
    
    # We need to ensure we can import config.consts for this to work
    # Actually nodata.py imports consts. Let's see if it fails.
    
    stats = valid_data_stats(data, 255)
    
    assert stats['total_pixels'] == 100
    assert stats['nodata_pixels'] == 20
    assert stats['nodata_ratio'] == 0.2
    assert stats['valid_pixels'] == 80
    assert stats['valid_ratio'] == 0.8
    # Class values (2, 1) or their mapped names
    # consts.MOLCA_Code_Labels for 1 and 2 may vary. 
    # If not in the dict, it uses the class code as string
    
    # Assuming the codes 1 and 2 are in the dict or not, we check counts
    # The count keys will be 'class_xxx_count' where xxx is the code/label
    class_1_key = [k for k in stats.keys() if k.startswith('class_') and k.endswith('_count') and '1' in k][0]
    class_2_key = [k for k in stats.keys() if k.startswith('class_') and k.endswith('_count') and '2' in k][0]
    
    assert stats[class_1_key] == 30
    assert stats[class_2_key] == 50

def test_nodata_stats_by_class():
    # reference: class 1 (50 px), class 2 (50 px)
    # target: class 1 (40 px, 10 px nodata), class 2 (30 px, 20 px nodata)
    ref = np.zeros(100, dtype=int)
    ref[:50] = 1
    ref[50:] = 2
    
    target = np.zeros(100, dtype=int)
    target[:40] = 1
    target[40:50] = 255 # 10 px nodata for class 1
    target[50:80] = 2 # 30 px valid for class 2
    target[80:] = 255 # 20 px nodata for class 2
    
    df = nodata_stats_by_class(ref, target, 255)
    
    # Class 1: total 50, nodata 10, ratio 0.2
    assert df.loc[df['Class'] == 1, 'Total Pixels'].iloc[0] == 50
    assert df.loc[df['Class'] == 1, 'NoData Pixels'].iloc[0] == 10
    assert df.loc[df['Class'] == 1, 'NoData Ratio'].iloc[0] == 0.2
    
    # Class 2: total 50, nodata 20, ratio 0.4
    assert df.loc[df['Class'] == 2, 'Total Pixels'].iloc[0] == 50
    assert df.loc[df['Class'] == 2, 'NoData Pixels'].iloc[0] == 20
    assert df.loc[df['Class'] == 2, 'NoData Ratio'].iloc[0] == 0.4
