#!/usr/bin/env python
"""
Valid pixel ratio and class distribution figures from the CSVs written by aggregate_molca_results.py
(compiled_evaluation_valid_ratio.csv, compiled_evaluation_class_distribution.csv, compiled_evaluation_tiles.csv).

  valid_ratio_by_year_<Region> / valid_ratio_by_year_all_regions
      valid pixel ratio per year: every tile (dots), the spread of the tiles (box p25-p75, whiskers
      p10-p90, line = median) and the overall ratio of the region (diamond, pixel-weighted).
  class_distribution_total_<Region> / ..._all_regions
      class share of all pixels per year, with NoData as the last segment.
  class_distribution_valid_<Region> / ..._all_regions
      class share of the valid (mapped) pixels per year.

Every figure is written as PNG and SVG, and the plotted values as CSV in <out_dir>/data:
  valid_ratio_by_year.csv (overall ratio and the box statistics), valid_ratio_tiles.csv (the dots),
  class_distribution.csv (both shares).
Styling helpers are shared with the MOLCOPA figures.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

from plot_molcopa_valid_ratio import (
    CATEGORICAL, GRID, INK, INK_2, MUTED, NODATA, RC, SURFACE, draw_share_bars, region_name, save,
    segment_legend, stack_order, style_axes,
)

TILE_COLOR = CATEGORICAL[0]
OVERALL_COLOR = CATEGORICAL[1]


# ------------------------------------------------------------------ shared ----

def main_product(df):
    """The product most years come from; the others are drawn apart."""
    return df['product'].value_counts().idxmax()


def year_labels(df, pixel_sizes=None):
    """
    Axis label per year: '2015', and '2019 (Static, 10 m)' for years of a product other than the main one.
    pixel_sizes: optional {year: pixel size in m}.
    """
    main = main_product(df)
    labels = {}
    for year, product in zip(df['year'], df['product']):
        if product == main:
            labels[year] = str(year)
        else:
            size = (pixel_sizes or {}).get(year)
            labels[year] = f"{year} ({product}, {size:g} m)" if size and not np.isnan(size) else f"{year} ({product})"
    return labels


def pixel_sizes(valid_ratio):
    if valid_ratio is None or 'pixel_size_m' not in valid_ratio.columns:
        return {}
    return valid_ratio.groupby('year')['pixel_size_m'].first().to_dict()


def save_data(df, data_dir, name):
    data_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(data_dir / f"{name}.csv", index=False)
    print(f"-> Saved data: {data_dir / name}.csv")


def add_note(fig, note):
    fig.text(0.01, 0, note, fontsize=8, color=MUTED, ha='left', va='top')


# ------------------------------------------------------------- valid ratio ----

def draw_valid_ratio(ax, vr, tiles, labels, rng):
    """One region: tile dots, tile box (p25-p75, whiskers p10-p90, median) and the overall ratio per year."""
    years = sorted(vr['year'])
    positions = np.arange(len(years))
    for i, year in enumerate(years):
        values = tiles.loc[tiles['year'] == year, 'valid_ratio'].dropna().to_numpy()
        jitter = rng.uniform(-0.2, 0.2, len(values))
        # fainter dots for many tiles (Amazon: ~1900), so the cloud shows density instead of a solid block
        alpha = float(np.clip(40 / max(len(values), 1), 0.08, 0.35))
        ax.scatter(i + jitter, values, s=5, color=TILE_COLOR, alpha=alpha, linewidth=0, zorder=1)
        if len(values):
            ax.boxplot(values, positions=[i], widths=0.5, whis=(10, 90), showfliers=False, patch_artist=True,
                       boxprops=dict(facecolor='none', edgecolor=INK_2, linewidth=1.2),
                       whiskerprops=dict(color=INK_2, linewidth=1.2), capprops=dict(color=INK_2, linewidth=1.2),
                       medianprops=dict(color=INK, linewidth=2), zorder=2)
    overall = vr.set_index('year').loc[years, 'valid_ratio']
    ax.scatter(positions, overall, s=60, marker='D', color=OVERALL_COLOR, edgecolor=SURFACE, linewidth=1.5, zorder=3)
    for i, value in enumerate(overall):
        # surface pad: the label sits on the tile dots and the box lines
        ax.annotate(f"{value:.1%}", (i, value), xytext=(9, 0), textcoords="offset points", ha='left', va='center',
                    fontsize=8, color=INK, zorder=4,
                    bbox=dict(boxstyle='round,pad=0.15', facecolor=SURFACE, edgecolor='none', alpha=0.85))
    # '2019 (Static, 10 m)' on two lines, so the labels need no rotation
    ax.set_xticks(positions, [labels[y].replace(' (', '\n(') for y in years])
    ax.set_xlim(-0.6, len(years) - 0.4)
    ax.set_ylim(0, 1.0)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axes(ax)


def valid_ratio_legend(fig):
    handles = [
        plt.Line2D([], [], linestyle='none', marker='o', markersize=5, markerfacecolor=TILE_COLOR, alpha=0.5,
                   markeredgewidth=0),
        plt.Rectangle((0, 0), 1, 1, facecolor='none', edgecolor=INK_2, linewidth=1.2),
        plt.Line2D([], [], linestyle='none', marker='D', markersize=7, markerfacecolor=OVERALL_COLOR,
                   markeredgecolor=SURFACE),
    ]
    labels = ["Tile", "Tiles: p25–p75 (line: median; whiskers: p10–p90)", "Overall (all pixels)"]
    fig.legend(handles, labels, frameon=False, ncol=3, loc='outside upper right', fontsize=9)


def plot_valid_ratio(vr, tiles, out_dir, data_dir, labels):
    regions = sorted(vr['region'].unique())
    rng = np.random.default_rng(0)  # fixed jitter: figures do not change between runs
    note = ("Valid pixel ratio: share of the pixels that MOLCA labels (not NoData). ")

    for region in regions:
        d = vr[vr['region'] == region]
        fig, ax = plt.subplots(figsize=(0.95 * len(d) + 3.2, 4.2), layout="constrained")
        draw_valid_ratio(ax, d, tiles[tiles['region'] == region], labels, rng)
        ax.set_ylabel("Valid pixel ratio")
        fig.suptitle(f"{region_name(region)}: valid pixel ratio by year", x=0.01, ha='left', fontsize=12)
        valid_ratio_legend(fig)
        add_note(fig, note)
        save(fig, out_dir, f"valid_ratio_by_year_{region}")

    # One row per region (regions have different years); the same width per year in every row
    n_max = max(len(vr[vr['region'] == r]) for r in regions)
    fig, axes = plt.subplots(len(regions), 1, figsize=(0.95 * n_max + 3.2, 3.3 * len(regions) + 0.8),
                             squeeze=False, layout="constrained")
    for ax, region in zip(axes[:, 0], regions):
        d = vr[vr['region'] == region]
        draw_valid_ratio(ax, d, tiles[tiles['region'] == region], labels, rng)
        ax.set_xlim(-0.6, n_max - 0.4)
        ax.set_title(region_name(region), loc='left', fontsize=11)
        ax.set_ylabel("Valid pixel ratio")
    fig.suptitle("Valid pixel ratio by year", x=0.01, ha='left', fontsize=13)
    valid_ratio_legend(fig)
    add_note(fig, note)
    save(fig, out_dir, "valid_ratio_by_year_all_regions")

    box_cols = [c for c in vr.columns if c.startswith('tile_valid_ratio_')]
    save_data(vr[['region', 'year', 'product', 'pixel_size_m', 'tiles', 'valid_ratio'] + box_cols
                 + ['tiles_valid_ratio_below_10pct']], data_dir, "valid_ratio_by_year")
    save_data(tiles[['region', 'year', 'tile_id', 'valid_ratio']].sort_values(['region', 'year', 'tile_id']),
              data_dir, "valid_ratio_tiles")


# ------------------------------------------------------- class distribution ----

def distribution_table(cd, basis, min_share):
    """Rows = classes (and NoData for basis 'total'), columns = years."""
    col = f'ratio_of_{basis}'
    d = cd if basis == 'total' else cd[cd['class'] != NODATA]
    table = d.pivot_table(index='class', columns='year', values=col, aggfunc='first').fillna(0.0)
    keep = [c for c in table.index if c == NODATA or table.loc[c].max() >= min_share]
    return table.loc[keep]


def plot_class_distribution(cd, out_dir, data_dir, labels, min_share=0.001):
    regions = sorted(cd['region'].unique())
    variants = {
        'total': ("Class share of all pixels", "Share of all pixels (NoData: not labelled by MOLCA)"),
        'valid': ("Class share of the valid pixels", "Share of the valid (labelled) pixels"),
    }
    note = (f"Values in % for segments of 10% or more. Classes below {min_share:.1%} in every year are left out; "
            "all values are in data/class_distribution.csv.")

    for basis, (title, xlabel) in variants.items():
        for region in regions:
            table = distribution_table(cd[cd['region'] == region], basis, min_share)
            fig, ax = plt.subplots(figsize=(9, 0.42 * len(table.columns) + 1.9), layout="constrained")
            draw_share_bars(ax, table, labels, True, True)
            ax.set_xlabel(xlabel)
            fig.suptitle(f"{region_name(region)}: {title.lower()} by year", x=0.01, ha='left', fontsize=12)
            segment_legend(fig, stack_order(table.index), note)
            save(fig, out_dir, f"class_distribution_{basis}_{region}")

        tables = {r: distribution_table(cd[cd['region'] == r], basis, min_share) for r in regions}
        heights = [len(t.columns) for t in tables.values()]
        fig, axes = plt.subplots(len(regions), 1, figsize=(9.5, 0.36 * sum(heights) + 2.6),
                                 gridspec_kw={'height_ratios': heights}, squeeze=False, layout="constrained")
        for i, region in enumerate(regions):
            draw_share_bars(axes[i][0], tables[region], labels, True, i == len(regions) - 1)
            axes[i][0].set_ylabel(region_name(region), fontsize=10, color=INK_2)
        axes[-1][0].set_xlabel(xlabel)
        fig.suptitle(f"{title} by year", x=0.01, ha='left', fontsize=13)
        segment_legend(fig, stack_order(set().union(*(t.index for t in tables.values()))), note)
        save(fig, out_dir, f"class_distribution_{basis}_all_regions")

    save_data(cd[['region', 'year', 'product', 'class', 'pixels', 'area_ha', 'ratio_of_total', 'ratio_of_valid']],
              data_dir, "class_distribution")


# --------------------------------------------------------------------- main ----

def plot_all(in_dir, out_dir=None):
    in_dir = Path(in_dir)
    out_dir = Path(out_dir) if out_dir else in_dir / "figures"
    data_dir = out_dir / "data"
    paths = {name: in_dir / f"compiled_evaluation_{name}.csv" for name in ('valid_ratio', 'class_distribution', 'tiles')}
    missing = [str(p) for p in paths.values() if not p.exists()]
    if missing:
        print(f"Not found: {missing}; no valid ratio / class distribution figures generated.")
        return
    vr, cd, tiles = (pd.read_csv(p) for p in paths.values())
    out_dir.mkdir(parents=True, exist_ok=True)
    labels = year_labels(vr, pixel_sizes(vr))

    # Start from matplotlib's defaults: the caller may have changed the global style (aggregate_molca_results.py
    # calls sns.set_theme, whose grid lines and larger fonts would otherwise leak into these figures)
    with plt.style.context('default'), plt.rc_context(RC):
        plot_valid_ratio(vr, tiles, out_dir, data_dir, labels)
        plot_class_distribution(cd, out_dir, data_dir, labels)


def main():
    parser = argparse.ArgumentParser(description="Plot MOLCA valid pixel ratio and class distribution figures (PNG + SVG + data CSV).")
    parser.add_argument("--in_dir", required=True, help="Output directory of aggregate_molca_results.py.")
    parser.add_argument("--out_dir", default=None, help="Directory for the figures. Defaults to <in_dir>/figures.")
    args = parser.parse_args()
    plot_all(args.in_dir, args.out_dir)


if __name__ == "__main__":
    main()
