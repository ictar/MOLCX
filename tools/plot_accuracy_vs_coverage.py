#!/usr/bin/env python3
"""
Plot Accuracy vs. Coverage curves for MOLCOPA evaluation results.
Supports multiple regions (Africa, Amazon Extension, Siberia) and validation datasets (SRSVal, Trento).
Results evaluated elsewhere (e.g. Philippines) can be added with --extra_metrics: tab-separated tables with the
columns of the summary table (see load_extra_metrics).
Features:
1. Intelligent point jitter / anti-collision offset so coincident markers (e.g., Maj 0.67 vs 0.7, N vs Maj 0.9) remain distinctly visible.
2. Distinct marker shapes and dual legends for publication-quality static figures.
3. Interactive HTML plot generation (Plotly) with full zoom, hover inspection, and curve toggles.
"""

import os
import glob
import re
import argparse
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from matplotlib.lines import Line2D
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Set publication style aesthetics
plt.rcParams.update({
    'font.sans-serif': ['Arial', 'Helvetica', 'DejaVu Sans', 'Liberation Sans'],
    'font.size': 11,
    'axes.labelsize': 12,
    'axes.titlesize': 13,
    'xtick.labelsize': 10,
    'ytick.labelsize': 10,
    'legend.fontsize': 10,
    'figure.titlesize': 14,
    'figure.dpi': 300,
    'savefig.dpi': 300,
    'axes.grid': True,
    'grid.alpha': 0.3,
    'grid.linestyle': '--',
})

# Threshold clean labels
THRESHOLD_LABELS = {
    'Majority_3_0': 'Maj(T=0)',
    'Majority_3_05': 'Maj(T=0.5)',
    'Majority_3_067': 'Maj(T=0.67)',
    'Majority_3_07': 'Maj(T=0.7)',
    'Majority_3_08': 'Maj(T=0.8)',
    'Majority_3_09': 'Maj(T=0.9)',
    'N': 'N',
    'N-1': 'N-1',
    'MixOAMajor_3_067': 'N+Maj(T=0.67)'
}

# Unique marker shape for each threshold strategy
THRESHOLD_MARKERS = {
    'Majority_3_0': 'o',      # Circle
    'Majority_3_05': 'v',     # Triangle Down
    'Majority_3_067': '^',    # Triangle Up
    'Majority_3_07': '<',     # Triangle Left
    'Majority_3_08': '>',     # Triangle Right
    'Majority_3_09': 'p',     # Pentagon
    'N': 's',                 # Square
    'N-1': 'D',               # Diamond
    'MixOAMajor_3_067': 'X'   # Bold Cross
}

THRESHOLD_ORDER = [
    'Majority_3_0',
    'Majority_3_05',
    'Majority_3_067',
    'Majority_3_07',
    'Majority_3_08',
    'Majority_3_09',
    'N',
    'N-1',
    'MixOAMajor_3_067'
]

REGION_COLORS = {
    'Africa_2019_UTM': '#D95F02',           # Vibrant Vermillion
    'Amazon_Extension_2019_UTM': '#1B9E77', # Emerald Green
    'Siberia_2019_UTM': '#7570B3',          # Deep Violet
    'Philippines_2019_UTM': '#E7298A'       # Magenta
}

REGION_NAMES = {
    'Africa_2019_UTM': 'Africa (2019)',
    'Amazon_Extension_2019_UTM': 'Amazon Extension (2019)',
    'Siberia_2019_UTM': 'Siberia (2019)',
    'Philippines_2019_UTM': 'Philippines (2019)'
}

VALSET_LINESTYLES = {
    'SRSVal': '-',
    'Trento': '--'
}


