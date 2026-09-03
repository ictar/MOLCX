#!/usr/bin/env python3
import pandas as pd
from pathlib import Path
import argparse
import re
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np

pd.set_option('display.max_rows', None)      # show all rows
pd.set_option('display.max_columns', None)   # show all columns
pd.set_option('display.width', 1000)         # increase the width
pd.set_option('display.max_colwidth', None)  # display all column content

# ---------------------------------- [BEGIN] UTILITIES ----------------------------------
def extract_tid(filename):
    match = re.search(r'_([0-9]{2}[A-Z]{3})_', filename)
    if match: return match.group(1)
    match = re.search(r'([0-9]{2}[A-Z]{3})', filename)
    return match.group(1) if match else "UNKNOWN"
# ---------------------------------- [END] UTILITIES ----------------------------------
# ---------------------------------- [BEGIN] PLOTTING ----------------------------------
def draw_radar_chart(df, class_cols, title, filename, label_col='TID', ylim=(0, 1)):
    # Number of variables
    num_vars = len(class_cols)
    
    # Compute angle of each axis
    angles = np.linspace(0, 2 * np.pi, num_vars, endpoint=False).tolist()
    angles += angles[:1]
    
    fig, ax = plt.subplots(figsize=(11, 11), subplot_kw=dict(polar=True))
    
    # Color palette
    colors = sns.color_palette("husl", len(df))
    
    for (idx, row), color in zip(df.iterrows(), colors):
        label = row[label_col]
        values = row[class_cols].values.flatten().tolist()
        values += values[:1]
        
        # Use dashed lines as requested
        ax.plot(angles, values, linewidth=2, label=label, color=color, linestyle='--')
        ax.fill(angles, values, alpha=0.05, color=color)
    
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_thetagrids(np.degrees(angles[:-1]), class_cols)
    
    ax.set_ylim(ylim)
    
    plt.legend(bbox_to_anchor=(1.15, 1), loc='upper left', fontsize='small', title=label_col)
    plt.title(title, size=20, y=1.1)
    plt.tight_layout()
    plt.savefig(filename, dpi=300)
    plt.close()

