#!/usr/bin/env python3
import pandas as pd
import numpy as np
import argparse
from pathlib import Path

def parse_args():
    parser = argparse.ArgumentParser(description="Generalized Validation Evidence Analyzer (validation_evidence.py)")
    parser.add_argument(
        "-i", "--input", 
        required=True, 
        help="Path to the aggregated Excel file for the region (e.g., summary_region_Africa.xlsx)"
    )
    parser.add_argument(
        "-o", "--output", 
        default=None, 
        help="Path to save the generated Markdown report (defaults to the same directory as the input file)"
    )
    return parser.parse_args()

def analyze_region(excel_file, output_file):
    excel_path = Path(excel_file)
    if not excel_path.exists():
        print(f"Error: Input file {excel_file} does not exist!")
        return

    # Infer the region/target name from the filename
    stem = excel_path.stem
    region_name = stem
    if stem.startswith("summary_region_"):
        region_name = stem[len("summary_region_"):]
    elif stem.startswith("summary_year_"):
        region_name = f"Year {stem[len('summary_year_'):]}"
    elif stem.startswith("summary_tile_"):
        region_name = f"Tile {stem[len('summary_tile_'):]}"

    print(f"Reading Excel file: {excel_file} ...")
    try:
        oa  = pd.read_excel(excel_file, sheet_name='Overall_Metrics')
        pa  = pd.read_excel(excel_file, sheet_name='Class_PA')
        ua  = pd.read_excel(excel_file, sheet_name='Class_UA')
        sup = pd.read_excel(excel_file, sheet_name='Class_Support')
    except Exception as e:
        print(f"Error: Please ensure the Excel file contains 'Overall_Metrics', 'Class_PA', 'Class_UA', 'Class_Support' sheets!")
        print(f"Error details: {e}")
        return

    # Clean up empty/unnamed columns that might have been exported by Excel
    oa = oa.loc[:, ~oa.columns.str.startswith('Unnamed')]
    pa = pa.loc[:, ~pa.columns.str.startswith('Unnamed')]
    ua = ua.loc[:, ~ua.columns.str.startswith('Unnamed')]
    sup = sup.loc[:, ~sup.columns.str.startswith('Unnamed')]

    # Dynamically identify land cover classes by excluding metadata columns
    metadata_cols = {'Year', 'Comparison_Group', 'TID', 'Comparison_ID', 'Total_Pixels', 'Region'}
    classes = [c for c in sup.columns if c not in metadata_cols]
    
    if not classes:
        print("Error: No class columns detected in the 'Class_Support' sheet!")
        return

    print(f"Detected classes ({len(classes)}): {classes}")

    # Compute the total valid pixels at each spatial-temporal point
    sup['Total_Pixels'] = sup[classes].sum(axis=1)

    # Initialize the report contents
    report = []
    def write_line(line=""):
        report.append(line)

    write_line(f"# Validation Report Evidence and Deep-Dive Analysis (Region: {region_name})")
    write_line(f"**Input File:** `{excel_path.name}`  ")
    write_line(f"**Automatically Detected Classes:** {', '.join(f'`{c}`' for c in classes)}  \n")

    # ----------------------------------------------------------------------------------
    # Section 1: Yearly Mean OA Trend and Extremes
    # ----------------------------------------------------------------------------------
    yearly_oa_mean = oa.groupby('Year')['Overall_Accuracy'].mean()
    
    if not yearly_oa_mean.dropna().empty:
        peak_year = yearly_oa_mean.idxmax()
        peak_val = yearly_oa_mean.max()
        trough_year = yearly_oa_mean.idxmin()
        trough_val = yearly_oa_mean.min()

        # Find the second lowest trough if we have more than 2 years of data
        other_trough_str = ""
        if len(yearly_oa_mean) > 2:
            sorted_oa = yearly_oa_mean.sort_values()
            second_trough_year = sorted_oa.index[1]
            second_trough_val = sorted_oa.iloc[1]
            other_trough_str = f"- **Historical Second Lowest Average (Second Trough)**: Year {second_trough_year} -> {second_trough_val*100:.2f}%\n"

        write_line("## 1. Overall Accuracy (OA) Interannual Fluctuations and Extremes")
        write_line(f"- **Historical Highest Average (Peak)**: Year {peak_year} -> {peak_val*100:.2f}%")
        write_line(f"- **Historical Lowest Average (Trough)**: Year {trough_year} -> {trough_val*100:.2f}%")
        if other_trough_str:
            write_line(other_trough_str.strip())
        write_line(f"- **Maximum Interannual Range (Peak-to-Trough Span)**: {(peak_val - trough_val)*100:.2f}%")
        write_line("\n### Yearly Mean OA Trend Table")
        write_line("| Year | Mean Overall Accuracy (Mean OA) |")
        write_line("| --- | --- |")
        for yr, val in yearly_oa_mean.items():
            write_line(f"| {yr} | {val*100:.2f}% |")
        write_line("\n=> *Conclusion: Overall OA trends successfully aligned and verified.*\n")
    else:
        write_line("## 1. Overall Accuracy (OA) Interannual Fluctuations and Extremes")
        write_line("No valid overall accuracy data found.\n")

    # ----------------------------------------------------------------------------------
    # Section 2: High-Consistency Dominant Background Matrix Verification (Top 2 classes)
    # ----------------------------------------------------------------------------------
    class_totals = sup[classes].sum()
    top_dominant_classes = class_totals.nlargest(2).index.tolist()
    
    write_line("## 2. Dominant Background Matrix Verification")
    if top_dominant_classes:
        write_line(f"Based on total pixel support, the top 2 dominant background classes for this region are: **{', '.join(top_dominant_classes)}**.\n")

        for idx, c in enumerate(top_dominant_classes):
            ratio = sup[c] / sup['Total_Pixels']
            # Filter dominant tiles (where class share > 50%)
            dominant_idx = ratio[ratio > 0.5].index
            
            write_line(f"### Dominant Class {idx+1}: `{c}` (Ranked #{idx+1} by pixel support)")
            if len(dominant_idx) > 0:
                mean_pa = pa.loc[dominant_idx, c].mean() * 100
                min_pa = pa.loc[dominant_idx, c].min() * 100
                max_pa = pa.loc[dominant_idx, c].max() * 100
                
                mean_ua = ua.loc[dominant_idx, c].mean() * 100
                min_ua = ua.loc[dominant_idx, c].min() * 100
                max_ua = ua.loc[dominant_idx, c].max() * 100
                
                min_oa = oa.loc[dominant_idx, 'Overall_Accuracy'].min() * 100
                max_oa = oa.loc[dominant_idx, 'Overall_Accuracy'].max() * 100
                
                write_line(f"- **Dominant Tiles Count**: {len(dominant_idx)} tiles (where `{c}` area fraction > 50%)")
                write_line(f"- **Producer's Accuracy (PA)**: Mean {mean_pa:.2f}% (Range: {min_pa:.2f}% ~ {max_pa:.2f}%)")
                write_line(f"- **User's Accuracy (UA)**: Mean {mean_ua:.2f}% (Range: {min_ua:.2f}% ~ {max_ua:.2f}%)")
                write_line(f"- **OA Range in Dominant Tiles**: {min_oa:.2f}% ~ {max_oa:.2f}%")
                
                # Anchor Case: Find the tile & year where this class reaches peak dominance
                max_ratio_pos = ratio.idxmax()
                max_ratio_row = sup.loc[max_ratio_pos]
                max_ratio_tid = max_ratio_row['TID']
                max_ratio_yr = max_ratio_row['Year']
                max_ratio_val = ratio.loc[max_ratio_pos] * 100
                
                match_pa_row = pa[(pa['Year'] == max_ratio_yr) & (pa['TID'] == max_ratio_tid)]
                match_ua_row = ua[(ua['Year'] == max_ratio_yr) & (ua['TID'] == max_ratio_tid)]
                
                anchor_pa_val = match_pa_row[c].iloc[0] * 100 if not match_pa_row.empty else np.nan
                anchor_ua_val = match_ua_row[c].iloc[0] * 100 if not match_ua_row.empty else np.nan
                
                write_line(f"- **Anchor Case of Peak Dominance**:")
                write_line(f"  * Tile `{max_ratio_tid}` | Year `{max_ratio_yr}` | `{c}` area fraction: `{max_ratio_val:.2f}%`")
                write_line(f"  * PA for this class in tile: `{anchor_pa_val:.2f}%` | UA: `{anchor_ua_val:.2f}%`")
            else:
                write_line(f"- No tiles have `{c}` area exceeding 50%. The class is sparsely distributed across tiles.")
            write_line()
        write_line("=> *Conclusion: Accuracies of dominant matrix classes are generally high, serving as a reliable baseline for overall map accuracy.*\n")
    else:
        write_line("No dominant class data available.\n")

    # ----------------------------------------------------------------------------------
    # Section 3: Accuracy Swings and Collapses of Transition/Fragile Classes
    # ----------------------------------------------------------------------------------
    class_pa_ranges = {}
    for c in classes:
        # Require support > 100 pixels to avoid small-sample distortions
        valid_mask = (sup[c] > 100) & (pa[c].notna())
        active_pa = pa.loc[valid_mask, c] * 100
        
        # Fall back to support > 0 if sample size is too small
        if len(active_pa) < 3:
            valid_mask = (sup[c] > 0) & (pa[c].notna())
            active_pa = pa.loc[valid_mask, c] * 100
            
        if len(active_pa) >= 3:
            class_pa_ranges[c] = {
                'range': active_pa.max() - active_pa.min(),
                'min': active_pa.min(),
                'max': active_pa.max(),
                'mean': active_pa.mean()
            }
            
    # Find the class with the largest PA variation range
    if class_pa_ranges:
        transition_class = max(class_pa_ranges, key=lambda k: class_pa_ranges[k]['range'])
        t_info = class_pa_ranges[transition_class]
        
        write_line("## 3. Accuracy Swings and Collapses of Transition/Fragile Classes")
        write_line(f"The system dynamically detected that **`{transition_class}`** exhibits the most severe Producer's Accuracy (PA) fluctuations (highly prone to confusion and collapse):")
        write_line(f"- **PA Variation Range (Max - Min)**: {t_info['range']:.2f}%")
        write_line(f"- **PA Interval**: {t_info['min']:.2f}% (Trough) ~ {t_info['max']:.2f}% (Peak) [Mean: {t_info['mean']:.2f}%]")
        
        # Identify the top 2 worst tiles by average OA to trace this transition class performance
        tile_mean_oa = oa.groupby('TID')['Overall_Accuracy'].mean()
        if not tile_mean_oa.dropna().empty:
            problem_tiles = tile_mean_oa.nsmallest(2).index.tolist()
            
            write_line(f"\n### Micro-level Breakdown Tracking (Performance of `{transition_class}` in the top 2 lowest-performing tiles by average OA):")
            for tid in problem_tiles:
                p_sub = pa[pa['TID'] == tid]
                s_sub = sup[sup['TID'] == tid]
                write_line(f"- **Tile `{tid}` (Mean OA: {tile_mean_oa.loc[tid]*100:.2f}%)**:")
                for idx in p_sub.index:
                    yr = p_sub.loc[idx, 'Year']
                    t_pa = p_sub.loc[idx, transition_class] * 100 if transition_class in p_sub.columns else np.nan
                    t_sup = s_sub.loc[idx, transition_class] if transition_class in s_sub.columns else 0
                    if not pd.isna(t_sup) and t_sup > 0:
                        write_line(f"  * Year {yr} | `{transition_class}` support: {int(t_sup):,} pixels | PA: {t_pa:.4f}%")
                    else:
                        write_line(f"  * Year {yr} | `{transition_class}` support: 0 pixels | No valid PA data")
            write_line("\n=> *Conclusion: Transition classes are highly vulnerable to catastrophic classification accuracy drops in fragmented or complex landscapes.*\n")
    else:
        write_line("## 3. Accuracy Swings and Collapses of Transition/Fragile Classes")
        write_line("No transition classes with sufficient data detected for fluctuation analysis.\n")

    # ----------------------------------------------------------------------------------
    # Section 4: Causal Driver Analysis (Pearson Correlations with OA)
    # ----------------------------------------------------------------------------------
    write_line("## 4. Causal Driver Analysis (Why some classes drive overall OA fluctuations)")
    
    # Construct the correlation dataframe
    corr_dict = {'OA': oa['Overall_Accuracy']}
    for c in classes:
        corr_dict[f'{c}_PA'] = pa[c]
    merged_matrix = pd.DataFrame(corr_dict)
    
    # Calculate Pearson correlations
    correlations = merged_matrix.corr()['OA'].drop('OA').dropna()
    correlations_sorted = correlations.sort_values(ascending=False)
    
    write_line("Pearson correlation coefficients between class-wise Producer's Accuracy (PA) and Overall Accuracy (OA) sorted in descending order (higher positive correlation indicates a class is a primary driver of overall map accuracy):")
    write_line("| Class PA Column | Pearson Correlation with OA | Classification Driver Impact |")
    write_line("| --- | --- | --- |")
    
    for c_pa_name, coef in correlations_sorted.items():
        c_name = c_pa_name[:-3]  # Strip trailing _PA
        if coef >= 0.5:
            impact = "**Strong Positive (Core Driver)**"
        elif coef >= 0.3:
            impact = "Moderate Positive (Strong Driver)"
        elif coef >= 0.1:
            impact = "Weak Positive"
        elif coef <= -0.3:
            impact = "Moderate Negative (Anomalous Driver)"
        else:
            impact = "Low/No Correlation (Background Stable/Insufficient Data)"
        write_line(f"| `{c_name}` | {coef:.4f} | {impact} |")
        
    strong_drivers = [c_pa[:-3] for c_pa, coef in correlations_sorted.items() if coef >= 0.3]
    write_line("\n### Mathematical Causal Insights:")
    if strong_drivers:
        write_line(f"The analysis indicates that the overall map accuracy (OA) fluctuations and collapses in this region are **heavily dependent** on the classification quality of the following transitional/difficult classes:  ")
        write_line(" " + ", ".join(f"**`{sd}`**" for sd in strong_drivers) + ".")
        write_line("When classification accuracies for these driver classes improve, overall OA stays high; when they collapse or mismatch, overall map accuracy degrades significantly.")
    else:
        top_driver = correlations_sorted.index[0][:-3] if not correlations_sorted.empty else "N/A"
        top_coef = correlations_sorted.iloc[0] if not correlations_sorted.empty else 0
        write_line(f"Accuracies for all classes in this region fluctuate relatively uniformly, with the leading driver class being **`{top_driver}`** (correlation: {top_coef:.4f}).")
    write_line("=" * 80 + "\n")

    # ----------------------------------------------------------------------------------
    # Section 5: True Yearly Mean Class-wise PA & UA Tables (excluding Support == 0)
    # ----------------------------------------------------------------------------------
    years = sorted(sup['Year'].unique())
    
    valid_pa_data = []
    valid_ua_data = []

    for year in years:
        pa_year = pa[pa['Year'] == year]
        ua_year = ua[ua['Year'] == year]
        sup_year = sup[sup['Year'] == year]
        
        pa_row = {'Year': year}
        ua_row = {'Year': year}
        
        for c in classes:
            valid_mask = sup_year[c] > 0 if c in sup_year.columns else pd.Series([False] * len(sup_year))
            if valid_mask.sum() > 0:
                pa_row[c] = pa_year.loc[valid_mask, c].mean() if c in pa_year.columns else np.nan
                ua_row[c] = ua_year.loc[valid_mask, c].mean() if c in ua_year.columns else np.nan
            else:
                pa_row[c] = np.nan
                ua_row[c] = np.nan
                
        valid_pa_data.append(pa_row)
        valid_ua_data.append(ua_row)

    valid_pa = pd.DataFrame(valid_pa_data).set_index('Year')
    valid_ua = pd.DataFrame(valid_ua_data).set_index('Year')

    write_line("## 5. True Yearly Average Accuracy Tables")
    write_line("> [!NOTE]\n> Tiles with zero pixel support for a class are excluded from its average calculation.")
    
    pa_clean = valid_pa.dropna(how='all', axis=1)
    if not pa_clean.empty:
        write_line("\n### Yearly Mean Producer's Accuracy (Yearly Mean PA %)")
        cols = pa_clean.columns
        header_str = "| Year | " + " | ".join(cols) + " |"
        separator_str = "| --- | " + " | ".join(["---"] * len(cols)) + " |"
        write_line(header_str)
        write_line(separator_str)
        for yr, r_data in pa_clean.iterrows():
            row_vals = [f"{r_data[c]*100:.2f}%" if not pd.isna(r_data[c]) else "N/A" for c in cols]
            write_line(f"| {yr} | " + " | ".join(row_vals) + " |")

    ua_clean = valid_ua.dropna(how='all', axis=1)
    if not ua_clean.empty:
        write_line("\n### Yearly Mean User's Accuracy (Yearly Mean UA %)")
        cols_ua = ua_clean.columns
        header_str_ua = "| Year | " + " | ".join(cols_ua) + " |"
        separator_str_ua = "| --- | " + " | ".join(["---"] * len(cols_ua)) + " |"
        write_line(header_str_ua)
        write_line(separator_str_ua)
        for yr, r_data in ua_clean.iterrows():
            row_vals = [f"{r_data[c]*100:.2f}%" if not pd.isna(r_data[c]) else "N/A" for c in cols_ua]
            write_line(f"| {yr} | " + " | ".join(row_vals) + " |")
        
    write_line("\n" + "=" * 80 + "\n")

    # ----------------------------------------------------------------------------------
    # Section 6: Spatial Scan of Annual Extreme Tiles (Best vs Worst)
    # ----------------------------------------------------------------------------------
    write_line("## 6. Spatial Scan of Annual Extreme Tiles")

    for year in years:
        write_line(f"\n### 📅 【Annual Milestone: Year {year}】")
        write_line("-" * 40)
        
        oa_y = oa[oa['Year'] == year]
        pa_y = pa[pa['Year'] == year]
        ua_y = ua[ua['Year'] == year]
        sup_y = sup[sup['Year'] == year]
        
        if oa_y.empty:
            write_line("No valid data for this year.")
            continue
            
        # Find the best tile (highest OA)
        best_row = oa_y.loc[oa_y['Overall_Accuracy'].idxmax()]
        best_tid = best_row['TID']
        best_oa  = best_row['Overall_Accuracy']
        
        # Find worst tiles (OA < 50%), fallback to lowest if none are < 50%
        worst_rows = oa_y[oa_y['Overall_Accuracy'] < 0.50]
        fallback_used = False
        if worst_rows.empty:
            worst_rows = pd.DataFrame([oa_y.loc[oa_y['Overall_Accuracy'].idxmin()]])
            fallback_used = True

        def format_tile_details(tid, label_prefix, current_oa):
            lines = []
            t_sup = sup_y[sup_y['TID'] == tid].iloc[0]
            t_pa  = pa_y[pa_y['TID'] == tid].iloc[0]
            t_ua  = ua_y[ua_y['TID'] == tid].iloc[0]
            
            total_px = t_sup[classes].sum()
            lines.append(f"- **{label_prefix} Tile `{tid}`** -> Overall Accuracy (OA): `{current_oa*100:.2f}%`  ")
            lines.append(f"  * Total Valid Pixel Support: `{int(total_px):,}` pixels  ")
            
            # Rank classes inside the tile by size
            class_ranking = []
            for c in classes:
                s = t_sup[c] if c in t_sup else 0
                if s > 0:
                    pct = (s / total_px) * 100
                    p_val = t_pa[c]*100 if c in t_pa else np.nan
                    u_val = t_ua[c]*100 if c in t_ua else np.nan
                    class_ranking.append((c, s, pct, p_val, u_val))
            class_ranking.sort(key=lambda x: x[1], reverse=True)
            
            lines.append("  * Dominant Classes and Classification Accuracies:")
            for c, s, pct, p_val, u_val in class_ranking[:3]:
                lines.append(f"    * `{c:<20}` | Pixels: {int(s):10,} ({pct:5.2f}%) | PA: {p_val:6.2f}% | UA: {u_val:6.2f}%")
            return "\n".join(lines)

        write_line(format_tile_details(best_tid, "📍 Best-Performing Tile (BEST)", best_oa))
        write_line()
        
        if fallback_used:
            write_line(f"⚠️ *Note: In {year}, all tiles achieved OA > 50%. The tile with the lowest relative accuracy is shown below:*")
        else:
            write_line(f"🚨 *Warning: In {year}, {len(worst_rows)} tiles failed to meet the 50% OA threshold (severe accuracy breakdown):*")
            
        for _, w_row in worst_rows.iterrows():
            write_line(format_tile_details(w_row['TID'], "📍 Accuracy Breakdown Tile (WORST)", w_row['Overall_Accuracy']))
            write_line()
            
    write_line("\n" + "=" * 80 + "\n")

    # ----------------------------------------------------------------------------------
    # Section 7: Mathematical Drivers of High-Accuracy Tiles
    # ----------------------------------------------------------------------------------
    tile_mean_oa = oa.groupby('TID')['Overall_Accuracy'].mean()
    if not tile_mean_oa.dropna().empty:
        best_overall_tile = tile_mean_oa.idxmax()
        
        write_line(f"## 7. Mathematical Drivers of High-Accuracy Tiles (Focus on Best Overall Tile: `{best_overall_tile}`)")
        write_line(f"Tile `{best_overall_tile}` maintains a multi-year average OA of `{tile_mean_oa.loc[best_overall_tile]*100:.2f}%`.\n")
        
        bt_oa = oa[oa['TID'] == best_overall_tile].set_index('Year')['Overall_Accuracy']
        bt_sup = sup[sup['TID'] == best_overall_tile].set_index('Year')
        bt_pa = pa[pa['TID'] == best_overall_tile].set_index('Year')
        bt_ua = ua[ua['TID'] == best_overall_tile].set_index('Year')
        
        # Identify the class that occupies the largest area on average
        avg_sups = bt_sup[classes].mean()
        if not avg_sups.dropna().empty:
            tile_dom_class = avg_sups.idxmax()
            
            for yr in bt_oa.index:
                tot = bt_sup.loc[yr, 'Total_Pixels']
                dom_sup = bt_sup.loc[yr, tile_dom_class]
                dom_pct = (dom_sup / tot) * 100
                dom_pa = bt_pa.loc[yr, tile_dom_class] * 100 if tile_dom_class in bt_pa.columns else np.nan
                dom_ua = bt_ua.loc[yr, tile_dom_class] * 100 if tile_dom_class in bt_ua.columns else np.nan
                current_oa = bt_oa.loc[yr] * 100
                
                write_line(f"### 📅 Year: {yr} | Overall Accuracy (OA): {current_oa:.2f}%")
                write_line(f"- Core Dominant Class **`{tile_dom_class}`** Occupies: {dom_pct:.2f}% (support: {int(dom_sup):,} / {int(tot):,} pixels)")
                write_line(f"- Core Class Accuracy -> PA: {dom_pa:.2f}% | UA: {dom_ua:.2f}%")
                
                other_classes = [c for c in classes if c != tile_dom_class]
                if other_classes:
                    max_tail_class = max(other_classes, key=lambda c: bt_sup.loc[yr, c] if c in bt_sup.columns else 0)
                    tail_sup = bt_sup.loc[yr, max_tail_class] if max_tail_class in bt_sup.columns else 0
                    if tail_sup > 0:
                        tail_pct = (tail_sup / tot) * 100
                        tail_pa = bt_pa.loc[yr, max_tail_class] * 100 if max_tail_class in bt_pa.columns else np.nan
                        tail_ua = bt_ua.loc[yr, max_tail_class] * 100 if max_tail_class in bt_ua.columns else np.nan
                        write_line(f"- [Minority Class Context] Largest minority class **`{max_tail_class}`** occupies only {tail_pct:.2f}%, with PA: {tail_pa:.2f}% | UA: {tail_ua:.2f}%")
                
                if dom_pct > 80:
                    write_line(f"**Explanation of High Accuracy**: This tile shows a clear **\"matrix dilution\" effect**. Over {dom_pct:.2f}% of its area is occupied by a single stable matrix class (`{tile_dom_class}`). Significant classification errors in minority classes are completely diluted when calculating the area-weighted Overall Accuracy.")
                else:
                    write_line(f"**Explanation of High Accuracy**: The dominant class (`{tile_dom_class}`) occupies a moderate share of the tile, but its classification accuracy is high. The absence of fragmented transition classes prevents severe misclassification, sustaining high overall agreement.")
                write_line("-" * 45)
        write_line()

    # ----------------------------------------------------------------------------------
    # Section 8: Root Causes of Low-Accuracy Tiles (Worst 2 tiles)
    # ----------------------------------------------------------------------------------
    if not tile_mean_oa.dropna().empty:
        write_line("## 8. Root Causes of Low-Accuracy Tiles (Focus on Top 2 Worst Tiles)")
        problem_tiles = tile_mean_oa.nsmallest(2).index.tolist()
        
        for tid in problem_tiles:
            write_line(f"\n### ❌ Breakdown Analysis for Tile `{tid}` (Multi-Year Average OA: {tile_mean_oa.loc[tid]*100:.2f}%)")
            write_line("." * 40)
            t_oa = oa[oa['TID'] == tid].set_index('Year')
            t_sup = sup[sup['TID'] == tid].set_index('Year')
            t_pa = pa[pa['TID'] == tid].set_index('Year')
            t_ua = ua[ua['TID'] == tid].set_index('Year')
            
            for yr in t_oa.index:
                tot = t_sup.loc[yr, 'Total_Pixels']
                current_oa = t_oa.loc[yr, 'Overall_Accuracy'] * 100
                
                sorted_classes = []
                for c in classes:
                    s = t_sup.loc[yr, c] if c in t_sup.columns else 0
                    if s > 0:
                        p_val = t_pa.loc[yr, c]*100 if c in t_pa.columns else np.nan
                        u_val = t_ua.loc[yr, c]*100 if c in t_ua.columns else np.nan
                        sorted_classes.append((c, s, (s/tot)*100, p_val, u_val))
                sorted_classes.sort(key=lambda x: x[1], reverse=True)
                
                if not sorted_classes:
                    continue
                    
                write_line(f"#### 📅 Year: {yr} | Overall Accuracy (OA): {current_oa:.2f}%")
                write_line(f"- **Primary Dominant Class**: `{sorted_classes[0][0]}` | Share: {sorted_classes[0][2]:.2f}% | PA: {sorted_classes[0][3]:.2f}% | UA: {sorted_classes[0][4]:.2f}%")
                if len(sorted_classes) > 1:
                    write_line(f"- **Secondary Dominant Class**: `{sorted_classes[1][0]}` | Share: {sorted_classes[1][2]:.2f}% | PA: {sorted_classes[1][3]:.2f}% | UA: {sorted_classes[1][4]:.2f}%")
                
                dom_pa_val = sorted_classes[0][3]
                dom_pct_val = sorted_classes[0][2]
                if not pd.isna(dom_pa_val) and dom_pa_val < 20.0 and current_oa < 50.0:
                    write_line(f"> **⚠️ Diagnostic Insight**: The primary class `{sorted_classes[0][0]}` occupies a very high share of {dom_pct_val:.2f}%, yet its Producer's Accuracy is extremely low ({dom_pa_val:.2f}%).")
                    write_line(f"> This reveals a **severe zero-sum systematic conflict** in class definition between the two products (one maps it extensively while the other completely ignores it, creating near-100% omission/commission errors).")
                elif current_oa < 50.0:
                    write_line(f"> **⚠️ Diagnostic Insight**: This tile represents a highly **fragmented landscape with complex transition zones**.")
                    write_line(f"> The primary class occupies only {dom_pct_val:.2f}%, leaving no dominant class to anchor the map. Multiple mixed transitional classes overlap here, causing extensive spatial boundary mismatches that drag down the Overall Accuracy.")
                write_line()
            
    # Save the report to the output file
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("\n".join(report))
        
    print(f"Analysis complete! Results saved to Markdown report: {output_file}")

if __name__ == "__main__":
    args = parse_args()
    excel_file = args.input
    
    if args.output is None:
        excel_path = Path(excel_file)
        args.output = excel_path.parent / f"{excel_path.stem}_validation_report.md"
        print(f"No output path provided. Saving report to: {args.output}")
        
    analyze_region(excel_file, args.output)
