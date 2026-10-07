#!/usr/bin/env python
"""
CCI HRLC benchmarking figures for MOLCA, from the pack written by build_cci_benchmark_pack.py --map_name MOLCA.
MOLCA is the reference; all values measure agreement with CCI HRLC on pixels labelled in both maps, pooled
over the benchmark tiles. Unlike MOLCOPA (several strategies, 2019 / 2024), MOLCA is one map with many years,
so every figure has the years on one axis. 2019 compares CCI HRLC10 with the static MOLCA (10 m), the other
years HRLC30 with the historic MOLCA (30 m): 2019 is drawn apart and is not part of the time series.

  agreement_by_year_<Region> / agreement_by_year_all_regions
      OA and kappa per year (top) and the MOLCA valid ratio of the benchmark tiles (bottom: agreement only
      covers the labelled pixels).
  cci_class_ua_pa_heatmap_<Region> / _all_regions
      CCI user's and producer's accuracy per class and year.
  cci_class_share_diff_heatmap_<Region> / _all_regions
      CCI share minus MOLCA share of the common valid area, per class and year.
  cci_main_confusions_<Region>
      the largest disagreement pairs (MOLCA class labelled as another CCI class) per year.
  tile_agreement_by_year_<Region> / _all_regions
      OA of every benchmark tile per year (dots) and the median.
  tile_agreement_heatmap_<Region>
      per tile (rows, worst mean OA at the bottom) and year: OA, kappa and the common valid ratio.
  tile_dominant_class_<Region>
      dominant class per year (rows) and tile (columns), MOLCA (top) and CCI (bottom), on the pixels
      labelled in both maps; CCI cells whose dominant class differs from MOLCA are outlined.
  tiles/tile_<TID>_<Region>
      one figure per tile across the years: OA / kappa against the region, MOLCA valid and common valid
      ratio, MOLCA and CCI class composition (map legend colours, as in comparator.py's maps) and the
      tile's main confusions.

Every figure is written as PNG and SVG, and the plotted values as CSV in <out_dir>/data:
agreement_by_year.csv, cci_class_ua_pa.csv, cci_class_share_diff.csv, cci_main_confusions.csv,
tile_agreement.csv, tile_class_composition.csv, tile_main_confusions.csv, tile_dominant_class.csv (long, with
the share) and tile_dominant_class_<MOLCA|CCI>_<Region>.csv (rows = year, columns = TID).
"""
import argparse
import sys
import textwrap
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.ticker import PercentFormatter

# shared plotting helpers of the evaluation figures
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evaluation_aggregator"))
from plot_molcopa_valid_ratio import (  # noqa: E402
    AXIS, CATEGORICAL, GRID, INK, INK_2, MUTED, RC, SURFACE, draw_heatmap, region_name, save, style_axes,
)
from plot_molcopa_accuracy import add_colorbar, heat_cmap, repel_labels  # noqa: E402
from plot_molcopa_valid_ratio import stack_order, text_color_on  # noqa: E402
from plot_cci_benchmark import map_color  # noqa: E402  (MOLCA legend colours, as in comparator.py's maps)

REF = 'MOLCA'
TOP_CONFUSIONS = 8
TOP_TILE_CONFUSIONS = 6
MIN_COMMON_RATIO = 0.05  # tile / years with less common valid area: agreement rests on few pixels, greyed
METRIC_STYLES = {'OA': ('-', 'o'), 'Kappa': ('--', 's')}
# diverging: blue = CCI maps less than MOLCA, grey = equal, red = CCI maps more (same ramp as the MOLCOPA figures)
DIVERGING = LinearSegmentedColormap.from_list("diverging", ["#184f95", "#6da7ec", "#f0efec", "#f4a3a2", "#a32826"])
DIVERGING.set_bad(SURFACE)

SMALL_VALUE_NOTE = " Values such as 1.5e-1 are non-zero and too small for the cell precision."
PRODUCT_NOTE = ("2019: CCI HRLC10 vs static MOLCA (10 m), drawn apart; other years: CCI HRLC30 vs historic MOLCA "
                "(30 m). Agreement on pixels labelled in both maps, pooled over the benchmark tiles.")


# ------------------------------------------------------------------ loading ----

def load_pack(pack_dir):
    def read(name):
        df = pd.read_csv(pack_dir / name, dtype={'Year': str})
        df = df[df['Strategy'] == REF] if 'Strategy' in df.columns else df
        if 'Scope' in df.columns:
            df = df[df['Scope'] == 'Region-Year']
        df = df[df['Year'] != 'All'].copy()
        df['Year'] = df['Year'].astype(int)
        return df
    tm = read("tile_metrics.csv")
    # product of each region / year from the comparison folder: Static_products_processing -> Static
    tm['Product'] = np.where(tm['Comparison_Figure'].astype(str).str.contains('Static_products_processing'),
                             'Static', 'Historic')
    products = tm.groupby(['Region', 'Year'])['Product'].first()
    pm = read("pooled_metrics.csv")
    pm['Product'] = [products.get((r, y), 'Historic') for r, y in zip(pm['Region'], pm['Year'])]
    # pixel size from the pixels per MGRS tile (109.8 km side)
    pm['Pixel_Size_m'] = (109800 / np.sqrt(pm['Tile_Pixels'] / pm['N_Tiles'])).round()
    return pm, read("pooled_class_metrics.csv"), read("pooled_confusion_long.csv"), tm, read("tile_confusion_long.csv")