def load_raster_coverages(results_dir):
    """
    Load raster spatial coverage (valid pixel ratio) from nodata_analysis_summary.csv
    for each region.
    """
    pattern = os.path.join(results_dir, '**', 'nodata_analysis_summary.csv')
    files = glob.glob(pattern, recursive=True)
    cov_dict = {}
    
    for f in files:
        m = re.search(r'/([^/]+)/Stats/valid_data_stats/nodata_analysis_summary\.csv', f)
        if not m:
            m = re.search(r'([A-Za-z0-9_]+_UTM).*?nodata_analysis_summary\.csv', f)
            if not m:
                continue
            region = m.group(1)
        else:
            region = m.group(1)
            
        df = pd.read_csv(f)
        for _, row in df.iterrows():
            lbl = row['label_pattern']
            if 'valid_pixel_total_ratio' in row and pd.notna(row['valid_pixel_total_ratio']):
                ratio = float(row['valid_pixel_total_ratio'])
            elif 'valid_pixel_total' in row and 'nodata_pixel_total' in row:
                tot = row['valid_pixel_total'] + row['nodata_pixel_total']
                ratio = row['valid_pixel_total'] / tot if tot > 0 else 0.0
            else:
                continue
            cov_dict[(region, lbl)] = ratio
            
    return cov_dict


def load_all_metrics(results_dir):
    pattern = os.path.join(results_dir, '**', 'threshold_metrics.csv')
    files = sorted(glob.glob(pattern, recursive=True))
    records = []
    
    cov_dict = load_raster_coverages(results_dir)
    print(f"Loaded {len(cov_dict)} raster coverage values from nodata_analysis_summary.csv")
    
    for f in files:
        m = re.search(r'/([^/]+)/Stats/evaluate_threshold_eval_report_([^/]+)/threshold_metrics\.csv', f)
        if not m:
            m = re.search(r'([A-Za-z0-9_]+_UTM).*?_([A-Za-z0-9]+)/threshold_metrics\.csv', f)
            if not m:
                continue
            region, val_dataset = m.group(1), m.group(2)
        else:
            region, val_dataset = m.group(1), m.group(2)

        df = pd.read_csv(f)
        if 'set' in df.columns:
            df_test = df[df['set'] == 'test'].copy()
        else:
            df_test = df.copy()

        df_test['region'] = region
        df_test['val_dataset'] = val_dataset
        df_test['file_path'] = f
        
        # Save sample coverage and update coverage to true raster coverage from nodata_analysis_summary.csv
        df_test['sample_coverage'] = df_test['coverage']
        raster_covs = []
        for _, row in df_test.iterrows():
            thr = row['threshold']
            if (region, thr) in cov_dict:
                raster_covs.append(cov_dict[(region, thr)])
            else:
                raster_covs.append(row['coverage'])
        df_test['coverage'] = raster_covs
        
        records.append(df_test)

    if not records:
        raise ValueError(f"No valid threshold_metrics.csv found in {results_dir}")

    all_df = pd.concat(records, ignore_index=True)
    return all_df


def load_extra_metrics(paths):
    """
    Load evaluation results computed outside results_dir, as tab-separated tables with the columns
      Regions & Datasets | Threshold rule | Raster spatial coverage (%) | Overall accuracy (%) | Kappa | Samples used
    e.g. "Philippines (2019) (SRSVal)", "Maj(T=0.67)", "60,17%", "91,70%", "0,7600", 253.
    Decimal commas and % signs are accepted. Returns rows with the columns of load_all_metrics.
    """
    label_to_threshold = {v: k for k, v in THRESHOLD_LABELS.items()}

    def number(v):
        return float(str(v).strip().rstrip('%').replace(',', '.'))

    records = []
    for path in paths:
        df = pd.read_csv(path, sep='\t')
        for _, row in df.iterrows():
            m = re.match(r'^\s*(.+?)\s*\((\d{4})\)\s*\(([^)]+)\)\s*$', str(row['Regions & Datasets']))
            if not m:
                raise ValueError(f"{path}: cannot parse region/year/dataset from '{row['Regions & Datasets']}'")
            name, year, val_dataset = m.groups()
            rule = str(row['Threshold rule']).strip()
            if rule not in label_to_threshold:
                raise ValueError(f"{path}: unknown threshold rule '{rule}', expected one of {list(label_to_threshold)}")
            records.append({
                'region': f"{name.replace(' ', '_')}_{year}_UTM",
                'val_dataset': val_dataset,
                'threshold': label_to_threshold[rule],
                'coverage': number(row['Raster spatial coverage (%)']) / 100,
                'sample_coverage': np.nan,
                'overall_acc': number(row['Overall accuracy (%)']) / 100,
                'Kappa': number(row['Kappa']),
                'supports': int(row['Samples used']),
                'file_path': path,
            })
    print(f"Loaded {len(records)} extra evaluation records from {len(paths)} file(s)")
    return pd.DataFrame(records)


