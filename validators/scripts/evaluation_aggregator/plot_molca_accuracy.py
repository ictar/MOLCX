#!/usr/bin/env python
"""
Point-validation and class-composition figures from compiled_evaluation_overall.csv
(written by aggregate_molca_results.py).

  accuracy_by_year_<Region> / accuracy_by_year_all_regions
      overall accuracy and Cohen's kappa per year, 95% intervals: on one 0-1 axis per region (OA solid,
      kappa dashed), in separate panels for all regions. Years of the
      main product are joined; years of another product (e.g. the static 2019 map) are hollow
      markers and not joined, since resolution and validation samples differ.
  class_pa_ua_heatmap_<Region> / class_pa_ua_heatmap_all_regions
      producer's and user's accuracy per class and year; cells resting on fewer than 30 samples
      are greyed.
  class_samples_heatmap_<Region> / class_samples_heatmap_all_regions
      number of reference samples per class and year (text) and their share of the year's
      samples (colour).

Every figure is written as PNG and SVG, and the plotted values as CSV in <out_dir>/data:
  accuracy_by_year.csv (value, 95% interval, samples), class_pa_ua.csv (PA / UA, the samples they rest
  on, greyed flag), class_samples.csv (samples and share of the year's samples).
Valid ratio and class distribution figures: plot_molca_valid_ratio.py. Styling and table helpers are
shared with the MOLCOPA figures.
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
    CATEGORICAL, GRID, INK_2, MUTED, RC, SURFACE, draw_heatmap, region_name, save, style_axes,
)
from plot_molca_valid_ratio import main_product, pixel_sizes, save_data, year_labels
from plot_molcopa_accuracy import (
    MIN_SAMPLES, add_colorbar, add_note, draw_sample_heatmap, heat_cmap, kappa_interval, pa_ua_tables,
    present_classes, repel_labels, wilson_interval,
)

METRICS = {'overall_oa': "Overall accuracy (OA)", 'overall_kappa': "Cohen's kappa"}
INTERVAL_NOTE = "Bars: 95% intervals (Wilson for OA, normal approximation for kappa)."
PA_UA_NOTE = (f"Values in %. Grey cells: fewer than {MIN_SAMPLES} samples (PA: reference samples of the class, "
              f"UA: samples mapped as the class). –: PA without reference samples, UA without samples mapped as the class.\n"
              f"Values such as 1.5e-1 are non-zero and too small for the cell precision.")


# ------------------------------------------------------------------ helpers ----

def class_columns(overall):
    return [c[len('samples_'):] for c in overall.columns if c.startswith('samples_')]


def interval(metric, row):
    if metric == 'overall_kappa':
        return kappa_interval(row['overall_kappa'], row['overall_oa'], row['total_samples'])
    return wilson_interval(row['overall_oa'], row['total_samples'])


def as_year_columns(df):
    """
    The MOLCOPA table helpers take one row per strategy ('threshold', 'overall_acc'); here every
    year plays that role.
    """
    return df.rename(columns={'year': 'threshold', 'overall_oa': 'overall_acc'})


def validated(ov):
    return ov[ov['overall_oa'].notna() & (ov['total_samples'] > 0)]


def no_validation_note(ov, regions):
    missing = ov[ov['region'].isin(regions) & ov['overall_oa'].isna()]
    if missing.empty:
        return None
    years = ", ".join(str(y) for y in sorted(missing['year'].unique()))
    return f"No validation samples for {years}."


def join_notes(*notes):
    return "  ".join(n for n in notes if n)


# --------------------------------------------------------- accuracy by year ----

# Single-region figures draw both metrics on one 0-1 axis, told apart by line style and marker
METRIC_STYLES = {'overall_oa': ('-', 'o', 'OA'), 'overall_kappa': ('--', 's', 'Kappa')}


def draw_accuracy_by_year(ax, d, metric, color, main, linestyle='-', marker='o'):
    """One region: the main product as a line, other products as hollow markers; 95% interval bars."""
    d = d.sort_values('year')
    for product, g in d.groupby('product', sort=False):
        lows, highs = zip(*(interval(metric, r) for _, r in g.iterrows()))
        values = g[metric].to_numpy(dtype=float)
        err = np.vstack([values - np.array(lows), np.array(highs) - values])
        ax.errorbar(g['year'], values, yerr=np.nan_to_num(err), fmt='none', ecolor=color, elinewidth=1.2,
                    alpha=0.45, capsize=0, zorder=2)
        if product == main:
            ax.plot(g['year'], values, color=color, linewidth=2, linestyle=linestyle, marker=marker, markersize=7,
                    markeredgecolor=SURFACE, markeredgewidth=1.5, zorder=3)
        else:
            ax.scatter(g['year'], values, s=56, marker=marker, facecolor=SURFACE, edgecolor=color, linewidth=2, zorder=4)


def style_accuracy_axes(ax, metric, years, low):
    ax.set_title(METRICS[metric], loc='left', fontsize=11)
    ax.set_xticks(years, [str(y) for y in years], rotation=35 if len(years) > 5 else 0)
    ax.set_ylim(low, 1.0)
    if metric == 'overall_oa':
        ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axes(ax)


def lower_limit(df):
    """Shared y floor for both panels: the lowest interval end, rounded down to 0.1 (at most 0.5)."""
    lows = [interval(m, r)[0] for m in METRICS for _, r in df.iterrows()]
    lows = [v for v in lows if not np.isnan(v)]
    return min(0.5, np.floor(min(lows) * 10) / 10) if lows else 0.5


def product_legend(target, color, products, main, **kwargs):
    """Filled = main product (joined), hollow = other products; the metric is named on the lines."""
    handles, labels = [], []
    for p in [main] + sorted(set(products) - {main}):
        if p == main:
            handles.append(plt.Line2D([], [], color=color, linewidth=2, marker='o', markersize=7,
                                      markeredgecolor=SURFACE, markeredgewidth=1.5))
            labels.append(f"{p} product (joined)")
        else:
            handles.append(plt.Line2D([], [], linestyle='none', marker='o', markersize=7,
                                      markerfacecolor=SURFACE, markeredgecolor=color, markeredgewidth=2))
            labels.append(f"{p} product (not joined)")
    target.legend(handles, labels, frameon=False, ncol=len(handles), **kwargs)


def accuracy_data(val, main):
    rows = []
    for _, r in val.sort_values(['region', 'year']).iterrows():
        for metric, name in (('overall_oa', 'OA'), ('overall_kappa', 'Kappa')):
            low, high = interval(metric, r)
            rows.append({'region': r['region'], 'year': r['year'], 'product': r['product'], 'metric': name,
                         'value': r[metric], 'ci95_low': low, 'ci95_high': high, 'samples': r['total_samples'],
                         'joined_in_line': r['product'] == main})
    return pd.DataFrame(rows)


def plot_accuracy_by_year(ov, out_dir, data_dir):
    val = validated(ov)
    regions = sorted(val['region'].unique())
    main = main_product(val)

    for region in regions:
        d = val[val['region'] == region]
        years = sorted(d['year'].unique())
        fig, ax = plt.subplots(figsize=(7.5, 4.2), layout="constrained")
        for metric, (linestyle, marker, name) in METRIC_STYLES.items():
            draw_accuracy_by_year(ax, d, metric, CATEGORICAL[0], main, linestyle, marker)
            # direct label left of the first point of the line (no legend box for the metrics)
            first = d[d['product'] == main].sort_values('year').head(1)
            if first.empty:
                first = d.sort_values('year').head(1)
            ax.annotate(name, (first['year'].iloc[0], first[metric].iloc[0]), xytext=(-12, 0),
                        textcoords="offset points", ha='right', va='center', fontsize=9, color=INK_2)
        ax.set_xticks(years, [str(y) for y in years])
        span = max(years) - min(years) or 1
        ax.set_xlim(min(years) - 0.16 * span, max(years) + 0.05 * span)  # room for the direct labels
        ax.set_ylim(lower_limit(d), 1.0)
        ax.set_ylabel("OA / Cohen's kappa")
        ax.yaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        style_axes(ax)
        fig.suptitle(f"{region_name(region)}: point-validation accuracy by year", x=0.01, ha='left', fontsize=12)
        if d['product'].nunique() > 1:
            # inside the empty lower part of the axes: a legend above the plot collides with long titles
            product_legend(ax, CATEGORICAL[0], d['product'].unique(), main, loc='lower right')
        add_note(fig, join_notes("OA and kappa share the 0–1 axis (OA 0.90 = 90%).", INTERVAL_NOTE,
                                 no_validation_note(ov, [region])))
        save(fig, out_dir, f"accuracy_by_year_{region}")

    # All regions: colour = region, direct labels at the last year of the main product
    colors = {r: CATEGORICAL[i] for i, r in enumerate(regions)}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), layout="constrained")
    low = lower_limit(val)
    for ax, metric in zip(axes, METRICS):
        annotations = []
        for region in regions:
            d = val[val['region'] == region]
            draw_accuracy_by_year(ax, d, metric, colors[region], main)
            last = d[d['product'] == main].sort_values('year').tail(1)
            if not last.empty:
                annotations.append(ax.annotate(
                    region_name(region), (last['year'].iloc[0], last[metric].iloc[0]), xytext=(-8, 8),
                    textcoords="offset points", ha='right', va='bottom', fontsize=8, color=INK_2))
        style_accuracy_axes(ax, metric, sorted(val['year'].unique()), low)
        repel_labels(ax, annotations)
    fig.suptitle("Point-validation accuracy by year", x=0.01, ha='left', fontsize=13)
    handles = [plt.Line2D([], [], color=colors[r], linewidth=2, marker='o', markersize=7,
                          markeredgecolor=SURFACE, markeredgewidth=1.5) for r in regions]
    labels = [region_name(r) for r in regions]
    for p in sorted(set(val['product']) - {main}):
        handles.append(plt.Line2D([], [], linestyle='none', marker='o', markersize=7,
                                  markerfacecolor=SURFACE, markeredgecolor=MUTED, markeredgewidth=2))
        labels.append(f"{p} product (not joined)")
    fig.legend(handles, labels, frameon=False, ncol=len(handles), loc='outside upper right')
    add_note(fig, join_notes(INTERVAL_NOTE, no_validation_note(ov, regions)))
    save(fig, out_dir, "accuracy_by_year_all_regions")
    save_data(accuracy_data(val, main), data_dir, "accuracy_by_year")


# ---------------------------------------------------------------- heatmaps ----

def region_tables(val, region, years, classes, maker):
    """maker(df in strategy form, years, classes) for one region, with every year in `years` as a column."""
    d = as_year_columns(val[val['region'] == region])
    return maker(d, years, classes)


def pa_ua_data(val, classes):
    """PA / UA per region, year and class with the samples they rest on (same rules as the heatmap cells)."""
    rows = []
    for _, r in val.sort_values(['region', 'year']).iterrows():
        for cls in present_classes(val[val['region'] == r['region']], classes):
            n_ref, pa, ua = r[f'samples_{cls}'], r[f'PA_{cls}'], r[f'UA_{cls}']
            # samples mapped as the class, from PA = TP / n_ref and UA = TP / n_mapped
            n_mapped = pa * n_ref / ua if (not pd.isna(ua) and ua > 0 and n_ref > 0) else (0 if pd.isna(ua) else np.nan)
            for metric, value, n in (('PA', pa, n_ref), ('UA', ua, n_mapped)):
                rows.append({'region': r['region'], 'year': r['year'], 'product': r['product'], 'class': cls,
                             'metric': metric, 'value': value, 'samples': n,
                             'greyed_below_min_samples': bool(not pd.isna(value) and (pd.isna(n) or n < MIN_SAMPLES))})
    return pd.DataFrame(rows)


def plot_pa_ua(ov, out_dir, data_dir, classes, labels):
    val = validated(ov)
    regions = sorted(val['region'].unique())
    cmap = heat_cmap()

    def panels(fig_axes, region, years, region_classes, first_row, last_row):
        pa, ua, pa_muted, ua_muted = region_tables(val, region, years, region_classes, pa_ua_tables)
        image = None
        for k, (ax, table, muted, name) in enumerate(zip(fig_axes, (pa, ua), (pa_muted, ua_muted),
                                                         ("Producer's accuracy (PA)", "User's accuracy (UA)"))):
            image = draw_heatmap(ax, table, labels, cmap, k == 0, last_row, 1.0, "{:.0f}", 8, muted=muted)
            if first_row:
                ax.set_title(name, loc='left', fontsize=11)
        return image

    for region in regions:
        d = val[val['region'] == region]
        years = sorted(d['year'].unique())
        region_classes = present_classes(d, classes)
        fig, axes = plt.subplots(1, 2, figsize=(2 * (0.62 * len(years) + 1.6) + 2.2, 0.42 * len(region_classes) + 2.2),
                                 sharey=True, layout="constrained")
        image = panels(axes, region, years, region_classes, True, True)
        add_colorbar(fig, image, axes.tolist(), "Accuracy", 0.04)
        fig.suptitle(f"{region_name(region)}: class accuracy by year", x=0.01, ha='left', fontsize=12)
        add_note(fig, PA_UA_NOTE)
        save(fig, out_dir, f"class_pa_ua_heatmap_{region}")

    # All regions: one row per region, same year columns for every row ('–' where a region has no data)
    years = sorted(val['year'].unique())
    per_region = {r: present_classes(val[val['region'] == r], classes) for r in regions}
    heights = [len(per_region[r]) for r in regions]
    fig, axes = plt.subplots(len(regions), 2, figsize=(2 * (0.55 * len(years) + 1.6) + 2.6, 0.38 * sum(heights) + 3),
                             gridspec_kw={'height_ratios': heights}, squeeze=False, layout="constrained")
    for i, region in enumerate(regions):
        image = panels(axes[i], region, years, per_region[region], i == 0, i == len(regions) - 1)
        axes[i][0].set_ylabel(region_name(region), fontsize=10, color=INK_2)
    add_colorbar(fig, image, axes.ravel().tolist(), "Accuracy", 0.025)
    fig.suptitle("Class accuracy by year", x=0.01, ha='left', fontsize=13)
    add_note(fig, PA_UA_NOTE + " Also – where a region has no validation for the year.")
    save(fig, out_dir, "class_pa_ua_heatmap_all_regions")
    save_data(pa_ua_data(val, classes), data_dir, "class_pa_ua")


def sample_counts(d, years, classes):
    d = d.set_index('threshold')
    return pd.DataFrame({y: [d.at[y, f'samples_{c}'] if y in d.index else np.nan for c in classes]
                         for y in years}, index=classes)


def samples_data(val, classes):
    rows = []
    for _, r in val.sort_values(['region', 'year']).iterrows():
        for cls in present_classes(val[val['region'] == r['region']], classes):
            rows.append({'region': r['region'], 'year': r['year'], 'product': r['product'], 'class': cls,
                         'samples': r[f'samples_{cls}'], 'share_of_year': r[f'samples_{cls}'] / r['total_samples']})
    return pd.DataFrame(rows)


def plot_samples(ov, out_dir, data_dir, classes, labels):
    val = validated(ov)
    regions = sorted(val['region'].unique())
    cmap = heat_cmap()
    note = "Text: reference samples; colour: share of the year's samples; grey: fewer than 30."

    def vmax_of(tables):
        return max(float(np.nanmax((t / t.sum(axis=0).replace(0, np.nan)).to_numpy(dtype=float))) for t in tables)

    for region in regions:
        d = val[val['region'] == region]
        years = sorted(d['year'].unique())
        counts = region_tables(val, region, years, present_classes(d, classes), sample_counts)
        fig, ax = plt.subplots(figsize=(0.75 * len(years) + 3.6, 0.42 * len(counts) + 2.2), layout="constrained")
        image = draw_sample_heatmap(ax, counts, labels, cmap, vmax_of([counts]), True, True)
        add_colorbar(fig, image, [ax], "Share of the year's samples", 0.06)
        fig.suptitle(f"{region_name(region)}: reference samples per class", x=0.01, ha='left', fontsize=12)
        add_note(fig, note)
        save(fig, out_dir, f"class_samples_heatmap_{region}")

    years = sorted(val['year'].unique())
    tables = {r: region_tables(val, r, years, present_classes(val[val['region'] == r], classes), sample_counts)
              for r in regions}
    top = vmax_of(tables.values())
    heights = [len(t) for t in tables.values()]
    fig, axes = plt.subplots(len(regions), 1, figsize=(0.7 * len(years) + 4, 0.38 * sum(heights) + 3),
                             gridspec_kw={'height_ratios': heights}, squeeze=False, layout="constrained")
    for i, region in enumerate(regions):
        image = draw_sample_heatmap(axes[i][0], tables[region], labels, cmap, top, True, i == len(regions) - 1)
        axes[i][0].set_ylabel(region_name(region), fontsize=10, color=INK_2)
    add_colorbar(fig, image, axes.ravel().tolist(), "Share of the year's samples", 0.04)
    fig.suptitle("Reference samples per class", x=0.01, ha='left', fontsize=13)
    add_note(fig, note + " – = no validation for the year.")
    save(fig, out_dir, "class_samples_heatmap_all_regions")
    save_data(samples_data(val, classes), data_dir, "class_samples")


# --------------------------------------------------------------------- main ----

def plot_all(in_dir, out_dir=None):
    in_dir = Path(in_dir)
    out_dir = Path(out_dir) if out_dir else in_dir / "figures"
    overall_csv = in_dir / "compiled_evaluation_overall.csv"
    if not overall_csv.exists():
        print(f"{overall_csv} not found; no MOLCA figures generated.")
        return
    ov = pd.read_csv(overall_csv)
    if 'product' not in ov.columns:
        ov['product'] = 'MOLCA'  # older compiled CSVs: one product
    out_dir.mkdir(parents=True, exist_ok=True)
    data_dir = out_dir / "data"
    classes = class_columns(ov)
    valid_ratio_csv = in_dir / "compiled_evaluation_valid_ratio.csv"
    sizes = pixel_sizes(pd.read_csv(valid_ratio_csv)) if valid_ratio_csv.exists() else {}
    val = validated(ov)
    if val.empty:
        print("No point-validation results; no accuracy figures generated.")
        return
    labels = year_labels(val, sizes)

    # Start from matplotlib's defaults: the caller may have changed the global style (aggregate_molca_results.py
    # calls sns.set_theme, whose grid lines and larger fonts would otherwise leak into these figures)
    with plt.style.context('default'), plt.rc_context(RC):
        plot_accuracy_by_year(ov, out_dir, data_dir)
        plot_pa_ua(ov, out_dir, data_dir, classes, labels)
        plot_samples(ov, out_dir, data_dir, classes, labels)


def main():
    parser = argparse.ArgumentParser(description="Plot MOLCA point-validation figures (PNG + SVG + data CSV).")
    parser.add_argument("--in_dir", required=True, help="Output directory of aggregate_molca_results.py.")
    parser.add_argument("--out_dir", default=None, help="Directory for the figures. Defaults to <in_dir>/figures.")
    args = parser.parse_args()
    plot_all(args.in_dir, args.out_dir)


if __name__ == "__main__":
    main()