def year_labels(pm):
    """'2015', and '2019\\n(Static, 10 m)' for years of a product other than the main one."""
    main = pm['Product'].value_counts().idxmax()
    labels = {}
    for _, r in pm.iterrows():
        labels[r['Year']] = (str(r['Year']) if r['Product'] == main
                             else f"{r['Year']}\n({r['Product']}, {r['Pixel_Size_m']:g} m)")
    return labels, main


def save_data(df, data_dir, name):
    data_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(data_dir / f"{name}.csv", index=False)
    print(f"-> Saved data: {data_dir / name}.csv")


def add_note(fig, note):
    # wrapped to the figure width: a single long line would widen the saved (tight) figure
    width = max(60, int(fig.get_figwidth() * 15))
    fig.text(0.01, 0, textwrap.fill(note, width), fontsize=8, color=MUTED, ha='left', va='top')


def present_classes(pc):
    """Classes with pixels in either map, largest MOLCA area first."""
    sizes = pc.groupby('Class')[[f'{REF}_Pixels', 'CCI_Pixels']].sum()
    sizes = sizes[sizes.sum(axis=1) > 0]
    return sizes.sort_values([f'{REF}_Pixels', 'CCI_Pixels'], ascending=False).index.tolist()


def class_table(pc, value, classes, years):
    return pc.pivot_table(index='Class', columns='Year', values=value, aggfunc='first').reindex(index=classes, columns=years)


# ------------------------------------------------------------ agreement ----

def draw_metric_lines(ax, d, metric, color, main, linestyle='-', marker='o'):
    """Main product as a line, other products as hollow markers, not joined."""
    d = d.sort_values('Year')
    for product, g in d.groupby('Product', sort=False):
        if product == main:
            ax.plot(g['Year'], g[metric], color=color, linewidth=2, linestyle=linestyle, marker=marker, markersize=7,
                    markeredgecolor=SURFACE, markeredgewidth=1.5, zorder=3)
        else:
            ax.scatter(g['Year'], g[metric], s=56, marker=marker, facecolor=SURFACE, edgecolor=color, linewidth=2,
                       zorder=4)


def draw_valid_ratio(ax, d, color):
    d = d.sort_values('Year')
    ax.bar(d['Year'], d[f'{REF}_Valid_Ratio'], width=1.6, color=color, alpha=0.35, edgecolor=SURFACE, linewidth=1.5)
    for y, v in zip(d['Year'], d[f'{REF}_Valid_Ratio']):
        ax.annotate(f"{v:.0%}", (y, v), xytext=(0, 3), textcoords="offset points", ha='center', va='bottom',
                    fontsize=8, color=INK_2)
    ax.set_ylim(0, 1.15)
    ax.set_yticks([0, 0.5, 1.0])
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axes(ax)


def style_year_axis(ax, years, labels, show):
    ax.set_xticks(years, [labels[y] for y in years] if show else [])
    span = max(years) - min(years) or 1
    ax.set_xlim(min(years) - 0.16 * span, max(years) + 0.06 * span)  # room for the direct labels on the left


def lower_limit(values):
    return min(0.5, np.floor(np.nanmin(values) * 10) / 10)


def product_legend(target, color, main, others, **kwargs):
    handles = [plt.Line2D([], [], color=color, linewidth=2, marker='o', markersize=7, markeredgecolor=SURFACE,
                          markeredgewidth=1.5)]
    labels = [f"{main} MOLCA (joined)"]
    for p in others:
        handles.append(plt.Line2D([], [], linestyle='none', marker='o', markersize=7, markerfacecolor=SURFACE,
                                  markeredgecolor=color, markeredgewidth=2))
        labels.append(f"{p} MOLCA (not joined)")
    target.legend(handles, labels, frameon=False, ncol=len(handles), **kwargs)