def compute_anti_collision_offsets(sub_df, dist_thresh_x=1.2, dist_thresh_y=1.0):
    """
    Identifies overlapping or near-coincident data points on the same line
    and calculates subtle perpendicular/lateral offsets with leader lines.
    """
    df = sub_df.copy().reset_index(drop=True)
    df['plot_x'] = df['coverage'] * 100
    df['plot_y'] = df['overall_acc'] * 100
    df['disp_x'] = df['plot_x']
    df['disp_y'] = df['plot_y']
    df['is_offset'] = False

    # Cluster points by proximity
    n = len(df)
    clusters = []
    visited = [False] * n

    for i in range(n):
        if visited[i]:
            continue
        cluster = [i]
        visited[i] = True
        for j in range(i + 1, n):
            if not visited[j]:
                dx = abs(df.loc[i, 'plot_x'] - df.loc[j, 'plot_x'])
                dy = abs(df.loc[i, 'plot_y'] - df.loc[j, 'plot_y'])
                if dx < dist_thresh_x and dy < dist_thresh_y:
                    cluster.append(j)
                    visited[j] = True
        clusters.append(cluster)

    for cluster in clusters:
        k = len(cluster)
        if k > 1:
            # Spread points horizontally / perpendicularly
            offsets = np.linspace(-(k - 1) * 0.55, (k - 1) * 0.55, k)
            for idx, c_idx in enumerate(cluster):
                df.loc[c_idx, 'disp_x'] = df.loc[c_idx, 'plot_x'] + offsets[idx]
                df.loc[c_idx, 'disp_y'] = df.loc[c_idx, 'plot_y'] + (0.35 if idx % 2 == 1 else -0.35 if idx > 0 else 0)
                df.loc[c_idx, 'is_offset'] = (abs(offsets[idx]) > 0.05)

    return df


def get_threshold_legend_handles():
    """Build neutral marker handles for threshold legend."""
    handles = []
    for thr in THRESHOLD_ORDER:
        m = THRESHOLD_MARKERS.get(thr, 'o')
        lbl = THRESHOLD_LABELS.get(thr, thr)
        h = Line2D([0], [0], marker=m, color='none', markerfacecolor='#444444',
                   markeredgecolor='#222222', markersize=8, markeredgewidth=0.8, label=lbl)
        handles.append(h)
    return handles


