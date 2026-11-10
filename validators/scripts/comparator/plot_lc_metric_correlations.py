#!/usr/bin/env python3
import os
import pandas as pd
from pathlib import Path
import re
import argparse
import matplotlib.pyplot as plt
import seaborn as sns
import plotly.express as px
import warnings

# Suppress warnings
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

def parse_info_from_path(path):
    """
    Get year and region, input example: .../Amazon_2020_UTM/Comparison/benchmark_tiles/aggregated_results/compiled_all_metrics.csv
    """
    folder_name = path.parent.parent.parent.parent.name
    match = re.search(r'^(.*)_(\d{4})_UTM$', folder_name)
    if match:
        return match.group(1), match.group(2)
    return "Unknown", "Unknown"

def load_and_combine_data(base_dir, comparison_set=None):
    """
    Scans base_dir for compiled_all_counts.csv and compiled_all_metrics.csv,
    then combines them into a single DataFrame.
    """
    base_dir = Path(base_dir)
    print(f"Scanning for data in: {base_dir}")
    
    target_result_file_list = list(base_dir.rglob("**/compiled_all_counts.csv"))
    if comparison_set:  # <set>/aggregated_results/compiled_all_counts.csv: keep one comparison set only
        target_result_file_list = [f for f in target_result_file_list if f.parent.parent.name == comparison_set]
    if not target_result_file_list:
        print("No compiled_all_counts.csv files found.")
        return pd.DataFrame()

    all_combined = []
    for cf in target_result_file_list:
        mf = cf.parent / "compiled_all_metrics.csv"
        if not mf.exists():
            print(f"{mf} not found, skip...")
            continue

        region, year_from_path = parse_info_from_path(cf)

        # read data
        df_m = pd.read_csv(mf)
        df_c = pd.read_csv(cf)

        df_c['Map1_Count'] = df_c['Map1_Count'].fillna(0).astype(int)
        df_c['Map2_Count'] = df_c['Map2_Count'].fillna(0).astype(int)
        # mask which row is for nodata
        nodata_mask = df_c['Class Label'].str.contains(r'No\s*Data|NODATA|unknown', case=False, na=False)
        
        # calculate count percentage based on Map 1
        # calculate (total, including nodata)
        total_all_m1 = df_c.groupby(['Comparison_Group', 'TID'])['Map1_Count'].transform('sum')
        # calculate (total, excluding nodata)
        valid_counts_m1 = df_c['Map1_Count'].where(~nodata_mask, 0)
        # now we can calculate
        total_valid_m1 = valid_counts_m1.groupby([df_c['Comparison_Group'], df_c['TID']]).transform('sum')
        # calculate percentage
        df_c['M1_Percentage_Total'] = (df_c['Map1_Count'] / total_all_m1) * 100
        df_c['M1_Percentage_Valid'] = ((df_c['Map1_Count'] / total_valid_m1) * 100).fillna(0)
        df_c.loc[nodata_mask, 'M1_Percentage_Valid'] = 0 # for valid-based, we need to set the nodata row as 0

        # calculate count percentage based on Map 2
        # calculate (total, including nodata)
        total_all_m2 = df_c.groupby(['Comparison_Group', 'TID'])['Map2_Count'].transform('sum')
        # calculate (total, excluding nodata)
        valid_counts_m2 = df_c['Map2_Count'].where(~nodata_mask, 0)
        # now we can calculate
        total_valid_m2 = valid_counts_m2.groupby([df_c['Comparison_Group'], df_c['TID']]).transform('sum')
        # calculate percentage
        df_c['M2_Percentage_Total'] = (df_c['Map2_Count'] / total_all_m2) * 100
        df_c['M2_Percentage_Valid'] = ((df_c['Map2_Count'] / total_valid_m2) * 100).fillna(0)
        df_c.loc[nodata_mask, 'M2_Percentage_Valid'] = 0 # for valid-based, we need to set the nodata row as 0

        # merge indexes and count
        df_merged = pd.merge(df_m, df_c, on=['Comparison_Group', 'TID'])

        # fill metadata
        df_merged['Region'] = region
        df_merged['Year'] = year_from_path

        all_combined.append(df_merged)
        print(f"    Loaded: {region} ({year_from_path})")

    return pd.concat(all_combined, ignore_index=True) if all_combined else pd.DataFrame()