def plot_agreement(pm, out_dir, data_dir, labels, main):
    regions = sorted(pm['Region'].unique())
    others = sorted(set(pm['Product']) - {main})
    color = CATEGORICAL[0]

    for region in regions:
        d = pm[pm['Region'] == region]
        years = sorted(d['Year'])
        fig, (ax, ax_cov) = plt.subplots(2, 1, figsize=(7.5, 5.6), sharex=True, layout="constrained",
                                         gridspec_kw={'height_ratios': [3, 1.1]})
        for metric, (linestyle, marker) in METRIC_STYLES.items():
            draw_metric_lines(ax, d, metric, color, main, linestyle, marker)
            first = d[d['Product'] == main].sort_values('Year').head(1)
            first = first if not first.empty else d.sort_values('Year').head(1)
            ax.annotate(metric, (first['Year'].iloc[0], first[metric].iloc[0]), xytext=(-12, 0),
                        textcoords="offset points", ha='right', va='center', fontsize=9, color=INK_2)
        ax.set_ylim(lower_limit(d[['OA', 'Kappa']].to_numpy()), 1.0)
        ax.set_ylabel("OA / Cohen's kappa")
        ax.yaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        style_axes(ax)
        if others:
            product_legend(ax, color, main, others, loc='lower right', fontsize=8)
        draw_valid_ratio(ax_cov, d, color)
        ax_cov.set_ylabel(f"{REF} valid\nratio", fontsize=9)
        style_year_axis(ax_cov, years, labels, True)
        fig.suptitle(f"{region_name(region)}: CCI HRLC agreement with MOLCA by year", x=0.01, ha='left', fontsize=12)
        add_note(fig, "OA and kappa share the 0–1 axis. " + PRODUCT_NOTE)
        save(fig, out_dir, f"agreement_by_year_{region}")

    # all regions: OA and kappa panels, colour = region, the valid ratio below each
    colors = {r: CATEGORICAL[i] for i, r in enumerate(regions)}
    years = sorted(pm['Year'].unique())
    fig, axes = plt.subplots(2, 2, figsize=(12, 5.8), sharex=True, layout="constrained",
                             gridspec_kw={'height_ratios': [3, 1.1]})
    low = lower_limit(pm[['OA', 'Kappa']].to_numpy())
    for k, metric in enumerate(METRIC_STYLES):
        ax = axes[0][k]
        annotations = []
        for region in regions:
            d = pm[pm['Region'] == region]
            draw_metric_lines(ax, d, metric, colors[region], main)
            last = d[d['Product'] == main].sort_values('Year').tail(1)
            if not last.empty:
                annotations.append(ax.annotate(region_name(region), (last['Year'].iloc[0], last[metric].iloc[0]),
                                               xytext=(-8, 8), textcoords="offset points", ha='right', va='bottom',
                                               fontsize=8, color=INK_2))
        ax.set_ylim(low, 1.0)
        ax.set_title("Overall agreement (OA)" if metric == 'OA' else "Cohen's kappa", loc='left', fontsize=11)
        ax.yaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        style_axes(ax)
        repel_labels(ax, annotations)
        # valid ratio: one thin bar per region, side by side
        ax_cov = axes[1][k]
        for i, region in enumerate(regions):
            d = pm[pm['Region'] == region].sort_values('Year')
            ax_cov.bar(d['Year'] + (i - (len(regions) - 1) / 2) * 0.9, d[f'{REF}_Valid_Ratio'], width=0.85,
                       color=colors[region], alpha=0.6, edgecolor=SURFACE, linewidth=0.8)
        ax_cov.set_ylim(0, 1.0)
        ax_cov.set_yticks([0, 0.5, 1.0])
        ax_cov.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        ax_cov.yaxis.grid(True, color=GRID, linewidth=0.8)
        ax_cov.set_axisbelow(True)
        style_axes(ax_cov)
        style_year_axis(ax_cov, years, labels, True)
    axes[1][0].set_ylabel(f"{REF} valid\nratio", fontsize=9)
    fig.suptitle("CCI HRLC agreement with MOLCA by year", x=0.01, ha='left', fontsize=13)
    handles = [plt.Line2D([], [], color=colors[r], linewidth=2, marker='o', markersize=7, markeredgecolor=SURFACE,
                          markeredgewidth=1.5) for r in regions]
    names = [region_name(r) for r in regions]
    for p in others:
        handles.append(plt.Line2D([], [], linestyle='none', marker='o', markersize=7, markerfacecolor=SURFACE,
                                  markeredgecolor=MUTED, markeredgewidth=2))
        names.append(f"{p} MOLCA (not joined)")
    fig.legend(handles, names, frameon=False, ncol=len(handles), loc='outside upper right', fontsize=9)
    add_note(fig, PRODUCT_NOTE)
    save(fig, out_dir, "agreement_by_year_all_regions")

    cols = ['Region', 'Year', 'Product', 'Pixel_Size_m', 'N_Tiles', 'OA', 'Kappa', 'Quantity_Disagreement',
            'Allocation_Disagreement', 'OA_TileMean', 'Valid_Pixels', 'Tile_Pixels', f'{REF}_Valid_Pixels',
            f'{REF}_Valid_Ratio', 'Common_Valid_Ratio']
    save_data(pm.sort_values(['Region', 'Year'])[cols], data_dir, "agreement_by_year")


# --------------------------------------------------------------- heatmaps ----

def heatmap_figures(pc, out_dir, labels, name, title, panels, draw, colorbar, note):
    """One figure per region (a panel per value) and one with all regions (rows), same year columns."""
    regions = sorted(pc['Region'].unique())
    for region in regions:
        pr = pc[pc['Region'] == region]
        years, classes = sorted(pr['Year'].unique()), present_classes(pr)
        fig, axes = plt.subplots(1, len(panels), figsize=(len(panels) * (0.75 * len(years) + 1.6) + 2.4,
                                                          0.42 * len(classes) + 2.4),
                                 sharey=True, squeeze=False, layout="constrained")
        for k, (value, label) in enumerate(panels):
            image = draw(axes[0][k], class_table(pr, value, classes, years), k == 0, True)
            if len(panels) > 1:
                axes[0][k].set_title(label, loc='left', fontsize=11)
        colorbar(fig, image, axes[0].tolist())
        fig.suptitle(f"{region_name(region)}: {title}", x=0.01, ha='left', fontsize=12)
        add_note(fig, note)
        save(fig, out_dir, f"{name}_{region}")

    years = sorted(pc['Year'].unique())
    rows = {r: present_classes(pc[pc['Region'] == r]) for r in regions}
    heights = [len(rows[r]) for r in regions]
    fig, axes = plt.subplots(len(regions), len(panels), figsize=(len(panels) * (0.7 * len(years) + 1.6) + 2.8,
                                                                 0.38 * sum(heights) + 3),
                             gridspec_kw={'height_ratios': heights}, squeeze=False, layout="constrained")
    for i, region in enumerate(regions):
        pr = pc[pc['Region'] == region]
        for k, (value, label) in enumerate(panels):
            image = draw(axes[i][k], class_table(pr, value, rows[region], years), k == 0, i == len(regions) - 1)
            if i == 0 and len(panels) > 1:
                axes[i][k].set_title(label, loc='left', fontsize=11)
        axes[i][0].set_ylabel(region_name(region), fontsize=10, color=INK_2)
    colorbar(fig, image, axes.ravel().tolist())
    fig.suptitle(title[0].upper() + title[1:], x=0.01, ha='left', fontsize=13)
    add_note(fig, note + " Also – where a region has no comparison for the year.")
    save(fig, out_dir, f"{name}_all_regions")


