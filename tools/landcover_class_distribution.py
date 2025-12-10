import os
import argparse
import rasterio
import numpy as np
import pandas as pd
from pathlib import Path
import re

def get_matching_files(directory: str, tid_list: list[str]) -> list[tuple[Path, str]]:
    """
    扫描目录，查找包含指定 TID 的 .tif/.tiff 文件。
    """
    matches = []
    dir_path = Path(directory)
    
    if not dir_path.exists():
        print(f"Error: Directory '{directory}' does not exist.")
        return []

    for file_path in dir_path.glob("*"):
        if file_path.suffix.lower() not in ['.tif', '.tiff']:
            continue
        
        for tid in tid_list:
            if tid.startswith('T'):
                tid = tid[1:]  # 去掉前缀 'T'
            if tid in file_path.name:
                matches.append((file_path, tid))
                break
                
    return matches

def calculate_pixel_counts(file_list: list[tuple[Path, str]], output_csv: str):
    """
    读取每个 Raster，计算统计数据（包括比率和类别数），并将结果保存为宽格式 CSV。
    """
    results = []
    total_files = len(file_list)

    print(f"Found {total_files} matching files. Starting processing...")

    for idx, (file_path, tid) in enumerate(file_list):
        print(f"[{idx+1}/{total_files}] Processing: {file_path.name} (TID: {tid})")
        
        try:
            with rasterio.open(file_path) as src:
                # 读取第一波段，masked=True 自动处理 nodata
                data = src.read(1, masked=True)
                
                # --- 1. 计算全局统计 ---
                total_pixels = data.size
                valid_pixels = data.count()
                nodata_pixels = total_pixels - valid_pixels
                
                # 新增指标 1: 有效像素比率 (Valid Ratio)
                valid_ratio = valid_pixels / total_pixels if total_pixels > 0 else 0.0

                # 初始化当前文件的行数据字典
                row_data = {
                    'TID': tid,
                    'Filename': file_path.name,
                    'Total_Pixels': total_pixels,
                    'Nodata_Pixels': nodata_pixels,
                    'Valid_Pixels': valid_pixels,
                    'Valid_Pixel_Ratio': round(valid_ratio, 4), # 保留4位小数
                    'Unique_Class_Count': 0 # 默认为 0，下面会更新
                }

                # --- 2. 计算各类别统计 ---
                if valid_pixels > 0:
                    # 获取有效数据的唯一值和计数
                    valid_data = data.compressed()
                    unique_values, counts = np.unique(valid_data, return_counts=True)
                    
                    # 新增指标 2: 有效类别数目
                    row_data['Unique_Class_Count'] = len(unique_values)

                    for val, count in zip(unique_values, counts):
                        # 尝试将 float 类别转为 int
                        if int(val) == val:
                            val = int(val)
                        
                        # 构建动态列名
                        col_name = f"Pixel_Count_Class_{val}"
                        row_data[col_name] = count
                
                results.append(row_data)

        except Exception as e:
            print(f"  -> Error processing {file_path.name}: {e}")

    # --- 3. 生成并保存 DataFrame ---
    if results:
        df = pd.DataFrame(results)
        
        # 填充 NaN 为 0 (针对缺失的类别列)
        df = df.fillna(0)

        # --- 4. 优化列的排序 ---
        # 固定列 (添加了新指标)
        meta_cols = ['TID', 'Filename']
        stat_cols = ['Total_Pixels', 'Nodata_Pixels', 'Valid_Pixels', 'Valid_Pixel_Ratio', 'Unique_Class_Count']
        
        # 找出所有的 Class 列并排序
        class_cols = [c for c in df.columns if c.startswith("Pixel_Count_Class_")]
        
        def natural_sort_key(s):
            return [int(text) if text.isdigit() else text.lower() for text in re.split('([0-9]+)', s)]
        
        class_cols_sorted = sorted(class_cols, key=natural_sort_key)
        
        # 重新组合所有列
        final_cols = [c for c in meta_cols if c in df.columns] + \
                     [c for c in stat_cols if c in df.columns] + \
                     class_cols_sorted
        
        df = df[final_cols]
        df = df.sort_values(by=['TID', 'Filename'])
        
        # 确保计数列为整数 (Valid_Pixel_Ratio 是 float，不转)
        # 排除非整数类型的列
        for col in df.columns:
            # 如果列名包含 Pixel_Count 或 Count，或者是 Nodata/Total/Valid Pixels，强制转为 int
            if 'Pixel' in col and 'Ratio' not in col:
                df[col] = df[col].astype(int)
            if 'Count' in col and 'Ratio' not in col: # Unique_Class_Count
                 df[col] = df[col].astype(int)

        df.to_csv(output_csv, index=False)
        print(f"\nSuccess! Results saved to: {output_csv}")
    else:
        print("\nNo data found to save.")

def main():
    parser = argparse.ArgumentParser(description="Calculate pixel counts (Wide Format) with Ratios and Class Counts.")
    
    parser.add_argument("input_dir", help="Path to the directory containing TIFF files.")
    parser.add_argument("output_csv", help="Path where the output CSV will be saved.")
    parser.add_argument("--tids", nargs='+', required=True, help="List of TIDs to search for (e.g., 36NUL 37NHD).")

    args = parser.parse_args()

    # 1. Find files
    matching_files = get_matching_files(args.input_dir, args.tids)

    if not matching_files:
        print("No matching files found.")
        return

    # 2. Process
    calculate_pixel_counts(matching_files, args.output_csv)

if __name__ == "__main__":
    main()