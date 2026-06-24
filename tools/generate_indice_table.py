#!/usr/bin/env python3
import pandas as pd
import numpy as np
import argparse
from pathlib import Path

def generate_layout_c(excel_path, output_path=None):
    excel_path = Path(excel_path)
    if not excel_path.exists():
        print(f"Error: Input file {excel_path} does not exist.")
        return

    # 1. Read different sheets from the Excel file
    xls = pd.ExcelFile(excel_path)
    sheet_names = xls.sheet_names
    
    df_pa = pd.read_excel(xls, sheet_name='Class_PA')
    df_ua = pd.read_excel(xls, sheet_name='Class_UA')
    df_sup = pd.read_excel(xls, sheet_name='Class_Support')

    # 2. Strict check: Class names and order must be exactly identical across sheets
    ignore_cols = {'Year', 'TID', 'Comparison_Group', 'Comparison_ID'}
    class_cols = [c for c in df_pa.columns if c not in ignore_cols]
    class_cols_ua = [c for c in df_ua.columns if c not in ignore_cols]
    class_cols_sup = [c for c in df_sup.columns if c not in ignore_cols]

    if class_cols != class_cols_ua or class_cols != class_cols_sup:
        raise ValueError(
            "Anomaly detected: Class names or their order are not identical across the sheets!\n"
            f"Class_PA: {class_cols}\n"
            f"Class_UA: {class_cols_ua}\n"
            f"Class_Support: {class_cols_sup}"
        )
    print(f"Verified class columns ({len(class_cols)} classes match perfectly): {class_cols}")

    # Get all unique years in the dataset
    years = sorted(df_pa['Year'].dropna().unique())
    print(f"Detected years to process: {years}")

    # Set default output path
    if output_path is None:
        output_path = excel_path.parent / f"layout_c_{excel_path.name.replace('summary_region_', '')}"
    else:
        output_path = Path(output_path)

    # 3. Process each year and save to different sheets
    from openpyxl.styles import Alignment, PatternFill, Font, Border, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont

    # Define premium color palettes and styling tokens
    header_fill = PatternFill(start_color="DCE6F1", end_color="DCE6F1", fill_type="solid") # Light Blue
    header_font = Font(name="Calibri", size=11, bold=True, color="000000") # Black
    
    tile_id_fill = PatternFill(start_color="F1F3F5", end_color="F1F3F5", fill_type="solid") # Off-white Grey
    tile_id_font = Font(name="Calibri", size=11, bold=True)

    # Define Inline Fonts for Calibri Subscript rendering
    normal_inline = InlineFont(rFont="Calibri", sz=11)
    subscript_inline = InlineFont(rFont="Calibri", sz=11, vertAlign="subscript")

    # Define thin light-gray borders for a premium, clean layout
    thin_side = Side(border_style="thin", color="D3D3D3")
    clean_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    # Value-based discrete pastel heatmap fills
    green_fill = PatternFill(start_color="D1E7DD", end_color="D1E7DD", fill_type="solid") # Outstanding: >= 90%
    blue_fill = PatternFill(start_color="E8F4F8", end_color="E8F4F8", fill_type="solid")  # Good: 80% - 90%
    yellow_fill = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid") # Moderate: 70% - 80%
    red_fill = PatternFill(start_color="F8D7DA", end_color="F8D7DA", fill_type="solid")    # Caution: < 70%

    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        for year in years:
            print(f"\nProcessing Year: {year}...")
            
            # Filter year data
            df_pa_yr = df_pa[df_pa['Year'] == year]
            df_ua_yr = df_ua[df_ua['Year'] == year]
            df_sup_yr = df_sup[df_sup['Year'] == year]

            if df_pa_yr.empty:
                print(f"  [SKIPPED] No data found for year {year}")
                continue

            tids = sorted(df_pa_yr['TID'].unique())
            rows = []

            # Reorganize data by tile ID (keep values as numeric floats/integers for conditional coloring)
            for tid in tids:
                pa_row = df_pa_yr[df_pa_yr['TID'] == tid]
                ua_row = df_ua_yr[df_ua_yr['TID'] == tid]
                sup_row = df_sup_yr[df_sup_yr['TID'] == tid]

                # Row 1: PA Row
                pa_cols = {}
                for cls in class_cols:
                    val = pa_row[cls].values[0] if not pa_row.empty else np.nan
                    if not pd.isna(val):
                        pa_cols[cls] = val * 100.0 if val <= 1.0 else val
                    else:
                        pa_cols[cls] = 0.0
                pa_dict = {'Tile ID': tid, 'Metric': 'PA (%)', **pa_cols}
                rows.append(pa_dict)

                # Row 2: UA Row
                ua_cols = {}
                for cls in class_cols:
                    val = ua_row[cls].values[0] if not ua_row.empty else np.nan
                    if not pd.isna(val):
                        ua_cols[cls] = val * 100.0 if val <= 1.0 else val
                    else:
                        ua_cols[cls] = 0.0
                ua_dict = {'Tile ID': '', 'Metric': 'UA (%)', **ua_cols}
                rows.append(ua_dict)

                # Row 3: Support Row (strictly numeric integers)
                sup_cols = {}
                for cls in class_cols:
                    val = sup_row[cls].values[0] if not sup_row.empty else np.nan
                    sup_cols[cls] = int(val) if not pd.isna(val) else 0
                sup_dict = {'Tile ID': '', 'Metric': 'Support (px)', **sup_cols}
                rows.append(sup_dict)

            # Build DataFrame with explicit columns ordering
            col_order = ['Tile ID', 'Metric'] + class_cols
            
            df_result = pd.DataFrame(rows)
            df_result = df_result[col_order]

            # 4. Write to excel sheet
            sheet_name = str(int(year)) if isinstance(year, (int, float)) else str(year)
            df_result.to_excel(writer, sheet_name=sheet_name, index=False)
            
            # 5. Programmatically Merge Cells, Apply Styling & Value-based Coloring
            ws = writer.sheets[sheet_name]
            num_rows = len(df_result)
            
            # Format header cells
            for col_idx in range(1, len(col_order) + 1):
                cell = ws.cell(row=1, column=col_idx)
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal='center', vertical='center')
                cell.border = clean_border
            
            # Merge Tile ID (Column A) 3 rows at a time (starts at row 2)
            for start_row in range(2, num_rows + 2, 3):
                end_row = min(start_row + 2, num_rows + 1)
                if start_row < end_row:
                    ws.merge_cells(start_row=start_row, start_column=1, end_row=end_row, end_column=1)
                    
                    # Apply styling and borders to all individual cells in the merged range
                    for r in range(start_row, end_row + 1):
                        cell = ws.cell(row=r, column=1)
                        cell.border = clean_border
                        cell.fill = tile_id_fill
                    
                    # Apply center-center alignment and bold font to the top cell
                    top_cell = ws.cell(row=start_row, column=1)
                    top_cell.alignment = Alignment(vertical='center', horizontal='center')
                    top_cell.font = tile_id_font

            # Apply value-based conditional fills, cell number formats, alignments and borders
            for r_idx in range(2, num_rows + 2):
                metric_val = ws.cell(row=r_idx, column=2).value
                
                # Format Metric cell (Column 2)
                metric_cell = ws.cell(row=r_idx, column=2)
                metric_cell.alignment = Alignment(horizontal='center', vertical='center')
                metric_cell.border = clean_border
                
                # Apply styles to columns 3 onwards (Class data columns)
                for col_idx in range(3, len(col_order) + 1):
                    cell = ws.cell(row=r_idx, column=col_idx)
                    val = cell.value
                    
                    # Apply basic center alignment and clean border
                    cell.alignment = Alignment(horizontal='center', vertical='center')
                    cell.border = clean_border
                    
                    if metric_val in ('PA (%)', 'UA (%)'):
                        # Number formatting: 2 decimal places float display (without % sign)
                        cell.number_format = '0.00'
                        
                        # Fetch the corresponding Support row for the same tile to check presence
                        sup_row_idx = r_idx + 2 if metric_val == 'PA (%)' else r_idx + 1
                        sup_val = ws.cell(row=sup_row_idx, column=col_idx).value
                        
                        # Only apply conditional colors if Support > 0 (otherwise accuracy is undefined/structural 0, so keep it uncolored)
                        if sup_val is not None and isinstance(sup_val, (int, float)) and sup_val > 0:
                            if val is not None and isinstance(val, (int, float)):
                                # Value is already scaled to 0-100
                                if val >= 90.0:
                                    cell.fill = green_fill
                                elif val >= 70.0:
                                    cell.fill = blue_fill
                                elif val >= 50.0:
                                    cell.fill = yellow_fill
                                else:
                                    cell.fill = red_fill
                                
                    elif metric_val == 'Support (px)':
                        # Number formatting: comma-separated integers
                        cell.number_format = '#,##0'

                # Apply Rich Text subscript formatting to Column 2 (Metric Column) at the end of cell formatting
                if metric_val == 'PA (%)':
                    metric_cell.value = CellRichText(
                        TextBlock(normal_inline, "PA"),
                        TextBlock(subscript_inline, "b"),
                        " (%)"
                    )
                elif metric_val == 'UA (%)':
                    metric_cell.value = CellRichText(
                        TextBlock(normal_inline, "UA"),
                        TextBlock(subscript_inline, "b"),
                        " (%)"
                    )

            # Auto-adjust column widths based on formatted representation
            for col in ws.columns:
                max_len = 0
                for cell in col:
                    val = cell.value
                    if val is None:
                        continue
                    
                    # Estimate length of formatted values
                    row_metric = ws.cell(row=cell.row, column=2).value
                    if row_metric in ('PA (%)', 'UA (%)') and isinstance(val, (int, float)):
                        val_str = f"{val:.2f}"
                    elif row_metric == 'Support (px)' and isinstance(val, (int, float)):
                        val_str = f"{int(val):,}"
                    else:
                        val_str = str(val)
                        
                    max_len = max(max_len, len(val_str))
                
                col_letter = get_column_letter(col[0].column)
                ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

            print(f"  [SUCCESS] Generated sheet '{sheet_name}' with value-based colors and merged cells.")

    print(f"\n\x1b[32m\u2705 Layout C multi-sheet styled workbook generated successfully: {output_path}\x1b[0m")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate Layout C merged Excel sheets from super-aggregated region summary.")
    parser.add_argument("--input", type=str, help="Input summary_region_*.xlsx file path.")
    parser.add_argument("--output", type=str, default=None, help="Output Excel file path (defaults to same folder with layout_c_ prefix).")
    args = parser.parse_args()
    
    generate_layout_c(args.input, args.output)