def plot_ua_pa(pc, out_dir, data_dir, labels):
    cmap = heat_cmap()
    note = ("CCI UA: share of the pixels CCI labels as the class that MOLCA also labels so. CCI PA: share of the MOLCA "
            "pixels of the class that CCI labels correctly. – = not defined (UA: CCI has no pixels of the class; "
            "PA: MOLCA has none)." + SMALL_VALUE_NOTE)
    heatmap_figures(
        pc, out_dir, labels, "cci_class_ua_pa_heatmap", "CCI HRLC class agreement with MOLCA by year",
        [('CCI_UA', "CCI user's accuracy (UA)"), ('CCI_PA', "CCI producer's accuracy (PA)")],
        lambda ax, t, yl, xl: draw_heatmap(ax, t, labels, cmap, yl, xl, vmax=1.0, fmt="{:.0f}", fontsize=7),
        lambda fig, image, axes: add_colorbar(fig, image, axes, "Agreement (%)", 0.03), note)
    save_data(pc.sort_values(['Region', 'Year', 'Class'])[
        ['Region', 'Year', 'Class', 'CCI_UA', 'CCI_PA', 'F1', 'IoU', 'CCI_Pixels', f'{REF}_Pixels']],
        data_dir, "cci_class_ua_pa")


def plot_share_diff(pc, out_dir, data_dir, labels):
    value = f'Share_Diff_CCI_minus_{REF}'
    limit = max(float(np.nanmax(np.abs(pc[value].to_numpy(dtype=float)))), 1e-6)
    norm = TwoSlopeNorm(vcenter=0.0, vmin=-limit, vmax=limit)
    note = ("Share of the common valid area (pixels labelled in both maps), percentage points. Red: CCI maps more of the "
            "class than MOLCA; blue: less." + SMALL_VALUE_NOTE)
    heatmap_figures(
        pc, out_dir, labels, "cci_class_share_diff_heatmap", "class share in CCI HRLC minus MOLCA by year",
        [(value, "")],
        lambda ax, t, yl, xl: draw_heatmap(ax, t, labels, DIVERGING, yl, xl, fmt="{:+.1f}", fontsize=7, norm=norm),
        lambda fig, image, axes: add_colorbar(fig, image, axes, "CCI share − MOLCA share (percentage points)", 0.03,
                                              formatter=plt.FuncFormatter(lambda v, _p: f"{v * 100:+.0f}")),
        note)
    save_data(pc.sort_values(['Region', 'Year', 'Class'])[
        ['Region', 'Year', 'Class', 'CCI_Share', f'{REF}_Share', value]], data_dir, "cci_class_share_diff")


# ------------------------------------------------------------- confusions ----

def confusion_table(conf, years, top):
    """Rows: the `top` MOLCA -> CCI disagreement pairs (pixels summed over the years);
    values: share of the MOLCA class pixels that CCI labels as the other class, per year."""
    a_col = f'{REF}_Class'
    off = conf[conf[a_col] != conf['CCI_Class']]
    if off.empty:
        return pd.DataFrame(columns=years), pd.DataFrame()
    pairs = off.groupby([a_col, 'CCI_Class'])['Pixels'].sum().nlargest(top).index
    class_totals = conf.groupby(['Year', a_col])['Pixels'].sum()
    pair_pixels = off.groupby(['Year', a_col, 'CCI_Class'])['Pixels'].sum()
    table = pd.DataFrame(np.nan, index=[f"{a} as {b}" for a, b in pairs], columns=years)
    records = []
    for (a, b), label in zip(pairs, table.index):
        for y in years:
            total = class_totals.get((y, a), 0)
            px = pair_pixels.get((y, a, b), 0)
            if total > 0:
                table.at[label, y] = px / total
            records.append({'Year': y, f'{REF}_Class': a, 'CCI_Class': b, 'Pixels': px,
                            f'{REF}_Class_Pixels': total, f'Share_of_{REF}_Class': px / total if total else np.nan})
    return table, pd.DataFrame(records)


def plot_main_confusions(pl, out_dir, data_dir, labels):
    note = (f"Rows: the {TOP_CONFUSIONS} class pairs with most disagreeing pixels (summed over the years). "
            "'Forest as Shrubland' = MOLCA Forest pixels that CCI labels Shrubland; value = share of the MOLCA class (%)."
            + SMALL_VALUE_NOTE)
    cmap = heat_cmap()
    frames = []
    for region, conf in pl.groupby('Region'):
        years = sorted(conf['Year'].unique())
        table, records = confusion_table(conf, years, TOP_CONFUSIONS)
        if table.empty:
            continue
        records.insert(0, 'Region', region)
        frames.append(records)
        vmax = max(float(np.nanmax(table.to_numpy(dtype=float))), 1e-6)
        fig, ax = plt.subplots(figsize=(0.75 * len(years) + 4.6, 0.42 * len(table) + 2.4), layout="constrained")
        image = draw_heatmap(ax, table, labels, cmap, True, True, vmax=vmax, fmt="{:.0f}", fontsize=7)
        add_colorbar(fig, image, [ax], "Share of the MOLCA class (%)", 0.05)
        fig.suptitle(f"{region_name(region)}: largest disagreements with MOLCA by year", x=0.01, ha='left', fontsize=12)
        add_note(fig, note)
        save(fig, out_dir, f"cci_main_confusions_{region}")
    if frames:
        save_data(pd.concat(frames, ignore_index=True), data_dir, "cci_main_confusions")