def plot_all_in_one(df, output_path):
    fig, ax = plt.subplots(figsize=(11.5, 7))
    
    regions = sorted(df['region'].unique())
    val_datasets = ['SRSVal', 'Trento']

    line_handles = []

    for region in regions:
        color = REGION_COLORS.get(region, '#333333')
        reg_label = REGION_NAMES.get(region, region)
        
        for val_set in val_datasets:
            sub = df[(df['region'] == region) & (df['val_dataset'] == val_set)].copy()
            if sub.empty:
                continue
            
            sub = sub.sort_values('coverage')
            ls = VALSET_LINESTYLES.get(val_set, '-')
            label = f"{reg_label} ({val_set})"
            
            # Connect true points with trajectory line
            line, = ax.plot(
                sub['coverage'] * 100, 
                sub['overall_acc'] * 100,
                linestyle=ls,
                color=color,
                linewidth=2.0,
                alpha=0.85,
                label=label
            )
            line_handles.append(line)

            # Compute anti-collision offsets
            pts = compute_anti_collision_offsets(sub)
            for _, row in pts.iterrows():
                m = THRESHOLD_MARKERS.get(row['threshold'], 'o')
                if row['is_offset']:
                    # Draw a subtle leader link to original position
                    ax.plot([row['plot_x'], row['disp_x']], [row['plot_y'], row['disp_y']],
                            color='#888888', linestyle=':', linewidth=0.8, alpha=0.7, zorder=3)
                
                ax.scatter(
                    row['disp_x'],
                    row['disp_y'],
                    marker=m,
                    s=90,
                    color=color,
                    edgecolors='white',
                    linewidth=0.9,
                    zorder=5
                )

    ax.set_xlabel('Raster Spatial Coverage (%)', fontweight='bold', fontsize=12)
    ax.set_ylabel('Overall Accuracy (%)', fontweight='bold', fontsize=12)
    ax.set_title('MOLCOPA Accuracy vs. Coverage Trade-off Across Regions', fontweight='bold', fontsize=14, pad=14)
    
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    
    ax.set_xlim(25, 98)
    ax.set_ylim(58, 100)
    
    # First Legend: Lines (Region & ValSet)
    leg1 = ax.legend(handles=line_handles, title='Regions & Datasets', title_fontsize=10.5,
                     frameon=True, facecolor='white', framealpha=0.95, edgecolor='#cccccc', loc='lower left')
    ax.add_artist(leg1)
    
    # Second Legend: Threshold Markers
    thr_handles = get_threshold_legend_handles()
    ax.legend(handles=thr_handles, title='Threshold Rules (Markers)', title_fontsize=10.5,
              frameon=True, facecolor='white', framealpha=0.95, edgecolor='#cccccc', loc='upper right', ncol=2)
    
    plt.tight_layout()
    fig.savefig(output_path, dpi=300)
    plt.close(fig)
    print(f"Saved: {output_path}")


def plot_side_by_side_valsets(df, output_path):
    fig, axes = plt.subplots(1, 2, figsize=(16.5, 7), sharey=True)
    
    val_datasets = ['SRSVal', 'Trento']
    regions = sorted(df['region'].unique())

    for idx, val_set in enumerate(val_datasets):
        ax = axes[idx]
        reg_handles = []

        for region in regions:
            color = REGION_COLORS.get(region, '#333333')
            reg_label = REGION_NAMES.get(region, region)
            
            sub = df[(df['region'] == region) & (df['val_dataset'] == val_set)].copy()
            if sub.empty:
                continue
            
            sub = sub.sort_values('coverage')
            
            line, = ax.plot(
                sub['coverage'] * 100, 
                sub['overall_acc'] * 100,
                linestyle='-',
                color=color,
                linewidth=2.0,
                alpha=0.85,
                label=reg_label
            )
            reg_handles.append(line)

            # Scatter points with anti-collision offsets
            pts = compute_anti_collision_offsets(sub)
            for _, row in pts.iterrows():
                m = THRESHOLD_MARKERS.get(row['threshold'], 'o')
                if row['is_offset']:
                    ax.plot([row['plot_x'], row['disp_x']], [row['plot_y'], row['disp_y']],
                            color='#888888', linestyle=':', linewidth=0.8, alpha=0.7, zorder=3)
                
                ax.scatter(
                    row['disp_x'],
                    row['disp_y'],
                    marker=m,
                    s=95,
                    color=color,
                    edgecolors='white',
                    linewidth=0.9,
                    zorder=5
                )

        ax.set_xlabel('Raster Spatial Coverage (%)', fontweight='bold', fontsize=12)
        if idx == 0:
            ax.set_ylabel('Overall Accuracy (%)', fontweight='bold', fontsize=12)
        ax.set_title(f'Validation Dataset: {val_set}', fontweight='bold', fontsize=13, pad=12)
        ax.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
        ax.set_xlim(25, 98)
        ax.set_ylim(58, 100)
        
        # Region legend in lower left
        leg_reg = ax.legend(handles=reg_handles, title='Regions', title_fontsize=10.5,
                            frameon=True, facecolor='white', framealpha=0.95, edgecolor='#cccccc', loc='lower left')
        ax.add_artist(leg_reg)

        # Threshold shapes legend in upper right
        thr_handles = get_threshold_legend_handles()
        ax.legend(handles=thr_handles, title='Threshold Rules (Markers)', title_fontsize=10.5,
                  frameon=True, facecolor='white', framealpha=0.95, edgecolor='#cccccc', loc='upper right', ncol=2)

    fig.suptitle('MOLCOPA Accuracy vs. Coverage Comparison by Validation Source', fontweight='bold', fontsize=15, y=1.02)
    plt.tight_layout()
    fig.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close(fig)
    print(f"Saved: {output_path}")


