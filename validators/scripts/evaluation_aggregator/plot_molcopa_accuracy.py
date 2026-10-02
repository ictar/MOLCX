#!/usr/bin/env python
"""
Point-validation figures from compiled_molcopa_overall.csv (written by aggregate_molcopa_results.py).
Only rows with a validation set are used.

  accuracy_vs_coverage_<Region>_<Year> / accuracy_vs_coverage_all_regions_<Year>
      overall accuracy and Cohen's kappa (separate panels, 95% intervals) against the valid
      pixel ratio of the map, one colour per validation set; the Majority family is joined
      in threshold order.
  class_pa_ua_heatmap_<Region>_<Set>_<Year> / class_pa_ua_heatmap_<Set>_all_regions_<Year>
      producer's and user's accuracy per class and strategy; cells resting on fewer than
      30 samples are greyed.
  class_samples_heatmap_<Region>_<Year> / class_samples_heatmap_all_regions_<Year>
      number of reference samples per class and strategy (text) and their share of the
      strategy's samples (colour).
  class_samples_bars_<Region>_<Year> / class_samples_bars_all_regions_<Year>
      the same samples as stacked bars (length = number of samples).

Every figure is written as PNG and SVG.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import FuncFormatter, PercentFormatter

from plot_molcopa_valid_ratio import (
    AXIS, CATEGORICAL, CLASS_COLORS, GRID, INK, INK_2, MUTED, RC, SEQUENTIAL_BLUE, SURFACE, draw_heatmap, ordered_thresholds, region_name, save, stack_order, style_axes, text_color_on,
)

MIN_SAMPLES = 30
MAJORITY_PREFIX = 'Majority_'
SAMPLE_NOTE = (f"Grey cells: fewer than {MIN_SAMPLES} samples (PA: reference samples, UA: samples mapped as the class); "
               f"– = no reference samples.")


# ------------------------------------------------------------------ helpers ----

def class_columns(overall):
    return [c[len('samples_'):] for c in overall.columns if c.startswith('samples_')]


def wilson_interval(p, n, z=1.96):
    if n <= 0 or pd.isna(p):
        return np.nan, np.nan
    n = float(n)  # pixel counts (~1e9) would overflow int64 in n ** 2
    denom = 1 + z ** 2 / n
    centre = (p + z ** 2 / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / denom
    return centre - half, centre + half


def kappa_interval(kappa, oa, n, z=1.96):
    """Approximate interval, SE = sqrt(OA (1 - OA) / (n (1 - pe)^2)) with pe = (OA - kappa) / (1 - kappa)."""
    if n <= 0 or pd.isna(kappa) or pd.isna(oa) or kappa >= 1:
        return np.nan, np.nan
    n = float(n)
    pe = (oa - kappa) / (1 - kappa)
    se = np.sqrt(oa * (1 - oa) / (n * (1 - pe) ** 2))
    return kappa - z * se, kappa + z * se


def metric_interval(metric, row):
    if metric == 'kappa':
        return kappa_interval(row['kappa'], row['overall_acc'], row['supports'])
    return wilson_interval(row['overall_acc'], row['supports'])


METRIC_LABELS = {'overall_acc': "Overall accuracy (OA)", 'kappa': "Cohen's kappa"}


def set_colors(sets):
    return {s: CATEGORICAL[i] for i, s in enumerate(sets)}


def region_year_title(region, year):
    return f"{region_name(region)} {year}"


def present_classes(df, classes):
    """Classes with at least one reference sample, most samples first."""
    totals = {c: df[f'samples_{c}'].sum() for c in classes}
    return sorted([c for c in classes if totals[c] > 0], key=lambda c: -totals[c])


def percent_axis(axis):
    axis.set_major_formatter(PercentFormatter(1.0, decimals=0))


def thousands(value, _pos=None):
    return f"{value:,.0f}"


def heat_cmap():
    cmap = LinearSegmentedColormap.from_list("heat", SEQUENTIAL_BLUE)
    cmap.set_bad(SURFACE)
    return cmap


def add_colorbar(fig, image, axes, label, fraction, formatter=None):
    cbar = fig.colorbar(image, ax=axes, fraction=fraction, pad=0.02)
    cbar.set_label(label, color=INK_2)
    cbar.ax.yaxis.set_major_formatter(formatter or PercentFormatter(1.0))
    cbar.outline.set_visible(False)
    cbar.ax.tick_params(length=0)


def add_note(fig, note):
    fig.text(0.01, 0, note, fontsize=8, color=MUTED, ha='left', va='top')


# ------------------------------------------------------ accuracy vs coverage ----

def strategy_labels(d, thresholds, thr_labels, metric='overall_acc'):
    """One label per strategy position; strategies within 0.5 pp in coverage and the metric share a label."""
    groups = []
    for thr in thresholds:
        if thr not in d.index or pd.isna(d.at[thr, metric]):
            continue
        x, y = d.at[thr, 'pixel_valid_ratio'], d.at[thr, metric]
        for g in groups:
            if abs(g['x'] - x) < 0.005 and abs(g['y'] - y) < 0.005:
                g['names'].append(thr_labels[thr])
                break
        else:
            groups.append({'x': x, 'y': y, 'names': [thr_labels[thr]]})
    return groups


def repel_labels(ax, annotations, iterations=60, pad_px=2):
    """Push overlapping labels apart vertically (in display space), keeping them attached to their points."""
    if len(annotations) < 2:
        return
    fig = ax.figure
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    px_to_pt = 72.0 / fig.dpi
    for _ in range(iterations):
        boxes = [a.get_window_extent(renderer) for a in annotations]
        moved = False
        for i in range(len(annotations)):
            for j in range(i + 1, len(annotations)):
                bi, bj = boxes[i], boxes[j]
                if bi.x1 < bj.x0 or bj.x1 < bi.x0 or bi.y1 + pad_px < bj.y0 or bj.y1 + pad_px < bi.y0:
                    continue
                overlap = min(bi.y1, bj.y1) - max(bi.y0, bj.y0) + pad_px
                upper, lower = (i, j) if (bi.y0 + bi.y1) >= (bj.y0 + bj.y1) else (j, i)
                for k, sign in ((upper, 1), (lower, -1)):
                    dx, dy = annotations[k].xyann
                    annotations[k].xyann = (dx, dy + sign * overlap / 2 * px_to_pt)
                moved = True
                boxes = [a.get_window_extent(renderer) for a in annotations]
        if not moved:
            break


def draw_accuracy_coverage(ax, df, thresholds, thr_labels, sets, colors, metric='overall_acc', label_each_set=False,
                           show_labels=True):
    """
    metric: 'overall_acc' (y in %) or 'kappa' (y as a coefficient); both with 95% intervals.
    label_each_set: label every set's points (needed when the sets have different x, e.g. years);
    otherwise one label per strategy at its highest point (sets share the same x).
    show_labels: False leaves the points unlabelled (e.g. a panel sharing x positions with a labelled one).
    """
    lows = []
    for vs in sets:
        d = df[df['validation_set'] == vs].set_index('threshold')
        majority = [t for t in thresholds if t.startswith(MAJORITY_PREFIX) and t in d.index]
        if majority:
            ax.plot(d.loc[majority, 'pixel_valid_ratio'], d.loc[majority, metric], color=colors[vs],
                    linewidth=1.5, alpha=0.55, zorder=2)
        for thr in thresholds:
            if thr not in d.index or pd.isna(d.at[thr, metric]):
                continue
            x, value = d.at[thr, 'pixel_valid_ratio'], d.at[thr, metric]
            lo, hi = metric_interval(metric, d.loc[thr])
            if not np.isnan(lo):
                lows.append(lo)
                ax.plot([x, x], [lo, hi], color=colors[vs], linewidth=1.2, zorder=2)
            ax.scatter(x, value, s=46, marker='o' if thr in majority else 'D', color=colors[vs],
                       edgecolor=SURFACE, linewidth=1.2, zorder=3)

    if not show_labels:
        label_frames = []
    elif label_each_set:
        label_frames = [df[df['validation_set'] == vs].set_index('threshold') for vs in sets]
    else:
        # strategy names once per position, next to the highest point of that strategy across the sets
        label_frames = [df.loc[df.groupby('threshold')[metric].idxmax()].set_index('threshold')]
    annotations = []
    for frame in label_frames:
        for g in strategy_labels(frame, thresholds, thr_labels, metric):
            annotations.append(ax.annotate(
                " / ".join(g['names']), (g['x'], g['y']), xytext=(7, 0), textcoords="offset points",
                ha='left', va='center', fontsize=7.5, color=INK_2,
                arrowprops=dict(arrowstyle='-', color=AXIS, linewidth=0.6, shrinkA=0, shrinkB=4)))

    ax.set_xlim(0, 1)
    floor = 0.0 if metric == 'overall_acc' else -1.0
    ax.set_ylim(max(floor, np.nanmin(lows) - 0.05) if lows else floor, 1.0)
    percent_axis(ax.xaxis)
    if metric == 'overall_acc':
        percent_axis(ax.yaxis)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axes(ax)
    return annotations


def accuracy_legend(fig, sets, colors):
    handles = [plt.Line2D([], [], linestyle='none', marker='o', markersize=7, markerfacecolor=colors[s],
                          markeredgecolor=SURFACE) for s in sets]
    labels = list(sets)
    handles += [plt.Line2D([], [], linestyle='none', marker='o', markersize=7, markerfacecolor=MUTED,
                           markeredgecolor=SURFACE),
                plt.Line2D([], [], linestyle='none', marker='D', markersize=6, markerfacecolor=MUTED,
                           markeredgecolor=SURFACE),
                plt.Line2D([], [], color=MUTED, linewidth=1.2)]
    labels += ["Majority family (joined, loose to strict)", "N, N-1, MixOAMajor",
               "95% confidence interval\n(OA: Wilson; kappa: approximate)"]
    fig.legend(handles, labels, loc='outside right upper', frameon=False, fontsize=8)


def plot_accuracy_coverage(ov, out_dir, thresholds, thr_labels, sets, colors):
    metrics = list(METRIC_LABELS)  # OA and kappa as separate panels (two measures, no shared y-axis)
    for year, df_year in ov.groupby('year'):
        regions = sorted(df_year['region'].unique())
        for region in regions:
            fig, axes = plt.subplots(1, len(metrics), figsize=(14, 6), squeeze=False, layout="constrained")
            annotations = []
            for ax, metric in zip(axes[0], metrics):
                annotations.append(draw_accuracy_coverage(ax, df_year[df_year['region'] == region], thresholds,
                                                          thr_labels, sets, colors, metric))
                ax.set_title(METRIC_LABELS[metric], loc='left', fontsize=11)
                ax.set_xlabel("Valid pixel ratio of the map (share of pixels not NoData)")
            fig.suptitle(f"{region_year_title(region, year)}: accuracy vs. map coverage", x=0.01, ha='left',
                         fontsize=12)
            accuracy_legend(fig, sets, colors)
            for ax, anns in zip(axes[0], annotations):
                repel_labels(ax, anns)
            save(fig, out_dir, f"accuracy_vs_coverage_{region}_{year}")

        fig, axes = plt.subplots(len(metrics), len(regions), figsize=(5.2 * len(regions) + 2.4, 5.2 * len(metrics)),
                                 squeeze=False, layout="constrained")
        all_annotations = []
        for i, metric in enumerate(metrics):
            for k, region in enumerate(regions):
                ax = axes[i][k]
                all_annotations.append((ax, draw_accuracy_coverage(ax, df_year[df_year['region'] == region],
                                                                   thresholds, thr_labels, sets, colors, metric)))
                if i == 0:
                    ax.set_title(region_name(region), loc='left', fontsize=11)
                if i == len(metrics) - 1:
                    ax.set_xlabel("Valid pixel ratio")
                if k == 0:
                    ax.set_ylabel(METRIC_LABELS[metric])
                ax.tick_params(labelleft=k == 0)
            # shared y range within a metric row
            ylo = min(ax.get_ylim()[0] for ax in axes[i])
            for ax in axes[i]:
                ax.set_ylim(ylo, 1.0)
        fig.suptitle(f"Accuracy vs. map coverage, {year}", x=0.01, ha='left', fontsize=13)
        accuracy_legend(fig, sets, colors)
        for ax, anns in all_annotations:
            repel_labels(ax, anns)
        save(fig, out_dir, f"accuracy_vs_coverage_all_regions_{year}")


# ------------------------------------------------------------ PA / UA heat ----

def pa_ua_tables(df_set, thresholds, classes):
    """PA/UA tables (rows = classes, columns = strategies) and their 'too few samples' masks."""
    d = df_set.set_index('threshold').reindex(thresholds)
    shape = (len(classes), len(thresholds))
    pa, ua = np.full(shape, np.nan), np.full(shape, np.nan)
    pa_muted, ua_muted = np.zeros(shape, bool), np.zeros(shape, bool)
    for i, cls in enumerate(classes):
        for j, thr in enumerate(thresholds):
            if pd.isna(d.at[thr, 'overall_acc']):  # strategy missing for this set
                continue
            n_ref = d.at[thr, f'samples_{cls}']
            p, u = d.at[thr, f'PA_{cls}'], d.at[thr, f'UA_{cls}']
            if n_ref > 0:
                pa[i, j] = p
                pa_muted[i, j] = n_ref < MIN_SAMPLES
            if pd.isna(u):
                continue
            # samples mapped as the class, from PA = TP / n_ref and UA = TP / n_pred
            n_pred = p * n_ref / u if u > 0 else np.nan
            if n_ref > 0 or u > 0:
                ua[i, j] = u
                ua_muted[i, j] = np.isnan(n_pred) or n_pred < MIN_SAMPLES
    frame = lambda arr: pd.DataFrame(arr, index=classes, columns=thresholds)
    return frame(pa), frame(ua), pa_muted, ua_muted


def plot_pa_ua(ov, out_dir, thresholds, thr_labels, sets, classes):
    cmap = heat_cmap()
    note = f"{SAMPLE_NOTE} 0 = no correctly classified sample."
    for year, df_year in ov.groupby('year'):
        regions = sorted(df_year['region'].unique())
        rows = {r: present_classes(df_year[df_year['region'] == r], classes) for r in regions}

        # One landscape figure (PA | UA) per region and validation set, so each fits on one slide.
        for region in regions:
            df_region = df_year[df_year['region'] == region]
            n_cls = len(rows[region])
            for vs in sets:
                pa, ua, pa_m, ua_m = pa_ua_tables(df_region[df_region['validation_set'] == vs], thresholds,
                                                  rows[region])
                fig, axes = plt.subplots(1, 2, figsize=(13.3, 0.42 * n_cls + 2.6), sharey=True, squeeze=False,
                                         layout="constrained")
                for k, (table, muted) in enumerate(((pa, pa_m), (ua, ua_m))):
                    image = draw_heatmap(axes[0][k], table, thr_labels, cmap, k == 0, True,
                                         vmax=1.0, fmt="{:.2f}", fontsize=7, muted=muted)
                    axes[0][k].set_title(["Producer's accuracy (PA)", "User's accuracy (UA)"][k], loc='left',
                                         fontsize=11)
                add_colorbar(fig, image, axes[0].tolist(), "Accuracy (%)", 0.025)
                fig.suptitle(f"{region_year_title(region, year)}, {vs}: class accuracy per strategy", x=0.01,
                             ha='left', fontsize=12)
                add_note(fig, note)
                save(fig, out_dir, f"class_pa_ua_heatmap_{region}_{vs}_{year}")

        for vs in sets:
            heights = [len(rows[r]) for r in regions]
            fig, axes = plt.subplots(len(regions), 2, figsize=(12.5, 0.36 * sum(heights) + 1.2 * len(regions) + 1.6),
                                     gridspec_kw={'height_ratios': heights}, squeeze=False, layout="constrained")
            for i, region in enumerate(regions):
                df_region = df_year[(df_year['region'] == region) & (df_year['validation_set'] == vs)]
                pa, ua, pa_m, ua_m = pa_ua_tables(df_region, thresholds, rows[region])
                for k, (table, muted) in enumerate(((pa, pa_m), (ua, ua_m))):
                    ax = axes[i][k]
                    image = draw_heatmap(ax, table, thr_labels, cmap, k == 0, i == len(regions) - 1,
                                         vmax=1.0, fmt="{:.2f}", fontsize=7, muted=muted)
                    if i == 0:
                        ax.set_title(["Producer's accuracy (PA)", "User's accuracy (UA)"][k], loc='left', fontsize=11)
                    if k == 0:
                        ax.set_ylabel(region_name(region), fontsize=11, color=INK, labelpad=10)
            fig.align_ylabels(axes[:, 0])
            fig.get_layout_engine().set(hspace=0.05)
            add_colorbar(fig, image, axes.ravel().tolist(), "Accuracy (%)", 0.02)
            fig.suptitle(f"Class accuracy per strategy, {vs} {year}", x=0.01, ha='left', fontsize=13)
            add_note(fig, note)
            save(fig, out_dir, f"class_pa_ua_heatmap_{vs}_all_regions_{year}")


# ---------------------------------------------------------- sample counts ----

def sample_table(df_set, thresholds, classes):
    d = df_set.set_index('threshold').reindex(thresholds)
    return pd.DataFrame({thr: [d.at[thr, f'samples_{c}'] if thr in d.index else np.nan for c in classes]
                         for thr in thresholds}, index=classes)


def draw_sample_heatmap(ax, counts, thr_labels, cmap, vmax, ylabels, xlabels):
    col_sums = counts.sum(axis=0).replace(0, np.nan)
    shares = counts / col_sums
    values = counts.to_numpy(dtype=float)
    texts = [["–" if np.isnan(v) else f"{int(v):,}" for v in row] for row in values]
    muted = (values > 0) & (values < MIN_SAMPLES)
    return draw_heatmap(ax, shares, thr_labels, cmap, ylabels, xlabels, vmax=vmax, fontsize=7,
                        muted=muted, texts=texts)


def draw_count_bars(ax, counts, thr_labels, ylabels, xlabels):
    rows = np.arange(len(counts.columns))
    totals = counts.sum(axis=0).fillna(0).to_numpy(dtype=float)
    x_max = max(totals.max(), 1) * 1.18
    left = np.zeros(len(rows))
    for cls in stack_order(counts.index):
        widths = counts.loc[cls].fillna(0).to_numpy(dtype=float)
        color = CLASS_COLORS.get(cls, MUTED)
        ax.barh(rows, widths, left=left, height=0.68, color=color, edgecolor=SURFACE, linewidth=1.5)
        for i, (width, start) in enumerate(zip(widths, left)):
            # label only segments that are a real part of the bar and wide enough to hold the text
            if totals[i] > 0 and width / totals[i] >= 0.1 and width >= 0.07 * x_max:
                ax.text(start + width / 2, i, f"{int(width):,}", ha='center', va='center', fontsize=7,
                        color=text_color_on(color))
        left += widths
    for i, total in enumerate(totals):
        ax.text(total, i, f"  n = {int(total):,}", ha='left', va='center', fontsize=7, color=INK_2)
    ax.set_yticks(rows, [thr_labels[t] for t in counts.columns])
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.set_xlim(0, x_max)
    ax.xaxis.set_major_formatter(FuncFormatter(thousands))
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axes(ax)
    ax.tick_params(labelleft=ylabels, labelbottom=xlabels)


def class_legend(fig, classes):
    handles = [plt.Rectangle((0, 0), 1, 1, color=CLASS_COLORS.get(c, MUTED)) for c in classes]
    fig.legend(handles, classes, loc='outside right upper', ncol=1, frameon=False, handlelength=1.2, fontsize=9)


def plot_samples(ov, out_dir, thresholds, thr_labels, sets, classes):
    cmap = heat_cmap()
    heat_note = (f"Text: number of reference samples labelled under the strategy; colour: share of the strategy's "
                 f"samples. Grey cells: fewer than {MIN_SAMPLES} samples.")
    bar_note = ("Samples still labelled (not NoData) under each strategy; segments of at least 10% of the bar "
                "carry their count when wide enough.")
    for year, df_year in ov.groupby('year'):
        regions = sorted(df_year['region'].unique())
        rows = {r: present_classes(df_year[df_year['region'] == r], classes) for r in regions}
        tables = {(r, vs): sample_table(df_year[(df_year['region'] == r) & (df_year['validation_set'] == vs)],
                                        thresholds, rows[r])
                  for r in regions for vs in sets}

        def max_share(keys):
            return max(float(np.nanmax((tables[k] / tables[k].sum(axis=0).replace(0, np.nan)).to_numpy())) for k in keys)

        # heatmaps
        for region in regions:
            n_cls = len(rows[region])
            keys = [(region, vs) for vs in sets]
            vmax = max_share(keys)
            fig, axes = plt.subplots(1, len(sets), figsize=(5.2 * len(sets) + 1.4, 0.4 * n_cls + 2.4),
                                     sharey=True, squeeze=False, layout="constrained")
            for k, (ax, vs) in enumerate(zip(axes[0], sets)):
                image = draw_sample_heatmap(ax, tables[(region, vs)], thr_labels, cmap, vmax, k == 0, True)
                ax.set_title(vs, loc='left', fontsize=11)
            add_colorbar(fig, image, axes[0].tolist(), "Share of the strategy's samples (%)", 0.025)
            fig.suptitle(f"{region_year_title(region, year)}: reference samples per class and strategy", x=0.01,
                         ha='left', fontsize=12)
            add_note(fig, heat_note)
            save(fig, out_dir, f"class_samples_heatmap_{region}_{year}")

        heights = [len(rows[r]) for r in regions]
        vmax = max_share(list(tables))
        fig, axes = plt.subplots(len(regions), len(sets), figsize=(5.2 * len(sets) + 2.0, 0.38 * sum(heights) + 3.2),
                                 gridspec_kw={'height_ratios': heights}, squeeze=False, layout="constrained")
        for i, region in enumerate(regions):
            for k, vs in enumerate(sets):
                ax = axes[i][k]
                image = draw_sample_heatmap(ax, tables[(region, vs)], thr_labels, cmap, vmax, k == 0,
                                            i == len(regions) - 1)
                if i == 0:
                    ax.set_title(vs, loc='left', fontsize=11)
                if k == 0:
                    ax.set_ylabel(region_name(region), fontsize=11, color=INK, labelpad=10)
        fig.align_ylabels(axes[:, 0])
        fig.get_layout_engine().set(hspace=0.05)
        add_colorbar(fig, image, axes.ravel().tolist(), "Share of the strategy's samples (%)", 0.02)
        fig.suptitle(f"Reference samples per class and strategy, {year}", x=0.01, ha='left', fontsize=13)
        add_note(fig, heat_note)
        save(fig, out_dir, f"class_samples_heatmap_all_regions_{year}")

        # stacked bars (x axis per panel: the validation sets differ by an order of magnitude)
        n_thr = len(thresholds)
        for region in regions:
            fig, axes = plt.subplots(1, len(sets), figsize=(5.4 * len(sets) + 1.6, 0.42 * n_thr + 2.4),
                                     sharey=True, squeeze=False, layout="constrained")
            for k, (ax, vs) in enumerate(zip(axes[0], sets)):
                draw_count_bars(ax, tables[(region, vs)], thr_labels, k == 0, True)
                ax.set_title(vs, loc='left', fontsize=11)
                ax.set_xlabel("Number of reference samples")
            fig.suptitle(f"{region_year_title(region, year)}: reference samples per strategy", x=0.01, ha='left',
                         fontsize=12)
            class_legend(fig, stack_order(rows[region]))
            add_note(fig, bar_note)
            save(fig, out_dir, f"class_samples_bars_{region}_{year}")

        fig, axes = plt.subplots(len(regions), len(sets), figsize=(5.4 * len(sets) + 1.6,
                                                                   (0.32 * n_thr + 0.6) * len(regions) + 1.6),
                                 squeeze=False, layout="constrained")
        for i, region in enumerate(regions):
            for k, vs in enumerate(sets):
                ax = axes[i][k]
                draw_count_bars(ax, tables[(region, vs)], thr_labels, k == 0, True)
                if i == 0:
                    ax.set_title(vs, loc='left', fontsize=11)
                if k == 0:
                    ax.set_ylabel(region_name(region), fontsize=11, color=INK, labelpad=10)
                if i == len(regions) - 1:
                    ax.set_xlabel("Number of reference samples")
        fig.align_ylabels(axes[:, 0])
        fig.suptitle(f"Reference samples per strategy, {year}", x=0.01, ha='left', fontsize=13)
        class_legend(fig, stack_order({c for r in regions for c in rows[r]}))
        add_note(fig, bar_note)
        save(fig, out_dir, f"class_samples_bars_all_regions_{year}")


# --------------------------------------------------------------------- main ----

def plot_all(in_dir, out_dir=None):
    in_dir = Path(in_dir)
    out_dir = Path(out_dir) if out_dir else in_dir / "figures"
    overall_csv = in_dir / "compiled_molcopa_overall.csv"
    if not overall_csv.exists():
        print(f"{overall_csv} not found; no accuracy figures generated.")
        return
    ov = pd.read_csv(overall_csv)
    ov = ov[(ov['validation_set'] != 'No_Validation') & ov['overall_acc'].notna()]
    if ov.empty:
        print("No point-validation results; no accuracy figures generated.")
        return
    out_dir.mkdir(parents=True, exist_ok=True)

    thresholds = ordered_thresholds(ov['threshold'])
    thr_labels = dict(zip(ov['threshold'], ov['threshold_label']))
    sets = sorted(ov['validation_set'].unique())
    colors = set_colors(sets)
    classes = class_columns(ov)

    with plt.rc_context(RC):
        plot_accuracy_coverage(ov, out_dir, thresholds, thr_labels, sets, colors)
        plot_pa_ua(ov, out_dir, thresholds, thr_labels, sets, classes)
        plot_samples(ov, out_dir, thresholds, thr_labels, sets, classes)


def main():
    parser = argparse.ArgumentParser(description="Plot MOLCOPA point-validation figures (PNG + SVG).")
    parser.add_argument("--in_dir", required=True, help="Output directory of aggregate_molcopa_results.py.")
    parser.add_argument("--out_dir", default=None, help="Directory for the figures. Defaults to <in_dir>/figures.")
    args = parser.parse_args()
    plot_all(args.in_dir, args.out_dir)


if __name__ == "__main__":
    main()