# ------------------------------------------------------------------ tiles ----

def draw_tiles(ax, tm, years, labels, rng):
    for i, year in enumerate(years):
        values = tm.loc[tm['Year'] == year, 'OA'].dropna().to_numpy()
        ax.scatter(i + rng.uniform(-0.16, 0.16, len(values)), values, s=22, color=CATEGORICAL[0], alpha=0.55,
                   edgecolor=SURFACE, linewidth=0.6, zorder=2)
        if len(values):
            ax.plot([i - 0.28, i + 0.28], [np.median(values)] * 2, color=INK, linewidth=2, zorder=3)
    ax.set_xticks(range(len(years)), [labels[y] for y in years])
    ax.set_xlim(-0.6, len(years) - 0.4)
    ax.set_ylim(0, 1.0)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axes(ax)


def plot_tiles(tm, out_dir, data_dir, labels):
    regions = sorted(tm['Region'].unique())
    rng = np.random.default_rng(0)  # fixed jitter: figures do not change between runs
    note = "Dot: one benchmark tile (OA on the pixels labelled in both maps); line: median of the tiles."
    handles = [plt.Line2D([], [], linestyle='none', marker='o', markersize=6, markerfacecolor=CATEGORICAL[0],
                          markeredgecolor=SURFACE, alpha=0.7),
               plt.Line2D([], [], color=INK, linewidth=2)]
    for region in regions:
        d = tm[tm['Region'] == region]
        years = sorted(d['Year'].unique())
        fig, ax = plt.subplots(figsize=(0.95 * len(years) + 3.2, 4.0), layout="constrained")
        draw_tiles(ax, d, years, labels, rng)
        ax.set_ylabel("Tile OA")
        fig.suptitle(f"{region_name(region)}: benchmark tile agreement by year", x=0.01, ha='left', fontsize=12)
        fig.legend(handles, ["Tile", "Median"], frameon=False, ncol=2, loc='outside upper right', fontsize=9)
        add_note(fig, note)
        save(fig, out_dir, f"tile_agreement_by_year_{region}")

    n_max = max(tm[tm['Region'] == r]['Year'].nunique() for r in regions)
    fig, axes = plt.subplots(len(regions), 1, figsize=(0.95 * n_max + 3.2, 3.0 * len(regions) + 0.8), squeeze=False,
                             layout="constrained")
    for ax, region in zip(axes[:, 0], regions):
        d = tm[tm['Region'] == region]
        draw_tiles(ax, d, sorted(d['Year'].unique()), labels, rng)
        ax.set_xlim(-0.6, n_max - 0.4)
        ax.set_title(region_name(region), loc='left', fontsize=11)
        ax.set_ylabel("Tile OA")
    fig.suptitle("Benchmark tile agreement by year", x=0.01, ha='left', fontsize=13)
    fig.legend(handles, ["Tile", "Median"], frameon=False, ncol=2, loc='outside upper right', fontsize=9)
    add_note(fig, note)
    save(fig, out_dir, "tile_agreement_by_year_all_regions")
    save_data(tm.sort_values(['Region', 'Year', 'TID'])[
        ['Region', 'Year', 'Product', 'TID', 'OA', 'Kappa', 'Valid_Pixels', 'Tile_Pixels', f'{REF}_Valid_Pixels',
         'Common_Valid_Ratio', 'Comparison_Figure']], data_dir, "tile_agreement")


# --------------------------------------------------------------- per tile ----

def tile_order(tm_region, main):
    """Tiles by mean OA over the main product's years, best first (worst at the bottom of the heatmap)."""
    d = tm_region[tm_region['Product'] == main]
    d = d if not d.empty else tm_region
    return d.groupby('TID')['OA'].mean().sort_values(ascending=False).index.tolist()


def plot_tile_heatmaps(tm, out_dir, labels, main):
    cmap = heat_cmap()
    note = (f"Rows: benchmark tiles, best mean OA ({main} years) at the top. Grey cells: less than "
            f"{MIN_COMMON_RATIO:.0%} of the tile labelled in both maps, so OA / kappa rest on few pixels. "
            "– = no comparison for the tile and year. Values in %. Data: tile_agreement.csv.")
    panels = [('OA', "OA"), ('Kappa', "Cohen's kappa"), ('Common_Valid_Ratio', "Common valid ratio")]
    for region, d in tm.groupby('Region'):
        tids = tile_order(d, main)
        years = sorted(d['Year'].unique())
        common = d.pivot_table(index='TID', columns='Year', values='Common_Valid_Ratio').reindex(index=tids, columns=years)
        muted = (common < MIN_COMMON_RATIO).to_numpy()
        fig, axes = plt.subplots(1, 3, figsize=(3 * (0.62 * len(years) + 1.2) + 2.6, 0.32 * len(tids) + 2.4),
                                 sharey=True, layout="constrained")
        for k, (ax, (value, title)) in enumerate(zip(axes, panels)):
            table = d.pivot_table(index='TID', columns='Year', values=value).reindex(index=tids, columns=years)
            image = draw_heatmap(ax, table, labels, cmap, k == 0, True, vmax=1.0, fmt="{:.0f}", fontsize=7,
                                 muted=muted if value != 'Common_Valid_Ratio' else None)
            ax.set_title(title, loc='left', fontsize=11)
        add_colorbar(fig, image, axes.tolist(), "%", 0.02)
        fig.suptitle(f"{region_name(region)}: agreement per benchmark tile and year", x=0.01, ha='left', fontsize=12)
        add_note(fig, note)
        save(fig, out_dir, f"tile_agreement_heatmap_{region}")