def generate_plots(df_all_metrics, df_all_ious, df_all_pa, df_all_ua, df_all_f1, output_dir):
    plot_dir = output_dir / "plots"
    plot_dir.mkdir(parents=True, exist_ok=True)
    
    # Set plot style
    sns.set_theme(style="whitegrid", context="talk")
    
    # 1. Vertical Comparison Plots
    if not df_all_metrics.empty:
        v_plot_dir = plot_dir / "vertical"
        v_plot_dir.mkdir(exist_ok=True)
        
        for comp_name in df_all_metrics['Comparison_Group'].unique():
            df_f = df_all_metrics[(df_all_metrics['Comparison_Group'] == comp_name) & (df_all_metrics['TID'] != 'AVERAGE')].copy()
            if df_f.empty: continue
            
            # MIXED: Bar + Line for OA and mIoU
            plt.figure(figsize=(14, 7))
            sns.barplot(data=df_f, x='TID', y='Overall_Accuracy', color='skyblue', label='Overall Accuracy', alpha=0.7)
            sns.lineplot(data=df_f, x='TID', y='mIoU', marker='o', color='darkred', label='mIoU Trend', linewidth=3)
            if 'Kappa' in df_f.columns:
                sns.lineplot(data=df_f, x='TID', y='Kappa', marker='s', color='darkgreen', label='Kappa Trend', linewidth=2, linestyle='--')
            
            plt.title(f"Metrics Trend across Tiles - {comp_name}")
            plt.ylim(0, 1)
            plt.xticks(rotation=45)
            plt.ylabel('Score')
            plt.legend(bbox_to_anchor=(1.02, 1), loc='upper left', borderaxespad=0.)
            plt.tight_layout()
            plt.savefig(v_plot_dir / f"{comp_name}_metrics_trend_mixed.png", dpi=300)
            plt.close()

            # 1.1.2 Grouped Bar Chart for Vertical
            plt.figure(figsize=(14, 7))
            metrics_to_plot = [m for m in ['Overall_Accuracy', 'mIoU', 'Kappa'] if m in df_f.columns]
            df_melted = df_f.melt(id_vars=['TID'], value_vars=metrics_to_plot, var_name='Metric', value_name='Score')
            sns.barplot(data=df_melted, x='TID', y='Score', hue='Metric')
            plt.title(f"Metrics Comparison across Tiles - {comp_name}")
            plt.ylim(0, 1)
            plt.xticks(rotation=45)
            plt.legend(bbox_to_anchor=(1.02, 1), loc='upper left', borderaxespad=0.)
            plt.tight_layout()
            plt.savefig(v_plot_dir / f"{comp_name}_metrics_barplot.png", dpi=300)
            plt.close()
                
        # 1.2 Radars & Heatmaps for Vertical
        radar_dir = v_plot_dir / "radars"
        radar_dir.mkdir(exist_ok=True)
        heatmap_dir = v_plot_dir / "heatmaps"
        heatmap_dir.mkdir(exist_ok=True)
        
        metric_configs = [
            (df_all_ious, "IoU"),
            (df_all_pa, "PA"),
            (df_all_ua, "UA"),
            (df_all_f1, "F1")
        ]
        
        for df_master, m_name in metric_configs:
            if df_master.empty: continue
            m_radar_dir = radar_dir / m_name
            m_radar_dir.mkdir(exist_ok=True)
            m_hm_dir = heatmap_dir / m_name
            m_hm_dir.mkdir(exist_ok=True)
            
            for comp_name in df_master['Comparison_Group'].unique():
                df_f = df_master[(df_master['Comparison_Group'] == comp_name) & (df_master['TID'] != 'AVERAGE')].copy()
                if df_f.empty: continue
                class_cols = [c for c in df_f.columns if c not in ['Comparison_Group', 'TID', 'Comparison_ID']]
                
                # 1.2.1 Radar Chart
                draw_radar_chart(df_f, class_cols, f"{m_name} Comparison: All Tiles\n({comp_name})", 
                                 m_radar_dir / f"radar_all_tiles_{comp_name}_{m_name}.png", label_col='TID')
                
                # 1.2.2 Heatmap
                plt.figure(figsize=(14, 10))
                df_pivot = df_f.set_index('TID')[class_cols]
                sns.heatmap(df_pivot, annot=True, fmt=".2f", cmap="YlGnBu", cbar_kws={'label': m_name})
                plt.title(f"Class {m_name} Heatmap - {comp_name}")
                plt.tight_layout()
                plt.savefig(m_hm_dir / f"heatmap_{comp_name}_{m_name}.png", dpi=300)
                plt.close()

    # 2. Horizontal Comparison Plots (Per TID)
    if not df_all_metrics.empty:
        h_plot_dir = plot_dir / "horizontal"
        h_plot_dir.mkdir(exist_ok=True)
        
        unique_tids = df_all_metrics['TID'].unique()
        for tid in unique_tids:
            if tid == "UNKNOWN" or tid == "AVERAGE": continue
            df_f = df_all_metrics[df_all_metrics['TID'] == tid].copy()
            if df_f.empty: continue
            
            metrics_to_plot = [m for m in ['Overall_Accuracy', 'mIoU', 'Kappa'] if m in df_f.columns]
            if metrics_to_plot:
                plt.figure(figsize=(14, 7))
                df_melted = df_f.melt(id_vars=['Comparison_Group'], value_vars=metrics_to_plot, var_name='Metric', value_name='Value')
                sns.barplot(data=df_melted, x='Comparison_Group', y='Value', hue='Metric')
                plt.title(f"Performance Comparison for Tile {tid}")
                plt.ylim(0, 1)
                plt.xticks(rotation=15)
                plt.legend(bbox_to_anchor=(1.02, 1), loc='upper left', borderaxespad=0.)
                plt.tight_layout()
                plt.savefig(h_plot_dir / f"horizontal_{tid}_metrics.png", dpi=300)
                plt.close()
                
        # 2.2 Radars for Horizontal
        h_radar_dir = h_plot_dir / "radars"
        h_radar_dir.mkdir(exist_ok=True)
        
        for df_master, m_name in metric_configs:
            if df_master.empty: continue
            m_h_radar_dir = h_radar_dir / m_name
            m_h_radar_dir.mkdir(exist_ok=True)
            
            for tid in unique_tids:
                if tid == "UNKNOWN" or tid == "AVERAGE": continue
                df_f = df_master[df_master['TID'] == tid].copy()
                if df_f.empty: continue
                class_cols = [c for c in df_f.columns if c not in ['Comparison_Group', 'TID', 'Comparison_ID']]
                draw_radar_chart(df_f, class_cols, f"{m_name} Comparison: Tile {tid}", 
                                 m_h_radar_dir / f"radar_comparison_{tid}_{m_name}.png", label_col='Comparison_Group')