def plot_by_region(df, output_path):
    regions = sorted(df['region'].unique())
    n_regions = len(regions)
    
    fig, axes = plt.subplots(1, n_regions, figsize=(6.2 * n_regions, 6.5), sharey=True)
    if n_regions == 1:
        axes = [axes]

    val_colors = {'SRSVal': '#1f77b4', 'Trento': '#ff7f0e'}

    for idx, region in enumerate(regions):
        ax = axes[idx]
        reg_label = REGION_NAMES.get(region, region)
        val_handles = []
        
        for val_set in ['SRSVal', 'Trento']:
            sub = df[(df['region'] == region) & (df['val_dataset'] == val_set)].copy()
            if sub.empty:
                continue
            
            sub = sub.sort_values('coverage')
            ls = VALSET_LINESTYLES.get(val_set, '-')
            c = val_colors.get(val_set, '#333333')
            
            line, = ax.plot(
                sub['coverage'] * 100, 
                sub['overall_acc'] * 100,
                linestyle=ls,
                color=c,
                linewidth=2.0,
                alpha=0.85,
                label=f"{val_set}"
            )
            val_handles.append(line)

            pts = compute_anti_collision_offsets(sub)
            for _, row in pts.iterrows():
                m = THRESHOLD_MARKERS.get(row['threshold'], 'o')
                if row['is_offset']:
                    ax.plot([row['plot_x'], row['disp_x']], [row['plot_y'], row['disp_y']],
                            color='#888888', linestyle=':', linewidth=0.8, alpha=0.7, zorder=3)
                
                ax.scatter(
                    row['disp_x'],
                    row['disp_y'],
                    marker=m,
                    s=90,
                    color=c,
                    edgecolors='white',
                    linewidth=0.9,
                    zorder=5
                )

        ax.set_xlabel('Raster Spatial Coverage (%)', fontweight='bold', fontsize=12)
        if idx == 0:
            ax.set_ylabel('Overall Accuracy (%)', fontweight='bold', fontsize=12)
        ax.set_title(reg_label, fontweight='bold', fontsize=13, pad=12)
        ax.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
        ax.set_xlim(25, 98)
        ax.set_ylim(58, 100)
        
        # Valset legend
        leg_val = ax.legend(handles=val_handles, title='Validation Set', title_fontsize=10,
                            frameon=True, facecolor='white', framealpha=0.95, edgecolor='#cccccc', loc='lower left')
        ax.add_artist(leg_val)
        
        # Threshold shapes legend
        thr_handles = get_threshold_legend_handles()
        ax.legend(handles=thr_handles, title='Threshold Rules', title_fontsize=10,
                  frameon=True, facecolor='white', framealpha=0.95, edgecolor='#cccccc', loc='upper right', ncol=2, fontsize=8.5)

    fig.suptitle('Accuracy vs. Coverage Trade-off per Region (SRSVal vs Trento)', fontweight='bold', fontsize=15, y=1.02)
    plt.tight_layout()
    fig.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close(fig)
    print(f"Saved: {output_path}")