def tile_composition(conf_tile):
    """MOLCA and CCI class shares of the tile's common valid pixels, per year (long form)."""
    rows = []
    for year, g in conf_tile.groupby('Year'):
        total = g['Pixels'].sum()
        ref = g.groupby(f'{REF}_Class')['Pixels'].sum()
        cci = g.groupby('CCI_Class')['Pixels'].sum()
        for cls in sorted(set(ref.index) | set(cci.index)):
            rows.append({'Year': year, 'Class': cls, f'{REF}_Pixels': int(ref.get(cls, 0)),
                         'CCI_Pixels': int(cci.get(cls, 0)), f'{REF}_Share': ref.get(cls, 0) / total,
                         'CCI_Share': cci.get(cls, 0) / total})
    return pd.DataFrame(rows)


def draw_tile_composition(ax, comp, years, labels):
    """Two stacked bars per year: MOLCA and CCI class shares of the tile's common pixels."""
    order = stack_order(set(comp['Class']))
    ticks, ticklabels, y = [], [], 0.0
    for year in years:
        c = comp[comp['Year'] == year].set_index('Class')
        for who, column in ((REF, f'{REF}_Share'), ("CCI", 'CCI_Share')):
            left = 0.0
            for cls in order:
                width = float(c[column].get(cls, 0.0)) if not c.empty else 0.0
                if width > 0:
                    ax.barh(y, width, left=left, height=0.8, color=map_color(cls), edgecolor=SURFACE, linewidth=0.8)
                left += width
            ticks.append(y)
            ticklabels.append(f"{labels[year].replace(chr(10), ' ')}  {who}" if who == REF else who)
            y += 0.9
        y += 0.6  # gap between years
    ax.set_yticks(ticks, ticklabels, fontsize=7)
    ax.set_ylim(y - 0.6, -0.6)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    style_axes(ax)
    handles = [plt.Rectangle((0, 0), 1, 1, color=map_color(c)) for c in order]
    ax.legend(handles, order, loc='upper left', bbox_to_anchor=(1.01, 1), frameon=False, fontsize=7.5, handlelength=1.1)


