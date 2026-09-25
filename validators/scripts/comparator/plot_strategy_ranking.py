#!/usr/bin/env python3
"""
Plots the decision-level strategy summary produced by super_aggregate_results.py:
reads the 'Strategy_Ranking' and 'Strategy_Ranking_By_Region' sheets from
summary_global_performance.xlsx and renders:
  - strategy_ranking_bar_<Region>.png: per-region strategy ranking by the primary
    accuracy metric, annotated with pixel coverage.
  - strategy_ranking_bar.png: the same ranking over all regions.
  - strategy_accuracy_vs_coverage.png: the accuracy-vs-coverage trade-off, one point
    per strategy per region plus the overall average per strategy.
"""
import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import pandas as pd
import seaborn as sns

sns.set_theme(style="whitegrid")

NON_METRIC_COLS = {'Rank', 'Strategy', 'Region', 'N', 'Coverage_Pct'}


def pick_primary_metric(df):
    if 'Overall_Accuracy' in df.columns:
        return 'Overall_Accuracy'
    numeric_cols = [c for c in df.select_dtypes(include='number').columns if c not in NON_METRIC_COLS]
    if not numeric_cols:
        raise ValueError("No numeric metric column found to rank strategies by.")
    return numeric_cols[0]


def plot_ranking_bar(df_rank, metric, output_path, title, x_max):
    df_sorted = df_rank.sort_values(by=metric, ascending=True)

    fig, ax = plt.subplots(figsize=(9, 0.5 * len(df_sorted) + 2))
    bars = ax.barh(df_sorted['Strategy'], df_sorted[metric], color=sns.color_palette("Blues_r", len(df_sorted)))

    for bar, (_, row) in zip(bars, df_sorted.iterrows()):
        label = f"{row[metric]:.3f}"
        if 'Coverage_Pct' in row and pd.notna(row['Coverage_Pct']):
            label += f"  ({row['Coverage_Pct'] * 100:.1f}% covered)"
        ax.text(bar.get_width(), bar.get_y() + bar.get_height() / 2, f"  {label}",
                va='center', ha='left', fontsize=9)

    ax.set_xlabel(metric)
    ax.set_ylabel("Strategy")
    ax.set_title(title)
    ax.set_xlim(0, x_max)
    fig.tight_layout()
    fig.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close(fig)
    print(f"-> Saved: {output_path}")


def plot_accuracy_vs_coverage(df_by_region, df_overall, metric, output_path):
    fig, ax = plt.subplots(figsize=(9, 7))

    strategies = sorted(df_by_region['Strategy'].unique())
    palette = dict(zip(strategies, sns.color_palette("husl", len(strategies))))

    sns.scatterplot(
        data=df_by_region, x='Coverage_Pct', y=metric,
        hue='Strategy', style='Region', palette=palette,
        s=90, alpha=0.75, ax=ax
    )

    # Overlay the overall (all regions/years/tiles combined) average per strategy as a
    # larger, black-edged marker so the "global" trade-off point stands out.
    for _, row in df_overall.iterrows():
        ax.scatter(
            row['Coverage_Pct'], row[metric],
            color=palette.get(row['Strategy'], 'black'),
            edgecolor='black', linewidth=1.5, s=220, zorder=5
        )
        ax.annotate(row['Strategy'], (row['Coverage_Pct'], row[metric]),
                    textcoords="offset points", xytext=(6, 6), fontsize=8, fontweight='bold')

    ax.set_xlabel("Coverage (fraction of tile classified, i.e. not No Data)")
    ax.set_ylabel(metric)
    ax.set_title("Accuracy vs. coverage trade-off across MOLCOPA strategies")

    handles, labels = ax.get_legend_handles_labels()
    labels = ["Region (small markers = mean per region)" if lbl == 'Region' else lbl for lbl in labels]
    handles.append(Line2D([], [], linestyle='none', marker='o', markersize=13,
                          markerfacecolor='lightgrey', markeredgecolor='black', markeredgewidth=1.5))
    labels.append("Overall mean, all regions\n(labelled with strategy name)")
    ax.legend(handles, labels, bbox_to_anchor=(1.02, 1), loc='upper left',
              borderaxespad=0., fontsize=8, labelspacing=1.0)
    fig.tight_layout()
    fig.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close(fig)
    print(f"-> Saved: {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Plot the Strategy_Ranking / Strategy_Ranking_By_Region sheets from summary_global_performance.xlsx."
    )
    parser.add_argument("--summary_xlsx", type=Path, required=True,
                         help="Path to summary_global_performance.xlsx (produced by super_aggregate_results.py).")
    parser.add_argument("--output_dir", type=Path, default=None,
                         help="Directory to save plots. Defaults to <summary_xlsx dir>/plots.")
    args = parser.parse_args()

    if not args.summary_xlsx.exists():
        print(f"File not found: {args.summary_xlsx}")
        return

    df_rank = pd.read_excel(args.summary_xlsx, sheet_name='Strategy_Ranking')
    df_region_rank = pd.read_excel(args.summary_xlsx, sheet_name='Strategy_Ranking_By_Region')

    output_dir = args.output_dir or (args.summary_xlsx.parent / "plots")
    output_dir.mkdir(parents=True, exist_ok=True)

    metric = pick_primary_metric(df_rank)
    print(f"Using '{metric}' as the primary ranking metric.")

    # Shared x-axis so bar lengths are comparable across the regional and overall charts.
    x_max = max(df_rank[metric].max(), df_region_rank[metric].max()) * 1.25
    for region, df_region in df_region_rank.groupby('Region'):
        safe_region = str(region).replace('/', '_').replace(' ', '_')
        plot_ranking_bar(df_region, metric, output_dir / f"strategy_ranking_bar_{safe_region}.png",
                         f"Strategy ranking by {metric} - {region}", x_max)
    plot_ranking_bar(df_rank, metric, output_dir / "strategy_ranking_bar.png",
                     f"Strategy ranking by {metric} - all regions", x_max)
    plot_accuracy_vs_coverage(df_region_rank, df_rank, metric, output_dir / "strategy_accuracy_vs_coverage.png")


if __name__ == "__main__":
    main()