def generate_interactive_html(df, output_path):
    """
    Generates an interactive Plotly HTML chart with hover details, zoom,
    and region toggles where overlapping points can be explored effortlessly.
    """
    fig = make_subplots(rows=1, cols=2, subplot_titles=('Validation Dataset: SRSVal', 'Validation Dataset: Trento'),
                        shared_yaxes=True, horizontal_spacing=0.06)

    val_datasets = ['SRSVal', 'Trento']
    regions = sorted(df['region'].unique())
    
    plotly_symbols = {
        'Majority_3_0': 'circle',
        'Majority_3_05': 'triangle-down',
        'Majority_3_067': 'triangle-up',
        'Majority_3_07': 'triangle-left',
        'Majority_3_08': 'triangle-right',
        'Majority_3_09': 'pentagon',
        'N': 'square',
        'N-1': 'diamond',
        'MixOAMajor_3_067': 'x'
    }

    for col_idx, val_set in enumerate(val_datasets, start=1):
        for region in regions:
            color = REGION_COLORS.get(region, '#333333')
            reg_label = REGION_NAMES.get(region, region)
            
            sub = df[(df['region'] == region) & (df['val_dataset'] == val_set)].copy()
            if sub.empty:
                continue
            
            sub = sub.sort_values('coverage')
            
            # Line trace
            fig.add_trace(
                go.Scatter(
                    x=sub['coverage'] * 100,
                    y=sub['overall_acc'] * 100,
                    mode='lines',
                    line=dict(color=color, width=2.5),
                    name=reg_label,
                    legendgroup=region,
                    showlegend=(col_idx == 1),
                    hoverinfo='skip'
                ),
                row=1, col=col_idx
            )
            
            # Scatter points with customized hover
            hover_texts = []
            symbols = []
            for _, row in sub.iterrows():
                thr = row['threshold']
                lbl = THRESHOLD_LABELS.get(thr, thr)
                symbols.append(plotly_symbols.get(thr, 'circle'))
                hover_texts.append(
                    f"<b>{reg_label}</b> ({val_set})<br>"
                    f"<b>Threshold Rule:</b> {lbl} (<i>{thr}</i>)<br>"
                    f"<b>Raster Coverage:</b> {row['coverage']*100:.2f}%<br>"
                    f"<b>Overall Accuracy:</b> {row['overall_acc']*100:.2f}%<br>"
                    f"<b>Kappa:</b> {row['Kappa']:.4f}<br>"
                    f"<b>Sample Support:</b> {row['supports']}"
                )
            
            fig.add_trace(
                go.Scatter(
                    x=sub['coverage'] * 100,
                    y=sub['overall_acc'] * 100,
                    mode='markers',
                    marker=dict(
                        symbol=symbols,
                        size=11,
                        color=color,
                        line=dict(color='white', width=1)
                    ),
                    text=hover_texts,
                    hoverinfo='text',
                    name=f"{reg_label} Points",
                    legendgroup=region,
                    showlegend=False
                ),
                row=1, col=col_idx
            )

    fig.update_layout(
        title=dict(text='<b>MOLCOPA Interactive Accuracy vs. Coverage Explorer</b>', x=0.5, font=dict(size=18)),
        template='plotly_white',
        hovermode='closest',
        height=620,
        width=1250,
        legend=dict(title=dict(text='<b>Regions</b>'), orientation='h', yanchor='bottom', y=-0.18, xanchor='center', x=0.5)
    )
    
    fig.update_xaxes(title_text='<b>Raster Spatial Coverage (%)</b>', ticks='outside', showgrid=True, gridcolor='#eeeeee')
    fig.update_yaxes(title_text='<b>Overall Accuracy (%)</b>', col=1, ticks='outside', showgrid=True, gridcolor='#eeeeee')

    fig.write_html(output_path, include_plotlyjs='cdn')
    print(f"Saved Interactive HTML: {output_path}")