def plot_tile(tid, region, d_tile, pm_region, conf_tile, labels, main, out_dir):
    years = sorted(d_tile['Year'])
    fig = plt.figure(figsize=(15, 10), layout="constrained")
    grid = fig.add_gridspec(2, 2, width_ratios=[1, 1.15], height_ratios=[1, 1.35])
    ax_acc, ax_cov = fig.add_subplot(grid[0, 0]), fig.add_subplot(grid[0, 1])
    ax_comp, ax_conf = fig.add_subplot(grid[1, 0]), fig.add_subplot(grid[1, 1])

    # OA / kappa of the tile, the region's pooled OA as reference
    ref_oa = pm_region[pm_region['Product'] == main].sort_values('Year')
    ax_acc.plot(ref_oa['Year'], ref_oa['OA'], color=AXIS, linewidth=3, zorder=1)
    if not ref_oa.empty:
        ax_acc.annotate("Region OA", (ref_oa['Year'].iloc[-1], ref_oa['OA'].iloc[-1]), xytext=(6, 0),
                        textcoords="offset points", va='center', fontsize=8, color=MUTED)
    for metric, (linestyle, marker) in METRIC_STYLES.items():
        draw_metric_lines(ax_acc, d_tile, metric, CATEGORICAL[0], main, linestyle, marker)
        first = d_tile.sort_values('Year').head(1)
        ax_acc.annotate(metric, (first['Year'].iloc[0], first[metric].iloc[0]), xytext=(-10, 0),
                        textcoords="offset points", ha='right', va='center', fontsize=9, color=INK_2)
    ax_acc.set_ylim(min(0.0, float(np.nanmin(d_tile[['OA', 'Kappa']].to_numpy()))), 1.0)
    ax_acc.set_title("OA and kappa (2019: hollow, other product)", loc='left', fontsize=11)
    ax_acc.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax_acc.set_axisbelow(True)
    style_axes(ax_acc)
    style_year_axis(ax_acc, years, labels, True)

    # coverage: MOLCA valid ratio and the share labelled in both maps
    x = np.arange(len(years))
    dt = d_tile.set_index('Year').loc[years]
    valid = dt[f'{REF}_Valid_Pixels'] / dt['Tile_Pixels']
    for offset, values, color, name in ((-0.2, valid, CATEGORICAL[0], f"{REF} valid ratio"),
                                        (0.2, dt['Common_Valid_Ratio'], CATEGORICAL[1], "Labelled in both maps")):
        ax_cov.bar(x + offset, values, width=0.38, color=color, alpha=0.7, edgecolor=SURFACE, label=name)
        for xi, v in zip(x + offset, values):
            ax_cov.annotate(f"{v:.0%}", (xi, v), xytext=(0, 2), textcoords="offset points", ha='center',
                            va='bottom', fontsize=7, color=INK_2)
    ax_cov.set_xticks(x, [labels[y] for y in years], fontsize=8)
    ax_cov.set_ylim(0, 1.12)
    ax_cov.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax_cov.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax_cov.set_axisbelow(True)
    ax_cov.legend(frameon=False, fontsize=8, loc='upper left', ncol=2)
    ax_cov.set_title("Share of the tile", loc='left', fontsize=11)
    style_axes(ax_cov)

    comp = tile_composition(conf_tile)
    draw_tile_composition(ax_comp, comp, years, labels)
    ax_comp.set_title("Class composition of the common valid pixels", loc='left', fontsize=11)

    table, records = confusion_table(conf_tile, years, TOP_TILE_CONFUSIONS)
    if not table.empty:
        vmax = max(float(np.nanmax(table.to_numpy(dtype=float))), 1e-6)
        image = draw_heatmap(ax_conf, table, labels, heat_cmap(), True, True, vmax=vmax, fmt="{:.0f}", fontsize=7)
        add_colorbar(fig, image, [ax_conf], "Share of the MOLCA class (%)", 0.05)
    else:
        ax_conf.axis('off')
    ax_conf.set_title(f"Main confusions (MOLCA class as CCI class), % of the MOLCA class", loc='left', fontsize=11)

    fig.suptitle(f"Tile {tid}, {region_name(region)}: CCI HRLC vs MOLCA by year", x=0.01, ha='left', fontsize=13)
    fig.text(0.01, 0, "\n".join([
        "OA, kappa, composition and confusions: on the tile's pixels labelled in both MOLCA and CCI. Share of the tile: "
        "on all its pixels.",
        "Grey line: OA of the whole region (all its tiles together).",
        "2019: static MOLCA (10 m) vs CCI HRLC10, hollow markers; other years: historic MOLCA (30 m) vs CCI HRLC30.",
        "Values such as 1.5e-1 are non-zero and too small for the cell precision.",
        "Maps of this tile (comparator.py): column Comparison_Figure in data/tile_agreement.csv.",
    ]), fontsize=8, color=MUTED, ha='left', va='top', linespacing=1.5)
    save(fig, out_dir, f"tile_{tid}_{region}")
    comp.insert(0, 'TID', tid)
    comp.insert(0, 'Region', region)
    if not records.empty:
        records.insert(0, 'TID', tid)
        records.insert(0, 'Region', region)
    return comp, records


CLASS_ABBREV = {'Forest': 'Fo', 'Shrubland': 'Sh', 'Grassland': 'Gr', 'Cropland': 'Cr', 'Wetland': 'We',
                'Water': 'Wa', 'Bareland': 'Ba', 'Built-up': 'Bu', 'Permanent ice and snow': 'Ic',
                'Lichens and mosses': 'Li'}


DOMINANT_NOTE = "\n".join([
    "Cell: the class that covers most of the tile's pixels labelled in both MOLCA and CCI; number = that share (%).",
    "Outlined (CCI panel): CCI's dominant class differs from MOLCA's.   – : no comparison for this tile and year.",
    "Columns: tiles in TID order. Colours: MOLCA map legend.",
    "2019: static MOLCA (10 m) vs CCI HRLC10; other years: historic MOLCA (30 m) vs CCI HRLC30.",
])


def dominant_classes(tl):
    """Dominant class (largest share of the pixels labelled in both maps) per region, year, tile and map."""
    rows = []
    for (region, year, tid), g in tl.groupby(['Region', 'Year', 'TID']):
        total = g['Pixels'].sum()
        for name, column in ((REF, f'{REF}_Class'), ('CCI', 'CCI_Class')):
            shares = g.groupby(column)['Pixels'].sum() / total
            rows.append({'Region': region, 'Year': year, 'TID': tid, 'Map': name, 'Class': shares.idxmax(),
                         'Share': shares.max()})
    return pd.DataFrame(rows)


def draw_dominant_grid(ax, wide_class, wide_share, differs, show_x):
    """Year x tile grid: fill = map legend colour of the class, text = class abbreviation and share (%)."""
    n_rows, n_cols = wide_class.shape
    for i in range(n_rows):
        for j in range(n_cols):
            cls = wide_class.iat[i, j]
            if pd.isna(cls):
                ax.text(j, i, "–", ha='center', va='center', fontsize=7, color=MUTED)
                continue
            color = map_color(cls)
            ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, facecolor=color, edgecolor=SURFACE, linewidth=1.5))
            if differs is not None and bool(differs.iat[i, j]):
                # same colour as the cell text, so the outline shows on dark (Forest) and light fills alike
                ax.add_patch(plt.Rectangle((j - 0.4, i - 0.4), 0.8, 0.8, facecolor='none',
                                           edgecolor=text_color_on(color), linewidth=1.8, zorder=3))
            ax.text(j, i, f"{CLASS_ABBREV.get(cls, str(cls)[:2])}\n{wide_share.iat[i, j] * 100:.0f}", ha='center',
                    va='center', fontsize=6.5, color=text_color_on(color), linespacing=0.95, zorder=4)
    ax.set_xlim(-0.5, n_cols - 0.5)
    ax.set_ylim(n_rows - 0.5, -0.5)
    ax.set_xticks(range(n_cols), wide_class.columns if show_x else [], rotation=90, fontsize=8)
    ax.set_yticks(range(n_rows), wide_class.index, fontsize=8)
    style_axes(ax)