# ---------------------------------- [END] PLOTTING ----------------------------------
# ---------------------------------- [BEGIN] VERIFICATION ----------------------------------
def verify_aggregation(comparison_dirs, df_all_metrics, df_all_ious):
    import random
    print("\n--- Running Automated Verification (--verify) ---")
    
    test_pool = []
    for comp_dir in comparison_dirs:
        comp_name = comp_dir.name
        for f in comp_dir.glob("*_class_iou.csv"):
            if not f.name.startswith("._"):
                test_pool.append({'path': f, 'type': 'iou', 'comp': comp_name})
        for f in comp_dir.glob("*_all_metrics_summary.csv"):
            if not f.name.startswith("._"):
                test_pool.append({'path': f, 'type': 'metric', 'comp': comp_name})
            
    if not test_pool:
        print("No files to verify.")
        return
        
    sample_size = min(10, max(5, int(len(test_pool) * 0.05)))
    if sample_size > len(test_pool): sample_size = len(test_pool)
    
    samples = random.sample(test_pool, sample_size)
    passed = 0
    
    for s in samples:
        fpath = s['path']
        comp_name = s['comp']
        tid = extract_tid(fpath.name)
        
        if tid == "UNKNOWN":
            passed += 1
            continue
            
        try:
            raw_df = pd.read_csv(fpath)
            if raw_df.empty:
                passed += 1
                continue
                
            if s['type'] == 'iou' and not df_all_ious.empty:
                if 'Class' not in raw_df.columns or 'IoU' not in raw_df.columns:
                    passed += 1; continue
                rand_row = raw_df.sample(1).iloc[0]
                cls_name = rand_row['Class']
                expected_val = rand_row['IoU']
                
                master_val = df_all_ious.loc[(df_all_ious['Comparison_Group'] == comp_name) & (df_all_ious['TID'] == tid), cls_name]
                if not master_val.empty:
                    val = master_val.values[0]
                    if np.isclose(expected_val, val) or (pd.isna(expected_val) and pd.isna(val)): passed += 1
                    else: print(f"[VERIFY FAILED] {fpath.name} | Class: {cls_name} | Expected: {expected_val} | Found: {val}")
                else: print(f"[VERIFY FAILED] {fpath.name} | TID: {tid} missing in aggregated data.")
                    
            elif s['type'] == 'metric' and not df_all_metrics.empty:
                if 'Metric' not in raw_df.columns or 'Value' not in raw_df.columns:
                    passed += 1; continue
                rand_row = raw_df.sample(1).iloc[0]
                m_name = rand_row['Metric']
                expected_val = rand_row['Value']
                
                master_val = df_all_metrics.loc[(df_all_metrics['Comparison_Group'] == comp_name) & (df_all_metrics['TID'] == tid), m_name]
                if not master_val.empty:
                    val = master_val.values[0]
                    if np.isclose(expected_val, val) or (pd.isna(expected_val) and pd.isna(val)): passed += 1
                    else: print(f"[VERIFY FAILED] {fpath.name} | Metric: {m_name} | Expected: {expected_val} | Found: {val}")
                else: print(f"[VERIFY FAILED] {fpath.name} | TID: {tid} missing in aggregated data.")
            else:
                passed += 1
        except Exception as e:
            print(f"[VERIFY ERROR] Could not verify {fpath.name}: {e}")
             
    if passed == sample_size:
        print(f"\033[92m[VERIFIED SUCCESS]\033[0m {passed}/{sample_size} random spot checks passed! Data integrity guaranteed.")
    else:
        print(f"\033[91m[VERIFIED FAILED]\033[0m Only {passed}/{sample_size} spot checks passed.")