def export_summary_table(df, output_csv, output_md):
    summary_cols = ['region', 'val_dataset', 'threshold', 'coverage', 'sample_coverage', 'overall_acc', 'Kappa', 'supports']
    cols_to_use = [c for c in summary_cols if c in df.columns]
    out_df = df[cols_to_use].copy()
    out_df['region_name'] = out_df['region'].map(REGION_NAMES).fillna(out_df['region'])
    out_df['threshold_name'] = out_df['threshold'].map(THRESHOLD_LABELS).fillna(out_df['threshold'])
    out_df['coverage_pct'] = (out_df['coverage'] * 100).round(2)
    if 'sample_coverage' in out_df.columns:
        out_df['sample_coverage_pct'] = (out_df['sample_coverage'] * 100).round(2)
    out_df['overall_acc_pct'] = (out_df['overall_acc'] * 100).round(2)
    out_df['Kappa'] = out_df['Kappa'].round(4)
    
    out_df = out_df.sort_values(['region', 'val_dataset', 'coverage'], ascending=[True, True, False])
    out_df.to_csv(output_csv, index=False)
    
    display_cols = ['region_name', 'val_dataset', 'threshold_name', 'coverage_pct']
    if 'sample_coverage_pct' in out_df.columns:
        display_cols.append('sample_coverage_pct')
    display_cols.extend(['overall_acc_pct', 'Kappa', 'supports'])
    
    rename_map = {
        'region_name': 'Region',
        'val_dataset': 'Val Dataset',
        'threshold_name': 'Threshold Rule',
        'coverage_pct': 'Raster Coverage (%)',
        'sample_coverage_pct': 'Sample Coverage (%)',
        'overall_acc_pct': 'Accuracy (%)',
        'Kappa': 'Kappa',
        'supports': 'Sample Count'
    }
    
    display_df = out_df[display_cols].rename(columns=rename_map)
    with open(output_md, 'w', encoding='utf-8') as f:
        f.write("# MOLCOPA Accuracy vs. Coverage Evaluation Summary\n\n")
        f.write(display_df.to_markdown(index=False))
        f.write("\n")
    print(f"Saved: {output_csv} and {output_md}")


def main():
    parser = argparse.ArgumentParser(description="Generate Accuracy vs. Coverage plots from MOLCOPA results.")
    parser.add_argument("--results_dir", type=str, default="results/MOLCOPA", help="Path to MOLCOPA results directory")
    parser.add_argument("--output_dir", type=str, default="results/MOLCOPA/Accuracy_vs_Coverage", help="Output directory for generated plots")
    parser.add_argument("--extra_metrics", type=str, nargs='*', default=[],
                        help="Tab-separated tables of results evaluated elsewhere (e.g. results/MOLCOPA/extra_metrics/*.tsv)")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    
    df = load_all_metrics(args.results_dir)
    if args.extra_metrics:
        df = pd.concat([df, load_extra_metrics(args.extra_metrics)], ignore_index=True)
    print(f"Loaded {len(df)} evaluation records across {df['region'].nunique()} regions.")

    # 1. All-in-one plot
    all_in_one_path = os.path.join(args.output_dir, "accuracy_vs_coverage_overview.png")
    plot_all_in_one(df, all_in_one_path)

    # 2. Side-by-side by validation dataset
    valset_path = os.path.join(args.output_dir, "accuracy_vs_coverage_by_valset.png")
    plot_side_by_side_valsets(df, valset_path)

    # 3. By Region
    region_path = os.path.join(args.output_dir, "accuracy_vs_coverage_by_region.png")
    plot_by_region(df, region_path)

    # 4. Interactive Plotly HTML chart
    interactive_path = os.path.join(args.output_dir, "accuracy_vs_coverage_interactive.html")
    generate_interactive_html(df, interactive_path)

    # 5. Summary table
    csv_path = os.path.join(args.output_dir, "accuracy_vs_coverage_summary.csv")
    md_path = os.path.join(args.output_dir, "accuracy_vs_coverage_summary.md")
    export_summary_table(df, csv_path, md_path)

    print("All Accuracy vs. Coverage charts successfully generated!")


if __name__ == "__main__":
    main()