def plot_dominant_classes(tl, out_dir, data_dir, labels):
    dom = dominant_classes(tl)
    for region, d in dom.groupby('Region'):
        years = sorted(d['Year'].unique())
        tids = sorted(d['TID'].unique())
        ylabels = [labels[y].replace("\n", " ") for y in years]
        wide = {}
        for name in (REF, 'CCI'):
            m = d[d['Map'] == name]
            wide[name] = (m.pivot(index='Year', columns='TID', values='Class').reindex(index=years, columns=tids),
                          m.pivot(index='Year', columns='TID', values='Share').reindex(index=years, columns=tids))
            out = wide[name][0].copy()
            out.index.name = 'Year'
            data_dir.mkdir(parents=True, exist_ok=True)
            out.to_csv(data_dir / f"tile_dominant_class_{name}_{region}.csv")
            print(f"-> Saved data: {data_dir / f'tile_dominant_class_{name}_{region}'}.csv")
        differs = (wide['CCI'][0] != wide[REF][0]) & wide['CCI'][0].notna() & wide[REF][0].notna()

        fig, axes = plt.subplots(2, 1, figsize=(0.42 * len(tids) + 2.6, 0.38 * len(years) * 2 + 2.6),
                                 layout="constrained")
        for k, (ax, name) in enumerate(zip(axes, (REF, 'CCI'))):
            draw_dominant_grid(ax, *wide[name], differs if name == 'CCI' else None, k == 1)
            ax.set_yticks(range(len(years)), ylabels, fontsize=8)
            ax.set_title(f"{name} dominant class" + (" (outlined: differs from MOLCA)" if name == 'CCI' else ""),
                         loc='left', fontsize=11)
        present = sorted(set(d['Class']), key=lambda c: list(CLASS_ABBREV).index(c) if c in CLASS_ABBREV else 99)
        handles = [plt.Rectangle((0, 0), 1, 1, color=map_color(c)) for c in present]
        fig.legend(handles, [f"{CLASS_ABBREV.get(c, c[:2])} {c}" for c in present], loc='outside right upper',
                   frameon=False, fontsize=8, handlelength=1.1)
        fig.suptitle(f"{region_name(region)}: dominant class per tile and year", x=0.01, ha='left', fontsize=12)
        # one statement per line; add_note would re-wrap them into one paragraph
        fig.text(0.01, 0, DOMINANT_NOTE, fontsize=8, color=MUTED, ha='left', va='top', linespacing=1.5)
        save(fig, out_dir, f"tile_dominant_class_{region}")
    save_data(dom.sort_values(['Region', 'TID', 'Year', 'Map']), data_dir, "tile_dominant_class")


def plot_per_tile(tm, tl, pm, out_dir, data_dir, labels, main):
    plot_tile_heatmaps(tm, out_dir, labels, main)
    plot_dominant_classes(tl, out_dir, data_dir, labels)
    tile_dir = out_dir / "tiles"
    tile_dir.mkdir(parents=True, exist_ok=True)
    comps, confs = [], []
    for (region, tid), d_tile in tm.groupby(['Region', 'TID']):
        conf_tile = tl[(tl['Region'] == region) & (tl['TID'] == tid)]
        comp, records = plot_tile(tid, region, d_tile, pm[pm['Region'] == region], conf_tile, labels, main, tile_dir)
        comps.append(comp)
        confs.append(records)
    save_data(pd.concat(comps, ignore_index=True), data_dir, "tile_class_composition")
    confs = [c for c in confs if not c.empty]
    if confs:
        save_data(pd.concat(confs, ignore_index=True), data_dir, "tile_main_confusions")


# ------------------------------------------------------------------- main ----

def plot_all(pack_dir, out_dir=None):
    pack_dir = Path(pack_dir)
    out_dir = Path(out_dir) if out_dir else pack_dir / "figures"
    data_dir = out_dir / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    pm, pc, pl, tm, tl = load_pack(pack_dir)
    if pm.empty:
        print(f"No {REF} rows in {pack_dir}; was the pack built with --map_name {REF}?")
        return
    labels, main = year_labels(pm)
    with plt.style.context('default'), plt.rc_context(RC):
        plot_agreement(pm, out_dir, data_dir, labels, main)
        plot_ua_pa(pc, out_dir, data_dir, labels)
        plot_share_diff(pc, out_dir, data_dir, labels)
        plot_main_confusions(pl, out_dir, data_dir, labels)
        plot_tiles(tm, out_dir, data_dir, labels)
        plot_per_tile(tm, tl, pm, out_dir, data_dir, labels, main)


def main():
    parser = argparse.ArgumentParser(description="Plot MOLCA vs CCI HRLC benchmarking figures (PNG + SVG + data CSV).")
    parser.add_argument("--pack_dir", required=True, help="Output directory of build_cci_benchmark_pack.py --map_name MOLCA.")
    parser.add_argument("--out_dir", default=None, help="Directory for the figures. Defaults to <pack_dir>/figures.")
    args = parser.parse_args()
    plot_all(args.pack_dir, args.out_dir)


if __name__ == "__main__":
    main()