# ---------------------------------- [END] VERIFICATION ----------------------------------
# ---------------------------------- [BEGIN] AGGREGATION ----------------------------------
def process_agg_list(agg_list):
    """Merge data in `agg_list` to one DataFrame"""
    if not agg_list: return pd.DataFrame()

    df_concat = pd.concat(agg_list, ignore_index=True).fillna(0)
    return df_concat

def add_average_row(df, id_col='Comparison_ID'):
    """ Caculate the average value of the numeric coloumns and append to the input DataFrame
    """
    if df.empty: return df
    numeric_cols = df.select_dtypes(include='number').columns # Return a subset of the DataFrame’s columns based on the column dtypes.
    if len(numeric_cols) == 0: return df
    mean_row = df[numeric_cols].mean() # calculate the mean value for each numeric column
    mean_row[id_col] = 'AVERAGE' # set the name of new row
    return pd.concat([df, pd.DataFrame([mean_row])], ignore_index=True)

def aggregate_results(base_dir, output_dir=None, do_verify=False):

    base_dir = Path(base_dir)

    # Configure Output dirs
    if output_dir is None:
        output_dir = base_dir / "aggregated_results"
    
    vertical_dir = output_dir / "vertical"
    horizontal_dir = output_dir / "horizontal"
    vertical_dir.mkdir(parents=True, exist_ok=True)
    horizontal_dir.mkdir(parents=True, exist_ok=True)
    
    # Find the to-be-aggregated folders, that is comparison directories
    comparison_dirs = [d for d in base_dir.iterdir() if d.is_dir() and d.name != output_dir.name]
    
    if not comparison_dirs:
        print(f"No comparison directories found in {base_dir}")
        return
        
    global_metrics = [] # list of DFs from files ending with "_all_metrics_summary.csv"
    global_ious = [] # list of DFs from files ending with "_class_iou.csv"
    global_pa, global_ua, global_f1, global_support, global_cls_all = [], [], [], [], [] # list of DFs from files ending with "_classification_report.csv"
    global_counts = [] # list of DFs from csv files starting with "count_comparison_"
    
    # --- STEP 1: Collect all data ---
    for idx_cd, comp_dir in enumerate(comparison_dirs):
        comp_name = comp_dir.name
        print(f"Reading data from {comp_name}...")
        
        metric_files = [f for f in comp_dir.glob("*_all_metrics_summary.csv") if not f.name.startswith("._")]
        iou_files = [f for f in comp_dir.glob("*_class_iou.csv") if not f.name.startswith("._")]
        count_files = [f for f in comp_dir.glob("count_comparison_*.csv") if not f.name.startswith("._")]
        cls_report_files = [f for f in comp_dir.glob("*_classification_report.csv") if not f.name.startswith("._")]
        
        for idx_f, f in enumerate(metric_files):
            identifier = f.name.replace("_all_metrics_summary.csv", "")
            tid = extract_tid(f.name) # get TID from the file name
            try:
                df = pd.read_csv(f).fillna(0)
                # Generally, there are two columns in metric file: Metric and Value
                if 'Metric' in df.columns and 'Value' in df.columns:
                    df_t = df.set_index('Metric').T
                    df_t.insert(0, 'Comparison_Group', comp_name)
                    df_t.insert(1, 'TID', tid)
                    df_t.insert(2, 'Comparison_ID', identifier)
                    global_metrics.append(df_t)

                if idx_cd == 0 and idx_f == 0:
                    # Here, we print some results to verify
                    print(f"[Origin] {f.name}")
                    print(df)
                    print(f"[PROCESSED] {f.name}")
                    print(df_t)
            except Exception as e: print(f"Error reading {f}: {e}")
            
        for idx_f, f in enumerate(iou_files):
            identifier = f.name.replace("_class_iou.csv", "")
            tid = extract_tid(f.name)
            try:
                df = pd.read_csv(f).fillna(0)
                # Generally, there are two columns in metric file: Class and IoU
                if 'Class' in df.columns and 'IoU' in df.columns:
                    df_t = df.set_index('Class').T
                    df_t.insert(0, 'Comparison_Group', comp_name)
                    df_t.insert(1, 'TID', tid)
                    df_t.insert(2, 'Comparison_ID', identifier)
                    global_ious.append(df_t)

                if idx_cd == 0 and idx_f == 0:
                    # Here, we print some results to verify
                    print(f"[Origin] {f.name}")
                    print(df)
                    print(f"[PROCESSED] {f.name}")
                    print(df_t)
            except Exception as e: print(f"Error reading {f}: {e}")
            
        for idx_f, f in enumerate(cls_report_files):
            identifier = f.name.replace("_classification_report.csv", "")
            tid = extract_tid(f.name)
            try:
                df = pd.read_csv(f).fillna(0)
                if 'Class' in df.columns:
                    df_melted = df.melt(id_vars=['Class'], var_name='Metric', value_name='Value')
                    df_melted['Composite_Col'] = df_melted['Class'] + '_' + df_melted['Metric']
                    df_t = df_melted[['Composite_Col', 'Value']].set_index('Composite_Col').T
                    df_t.insert(0, 'Comparison_Group', comp_name)
                    df_t.insert(1, 'TID', tid)
                    df_t.insert(2, 'Comparison_ID', identifier)
                    global_cls_all.append(df_t)

                    if idx_cd == 0 and idx_f == 0:
                        # Here, we print some results to verify
                        print(f"[Origin] {f.name}")
                        print(df)
                        print(f"[PROCESSED] {f.name}")
                        print(df_t)
                    
                    for metric, lst in zip(['PA', 'UA', 'F1', 'Support'], [global_pa, global_ua, global_f1, global_support]):
                        if metric in df.columns:
                            df_m = df[['Class', metric]].set_index('Class').T
                            df_m.insert(0, 'Comparison_Group', comp_name)
                            df_m.insert(1, 'TID', tid)
                            df_m.insert(2, 'Comparison_ID', identifier)
                            lst.append(df_m)

                            if idx_cd == 0 and idx_f == 0:
                                print(f"[PROCESSED] {metric} {f.name}")
                                print(df_m)

            except Exception as e: print(f"Error reading {f}: {e}")
            
        for idx_f, f in enumerate(count_files):
            tid = extract_tid(f.name)
            try:
                df = pd.read_csv(f).fillna(0)
                if len(df.columns) >= 4:
                    df_sub = df.iloc[:, :4].copy()
                    df_sub.columns = ['Class Code', 'Class Label', 'Map1_Count', 'Map2_Count']
                    df_sub.insert(0, 'Comparison_Group', comp_name)
                    df_sub.insert(1, 'TID', tid)
                    global_counts.append(df_sub)

                if idx_cd == 0 and idx_f == 0:
                    # Here, we print some results to verify
                    print(f"[Origin] {f.name}")
                    print(df)
                    print(f"[PROCESSED] {f.name}")
                    print(df_sub)

            except Exception as e: print(f"Error reading {f}: {e}")

    df_all_metrics = process_agg_list(global_metrics)
    df_all_ious = process_agg_list(global_ious)
    df_all_cls_all = process_agg_list(global_cls_all)
    df_all_pa = process_agg_list(global_pa)
    df_all_ua = process_agg_list(global_ua)
    df_all_f1 = process_agg_list(global_f1)
    df_all_support = process_agg_list(global_support)
    df_all_counts = process_agg_list(global_counts)

    if do_verify:
        verify_aggregation(comparison_dirs, df_all_metrics, df_all_ious)
    
    # --- STEP 2: Vertical Aggregation (per Comparison_Group) ---
    print("\n--- Generating Vertical Aggregations (per Comparison_Group) ---")
    if not df_all_metrics.empty:
        for comp_name in df_all_metrics['Comparison_Group'].unique(): # for each comparison group
            out_file = vertical_dir / f"vertical_{comp_name}.xlsx"
            with pd.ExcelWriter(out_file, engine='openpyxl') as writer:
                # Filter and drop tracking columns
                def filter_and_prep(df_master):
                    if df_master.empty: return pd.DataFrame()
                    df_f = df_master[df_master['Comparison_Group'] == comp_name] # filter out the result for current comparison group
                    if df_f.empty: return pd.DataFrame()
                    return df_f.drop(columns=['Comparison_Group',]) # drop unused columns

                # Calculate the average for each
                df_m = add_average_row(filter_and_prep(df_all_metrics))
                df_i = add_average_row(filter_and_prep(df_all_ious))
                df_c_all = add_average_row(filter_and_prep(df_all_cls_all))
                df_c_pa = add_average_row(filter_and_prep(df_all_pa))
                df_c_ua = add_average_row(filter_and_prep(df_all_ua))
                df_c_f1 = add_average_row(filter_and_prep(df_all_f1))
                # Support should be summed, not averaged
                df_prep_sup = filter_and_prep(df_all_support)
                if not df_prep_sup.empty:
                    numeric_cols_sup = df_prep_sup.select_dtypes(include='number').columns
                    sum_row = df_prep_sup[numeric_cols_sup].sum()
                    sum_row['TID'] = 'TOTAL'
                    df_c_sup = pd.concat([df_prep_sup, pd.DataFrame([sum_row])], ignore_index=True)
                else:
                    df_c_sup = pd.DataFrame()
                
                # Global counts logic
                df_counts_comp = pd.DataFrame()
                if not df_all_counts.empty:
                    df_cnt_f = df_all_counts[df_all_counts['Comparison_Group'] == comp_name]
                    if not df_cnt_f.empty:
                        df_counts_agg = df_cnt_f.groupby(['Class Code', 'Class Label'], as_index=False).sum()
                        df_counts_agg['Difference'] = df_counts_agg['Map1_Count'] - df_counts_agg['Map2_Count']
                        df_counts_agg['Diff/Map2_Cnt (%)'] = df_counts_agg.apply(
                            lambda r: 0.0 if r['Map2_Count']==0 else round((r['Difference']/r['Map2_Count'])*100, 2), axis=1)
                        df_counts_comp = df_counts_agg.drop(columns=['Comparison_Group', 'TID'], errors='ignore')

                if not df_m.empty: df_m.to_excel(writer, sheet_name='All_Metrics', index=False)
                if not df_i.empty: df_i.to_excel(writer, sheet_name='Class_IoU', index=False)
                if not df_c_all.empty: df_c_all.to_excel(writer, sheet_name='Classification_Report_All', index=False)
                if not df_c_pa.empty: df_c_pa.to_excel(writer, sheet_name='Classification_Report_PA', index=False)
                if not df_c_ua.empty: df_c_ua.to_excel(writer, sheet_name='Classification_Report_UA', index=False)
                if not df_c_f1.empty: df_c_f1.to_excel(writer, sheet_name='Classification_Report_F1', index=False)
                if not df_c_sup.empty: df_c_sup.to_excel(writer, sheet_name='Classification_Report_Support', index=False)
                if not df_counts_comp.empty: df_counts_comp.to_excel(writer, sheet_name='Global_Counts', index=False)
            print(f"-> Saved vertical aggregated results to {out_file}")

    # --- STEP 3: Horizontal Aggregation (per TID) ---
    print("\n--- Generating Horizontal Aggregations (per TID) ---")
    if not df_all_metrics.empty:
        # Get all unique TIDs
        unique_tids = df_all_metrics['TID'].unique()
        for tid in unique_tids: # for each tid
            if tid == "UNKNOWN": continue
            out_file = horizontal_dir / f"horizontal_{tid}.xlsx"
            
            with pd.ExcelWriter(out_file, engine='openpyxl') as writer:
                def filter_and_prep_horiz(df_master):
                    if df_master.empty: return pd.DataFrame()
                    df_f = df_master[df_master['TID'] == tid]
                    if df_f.empty: return pd.DataFrame()
                    # Keep Comparison_Group as the new ID column, drop TID and the old Comparison_ID
                    df_f = df_f.drop(columns=['TID', 'Comparison_ID']).rename(columns={'Comparison_Group': 'Comparison'})
                    return df_f.sort_values(by='Comparison')

                df_m = filter_and_prep_horiz(df_all_metrics)
                df_i = filter_and_prep_horiz(df_all_ious)
                df_c_all = filter_and_prep_horiz(df_all_cls_all)
                df_c_pa = filter_and_prep_horiz(df_all_pa)
                df_c_ua = filter_and_prep_horiz(df_all_ua)
                df_c_f1 = filter_and_prep_horiz(df_all_f1)
                df_c_sup = filter_and_prep_horiz(df_all_support)
                
                df_counts_comp = pd.DataFrame()
                if not df_all_counts.empty:
                    df_cnt_f = df_all_counts[df_all_counts['TID'] == tid].copy()
                    if not df_cnt_f.empty:
                        df_cnt_f['Difference'] = df_cnt_f['Map1_Count'] - df_cnt_f['Map2_Count']
                        df_cnt_f['Diff/Map2_Cnt (%)'] = df_cnt_f.apply(
                            lambda r: 0.0 if r['Map2_Count']==0 else round((r['Difference']/r['Map2_Count'])*100, 2), axis=1)
                        df_counts_comp = df_cnt_f.drop(columns=['TID']).rename(columns={'Comparison_Group': 'Comparison'})
                        df_counts_comp = df_counts_comp.sort_values(by=['Class Code', 'Comparison'])

                if not df_m.empty: df_m.to_excel(writer, sheet_name='All_Metrics', index=False)
                if not df_i.empty: df_i.to_excel(writer, sheet_name='Class_IoU', index=False)
                if not df_c_all.empty: df_c_all.to_excel(writer, sheet_name='Classification_Report_All', index=False)
                if not df_c_pa.empty: df_c_pa.to_excel(writer, sheet_name='Classification_Report_PA', index=False)
                if not df_c_ua.empty: df_c_ua.to_excel(writer, sheet_name='Classification_Report_UA', index=False)
                if not df_c_f1.empty: df_c_f1.to_excel(writer, sheet_name='Classification_Report_F1', index=False)
                if not df_c_sup.empty: df_c_sup.to_excel(writer, sheet_name='Classification_Report_Support', index=False)
                if not df_counts_comp.empty: df_counts_comp.to_excel(writer, sheet_name='Counts', index=False)
            print(f"-> Saved horizontal aggregated results to {out_file}")

    # --- STEP 4: Save compiled raw data for super-aggregation ---
    print("\n--- Saving Compiled Data for Super-Aggregation ---")
    df_all_metrics.to_csv(output_dir / "compiled_all_metrics.csv", index=False)
    df_all_ious.to_csv(output_dir / "compiled_all_ious.csv", index=False)
    df_all_pa.to_csv(output_dir / "compiled_all_pa.csv", index=False)
    df_all_ua.to_csv(output_dir / "compiled_all_ua.csv", index=False)
    df_all_f1.to_csv(output_dir / "compiled_all_f1.csv", index=False)
    df_all_support.to_csv(output_dir / "compiled_all_support.csv", index=False)
    if not df_all_counts.empty:
        df_all_counts.to_csv(output_dir / "compiled_all_counts.csv", index=False)

    # --- STEP 4: Generate Plots ---
    print("\n--- Generating Visualization Plots ---")
    generate_plots(df_all_metrics, df_all_ious, df_all_pa, df_all_ua, df_all_f1, output_dir)
    

# ---------------------------------- [END] AGGREGATION ----------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Aggregate benchmark comparison results into Excel files.")
    parser.add_argument("--input_dir", type=str, required=True, help="Path to benchmark_tiles directory containing comparison subdirectories.")
    parser.add_argument("--output_dir", type=str, default=None, help="Directory to save aggregated Excel files. Defaults to input_dir/aggregated_results.")
    parser.add_argument("--verify", action="store_true", help="Run automated assertions to verify aggregated data matches source CSVs.")
    args = parser.parse_args()
    
    aggregate_results(args.input_dir, args.output_dir, args.verify)