def plot_all_correlations(df, output_dir="lc_indice_correlation_plots"):
    if df.empty: return
    
    # 1. define the exluding columns
    exclude_cols = [
        'TID', 'Year', 'Region', 'Comparison_Group', 'Class Code', 'Class Label', 
        'Map1_Count', 'Map2_Count', 'M1_Percentage_Total', 'M1_Percentage_Valid', 
        'M2_Percentage_Total', 'M2_Percentage_Valid', 'Comparison_ID'
    ]
    # Dynamically exclude any inter-computing columns including  "Pixels" or "total"
    all_metrics = [c for c in df.columns if df[c].dtype in ['float64', 'int64'] 
                   and c not in exclude_cols and 'Pixels' not in c]
    
    all_classes = df['Class Label'].unique()
    Path(output_dir).mkdir(exist_ok=True)

    # define the percentage types and display names
    p_types = {
        'M1_Percentage_Total': 'Map 1 (Total)',
        'M1_Percentage_Valid': 'Map 1 (Valid)',
        'M2_Percentage_Total': 'Map 2 (Total)',
        'M2_Percentage_Valid': 'Map 2 (Valid)'
    }

    for metric in all_metrics:
        for cls in all_classes:
            data = df[df['Class Label'] == cls].copy()
            # check if the class exists (based on Map 2 percentage)
            if data['M2_Percentage_Total'].sum() == 0: continue
            
            clean_cls = str(cls).replace('/', '_').replace(' ', '_')
            file_base = f"{output_dir}/{metric}_vs_{clean_cls}"

            # --- 1. generate 4 static PNGs --- 
            for col_name, display_name in p_types.items():
                suffix = col_name.lower()
                sns.set_theme(style="whitegrid")
                g = sns.relplot(
                    data=data, x=metric, y=col_name, 
                    hue='Region', style='Year', 
                    col='Region', col_wrap=3, # col_wrap handles the number of region columns
                    kind='scatter', s=80, alpha=0.7,
                    facet_kws={'sharex': True, 'sharey': True}
                )
                
                for ax_key, ax in g.axes_dict.items():
                    subset = data[data['Region'] == ax_key]
                    for _, row in subset.iterrows():
                        ax.text(row[metric], row[col_name], f"{row['TID']}", 
                                 fontsize=6, alpha=0.6, ha='left', va='bottom')
                
                g.fig.suptitle(f'{display_name}: {metric} vs. {cls}', fontsize=16, y=1.05)
                g.set_axis_labels(f'{metric}', f'Occupancy (%)')
                g.savefig(f"{file_base}_{suffix}.png", dpi=300, bbox_inches='tight')
                plt.close()

            # --- 2. generate interactive HTML (4-row 3-column structure) ---
            # Melt data to support 4-row display
            melted_data = data.melt(
                id_vars=[metric, 'Region', 'Year', 'TID'],
                value_vars=list(p_types.keys()),
                var_name='Calc_Type',
                value_name='Value'
            )
            melted_data['Calc_Type_Label'] = melted_data['Calc_Type'].map(p_types)

            fig = px.scatter(
                melted_data, 
                x=metric, y='Value',
                color='Region', 
                symbol='Year',
                facet_row='Calc_Type_Label', # 4 rows: corresponding to four calculation methods
                facet_col='Region',           # 3 columns: corresponding to each region
                hover_name='TID',
                hover_data={'Calc_Type_Label': False, 'Region': True, 'Year': True, 'Value': ':.2f'},
                title=f'Comparison Matrix | {metric} vs {cls}',
                labels={metric: f'Metric ({metric})', 'Value': 'Occupancy (%)'}
            )
            
            # optimize layout: adjust the height to fit 4 rows
            fig.update_layout(
                height=1600,
                hovermode='closest',
                margin=dict(t=80, b=100), # add bottom margin
                legend=dict(
                    orientation="h",      # horizontal arrangement
                    yanchor="top",
                    y=-0.05,              # placed below the chart (negative value indicates below the axis)
                    xanchor="center",
                    x=0.5                 # centered display
                )
            )
            
            fig.update_yaxes(matches='y') 
            fig.update_xaxes(matches='x')
            
            # remove the "Calc_Type_Label=" prefix in subplot titles
            fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))

            fig.write_html(f"{file_base}.html")
            
            print(f"  Generated: {metric} vs {cls} (4 PNGs & 1 HTML)")

def main():
    parser = argparse.ArgumentParser(description="Plot correlation between Land Cover occupancy and accuracy metrics.")
    parser.add_argument("--input_dir", type=str, required=True, help="Base directory to scan for results.")
    parser.add_argument("--output_dir", type=str, default=None, help="Directory to save plots. Defaults to input_dir/super_aggregated_results/lc_indice_correlation_plots")
    parser.add_argument("--comparison_set", type=str, default=None, help="Only <Region>_<Year>_UTM/Comparison/<comparison_set>/aggregated_results (e.g. benchmark_tiles). Default: every set.")
    parser.add_argument("--group", type=str, default=None, help="Filter for a specific Comparison_Group (e.g., compare_molca_esa_cci_ph2)")
    
    args = parser.parse_args()

    df_all = load_and_combine_data(args.input_dir, args.comparison_set)
    
    if df_all.empty:
        print("No data found to process.")
        return

    final_output_dir = args.output_dir
    if final_output_dir is None:
        final_output_dir = Path(args.input_dir) / 'super_aggregated_results' / 'lc_indice_correlation_plots'
    else:
        final_output_dir = Path(final_output_dir)
        
    final_output_dir.mkdir(parents=True, exist_ok=True)
    
    # Save combined CSV for reference
    df_all.to_csv(final_output_dir.parent / "lc_indice_correlation.csv", index=False)
    
    if args.group:
        print(f"Filtering for group: {args.group}")
        df_all = df_all[df_all['Comparison_Group'] == args.group]

    plot_all_correlations(df_all, final_output_dir)
    print(f"\nDone! Plots saved to: {final_output_dir}")

if __name__ == "__main__":
    main()
