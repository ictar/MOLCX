#!/usr/bin/env python
"""
CCI HRLC benchmarking figures from the pack written by build_cci_benchmark_pack.py.
MOLCOPA is the reference; all values measure agreement with CCI HRLC on pixels labelled in both maps,
pooled over the benchmark tiles. 2019 (CCI HRLC10 vs static MOLCOPA) and 2024 (HRLC30 vs historic
MOLCOPA) compare different products, so year differences are not changes over time.

  agreement_vs_coverage_<Region> / _all_regions
      OA and kappa per strategy against MOLCOPA coverage of the benchmark tiles, colour = year.
  cci_class_ua_pa_heatmap_<Region>_<Year> / _all_regions_<Year>
      CCI user's and producer's accuracy per class and strategy.
  cci_class_share_diff_heatmap_<Region>_<Year>
      CCI share minus MOLCOPA share of the common valid area, per class and strategy.
  cci_main_confusions_<Region>_<Year>
      largest disagreement pairs (MOLCOPA class labelled as another CCI class) per strategy.
  tile_ranking_<Region>_<Year>, tile_<TID>_<Region>_<Year>, selected_tiles.csv
      tiles ranked by mean OA / mean kappa / mean class F1 over the strategies, with the dominant class;
      best 2 and worst 2 by each are analysed (agreement, class composition, share difference, confusions);
      a tile selected in one year is also plotted for the region's other year, for comparison.

Every figure is written as PNG and SVG.
"""
import argparse
import sys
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
    AXIS, CATEGORICAL, GRID, INK, INK_2, MUTED, RC, SURFACE, draw_heatmap, ordered_thresholds,
    region_name, save, stack_order, style_axes,
)
from plot_molcopa_accuracy import (  # noqa: E402
    MAJORITY_PREFIX, add_colorbar, add_note, draw_accuracy_coverage, heat_cmap, repel_labels, set_colors,
)
from aggregate_molcopa_results import threshold_display_name  # noqa: E402
# the MOLCA map colours, so the composition bars match the maps
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from config.consts import MOLCA_Labels_Colors  # noqa: E402

MAP_COLORS = {name.lower().replace('_', ' '): color for name, color in MOLCA_Labels_Colors.items()}


def map_color(cls):
    return MAP_COLORS.get(str(cls).lower().replace('_', ' '), MUTED)

TOP_CONFUSIONS = 8
TOP_TILE_CONFUSIONS = 6
N_SELECTED = 2
MIN_COMMON_RATIO = 0.05
MIN_CLASS_SHARE = 0.01  # classes below this share of the tile in both maps are left out of the class F1
OA_COLOR, KAPPA_COLOR, F1_COLOR = CATEGORICAL[0], CATEGORICAL[2], CATEGORICAL[1]
# diverging: blue = CCI maps less than MOLCOPA, grey = equal, red = CCI maps more
DIVERGING = LinearSegmentedColormap.from_list("diverging", ["#184f95", "#6da7ec", "#f0efec", "#f4a3a2", "#a32826"])
DIVERGING.set_bad(SURFACE)

PRODUCT_NOTES = {'2019': "2019: CCI HRLC10 vs static MOLCOPA (10 m)",
                 '2024': "2024: CCI HRLC30 vs historic MOLCOPA (30 m)"}
SEVERAL_YEARS_NOTE = "Different products, so differences between years are not changes over time."
LABEL_BOTH_PANELS_MAX = 4  # strategies: up to this many, the kappa panel is labelled too
AGREEMENT_NOTE = "Agreement is computed on pixels labelled in both maps, pooled over the benchmark tiles."
CLASS_F1_NOTE = (f"Class F1: mean F1 over the classes with at least {MIN_CLASS_SHARE:.0%} of the common valid pixels "
                 f"in either map, each class weighted equally.")


# ------------------------------------------------------------------ loading ----

def load_pack(pack_dir):
    read = lambda name: pd.read_csv(pack_dir / name, dtype={'Year': str})
    region_year = lambda df: df[df['Scope'] == 'Region-Year'].copy()
    return (region_year(read("pooled_metrics.csv")), region_year(read("pooled_class_metrics.csv")),
            region_year(read("pooled_confusion_long.csv")), read("tile_metrics.csv"), read("tile_confusion_long.csv"))


def title_of(region, year):
    return f"{region_name(region)} {year}"


# ------------------------------------------------------ agreement vs coverage ----

def as_evaluation_frame(pm):
    """Column names expected by plot_molcopa_accuracy.draw_accuracy_coverage (validation_set <- year)."""
    return pd.DataFrame({
        'region': pm['Region'], 'validation_set': pm['Year'], 'threshold': pm['Strategy'],
        'pixel_valid_ratio': pm['MOLCOPA_Valid_Ratio'], 'overall_acc': pm['OA'], 'kappa': pm['Kappa'],
        'supports': pm['Valid_Pixels'],
    })


def product_note(years):
    """The product line of the years shown (and the warning about comparing years when there are several)."""
    parts = [PRODUCT_NOTES.get(str(y), f"{y}: CCI HRLC vs MOLCOPA") for y in years]
    return "; ".join(parts) + "." + (f" {SEVERAL_YEARS_NOTE}" if len(years) > 1 else "")


def agreement_legend(fig, years, colors, strategies, thr_labels):
    """Only what the figure shows: the colour per year when there are several years, the marker per strategy
    family when both families are present (circle = Majority family, joined; diamond = the others, named)."""
    handles, labels = [], []
    if len(years) > 1:
        handles += [plt.Line2D([], [], linestyle='none', marker='o', markersize=7, markerfacecolor=colors[y],
                               markeredgecolor=SURFACE) for y in years]
        labels += list(years)
    majority = [t for t in strategies if t.startswith(MAJORITY_PREFIX)]
    others = [t for t in strategies if t not in majority]
    if majority and others:
        handles += [plt.Line2D([], [], linestyle='none', marker='o', markersize=7, markerfacecolor=MUTED,
                               markeredgecolor=SURFACE),
                    plt.Line2D([], [], linestyle='none', marker='D', markersize=6, markerfacecolor=MUTED,
                               markeredgecolor=SURFACE)]
        labels += ["Majority family (joined, loose to strict)", ", ".join(thr_labels.get(t, t) for t in others)]
    if handles:
        fig.legend(handles, labels, loc='outside right upper', frameon=False, fontsize=8)


def plot_agreement_coverage(pm, out_dir, thresholds, thr_labels):
    df = as_evaluation_frame(pm)
    years = sorted(df['validation_set'].unique())
    colors = set_colors(years)
    regions = sorted(df['region'].unique())
    metrics = {'overall_acc': "Agreement with CCI HRLC (OA)", 'kappa': "Agreement with CCI HRLC (kappa)"}
    xlabel = "Reference map coverage of the benchmark tiles"
    note = f"{AGREEMENT_NOTE} {product_note(years)}"
    strategies = [t for t in thresholds if t in set(df['threshold'])]
    # with few strategies label both panels (the kappa panel cannot be read otherwise)
    label_kappa = len(strategies) <= LABEL_BOTH_PANELS_MAX

    for region in regions:
        fig, axes = plt.subplots(1, 2, figsize=(14, 6), squeeze=False, layout="constrained")
        annotations = []
        for ax, (metric, label) in zip(axes[0], metrics.items()):
            # labels only on the OA panel: the kappa panel has the same x positions
            annotations.append(draw_accuracy_coverage(ax, df[df['region'] == region], thresholds, thr_labels,
                                                      years, colors, metric, label_each_set=True,
                                                      show_labels=metric == 'overall_acc' or label_kappa))
            ax.set_title(label, loc='left', fontsize=11)
            ax.set_xlabel(xlabel)
        fig.suptitle(f"{region_name(region)}: agreement with CCI HRLC vs. reference map coverage", x=0.01,
                     ha='left', fontsize=12)
        agreement_legend(fig, years, colors, strategies, thr_labels)
        add_note(fig, note)
        for ax, anns in zip(axes[0], annotations):
            repel_labels(ax, anns)
        save(fig, out_dir, f"agreement_vs_coverage_{region}")

    fig, axes = plt.subplots(2, len(regions), figsize=(5.2 * len(regions) + 2.4, 10.4), squeeze=False,
                             layout="constrained")
    all_annotations = []
    for i, (metric, label) in enumerate(metrics.items()):
        for k, region in enumerate(regions):
            ax = axes[i][k]
            all_annotations.append((ax, draw_accuracy_coverage(ax, df[df['region'] == region], thresholds,
                                                               thr_labels, years, colors, metric,
                                                               label_each_set=True,
                                                               show_labels=metric == 'overall_acc' or label_kappa)))
            if i == 0:
                ax.set_title(region_name(region), loc='left', fontsize=11)
            if i == 1:
                ax.set_xlabel(xlabel)
            if k == 0:
                ax.set_ylabel(label)
            ax.tick_params(labelleft=k == 0)
        ylo = min(ax.get_ylim()[0] for ax in axes[i])
        for ax in axes[i]:
            ax.set_ylim(ylo, 1.0)
    fig.suptitle("Agreement with CCI HRLC vs. reference map coverage", x=0.01, ha='left', fontsize=13)
    agreement_legend(fig, years, colors, strategies, thr_labels)
    add_note(fig, note)
    for ax, anns in all_annotations:
        repel_labels(ax, anns)
    save(fig, out_dir, "agreement_vs_coverage_all_regions")


# ------------------------------------------------------------- class tables ----

def present_classes(pc):
    """Classes with pixels in either map, largest MOLCOPA area first."""
    sizes = pc.groupby('Class')[['MOLCOPA_Pixels', 'CCI_Pixels']].sum()
    sizes = sizes[sizes.sum(axis=1) > 0]
    return sizes.sort_values(['MOLCOPA_Pixels', 'CCI_Pixels'], ascending=False).index.tolist()


def class_table(pc, value, classes, thresholds):
    table = pc.pivot_table(index='Class', columns='Strategy', values=value, aggfunc='first')
    return table.reindex(index=classes, columns=thresholds)


def plot_ua_pa(pc, out_dir, thresholds, thr_labels):
    cmap = heat_cmap()
    note = ("CCI UA: share of the pixels CCI labels as the class that MOLCOPA also labels so. "
            "CCI PA: share of the MOLCOPA pixels of the class that CCI labels correctly. "
            "– = not defined (UA: CCI has no pixels of the class; PA: MOLCOPA has none).")
    panels = [('CCI_UA', "CCI user's accuracy (UA)"), ('CCI_PA', "CCI producer's accuracy (PA)")]
    for year, pc_year in pc.groupby('Year'):
        regions = sorted(pc_year['Region'].unique())
        rows = {r: present_classes(pc_year[pc_year['Region'] == r]) for r in regions}
        for region in regions:
            pc_ry = pc_year[pc_year['Region'] == region]
            fig, axes = plt.subplots(1, 2, figsize=(13.3, 0.42 * len(rows[region]) + 2.6), sharey=True,
                                     squeeze=False, layout="constrained")
            for k, (value, label) in enumerate(panels):
                image = draw_heatmap(axes[0][k], class_table(pc_ry, value, rows[region], thresholds), thr_labels,
                                     cmap, k == 0, True, vmax=1.0, fmt="{:.2f}", fontsize=7)
                axes[0][k].set_title(label, loc='left', fontsize=11)
            add_colorbar(fig, image, axes[0].tolist(), "Agreement (%)", 0.025)
            fig.suptitle(f"{title_of(region, year)}: CCI HRLC class agreement with MOLCOPA", x=0.01, ha='left',
                         fontsize=12)
            add_note(fig, note)
            save(fig, out_dir, f"cci_class_ua_pa_heatmap_{region}_{year}")

        heights = [len(rows[r]) for r in regions]
        fig, axes = plt.subplots(len(regions), 2, figsize=(13.3, 0.36 * sum(heights) + 1.2 * len(regions) + 1.6),
                                 gridspec_kw={'height_ratios': heights}, squeeze=False, layout="constrained")
        for i, region in enumerate(regions):
            pc_ry = pc_year[pc_year['Region'] == region]
            for k, (value, label) in enumerate(panels):
                ax = axes[i][k]
                image = draw_heatmap(ax, class_table(pc_ry, value, rows[region], thresholds), thr_labels, cmap,
                                     k == 0, i == len(regions) - 1, vmax=1.0, fmt="{:.2f}", fontsize=7)
                if i == 0:
                    ax.set_title(label, loc='left', fontsize=11)
                if k == 0:
                    ax.set_ylabel(region_name(region), fontsize=11, color=INK, labelpad=10)
        fig.align_ylabels(axes[:, 0])
        fig.get_layout_engine().set(hspace=0.05)
        add_colorbar(fig, image, axes.ravel().tolist(), "Agreement (%)", 0.02)
        fig.suptitle(f"CCI HRLC class agreement with MOLCOPA, {year}", x=0.01, ha='left', fontsize=13)
        add_note(fig, note)
        save(fig, out_dir, f"cci_class_ua_pa_heatmap_all_regions_{year}")


def draw_share_diff(ax, table, thr_labels, ylabels, xlabels, limit):
    norm = TwoSlopeNorm(vcenter=0.0, vmin=-limit, vmax=limit)
    return draw_heatmap(ax, table, thr_labels, DIVERGING, ylabels, xlabels, fmt="{:+.2f}", fontsize=7, norm=norm)


def add_share_colorbar(fig, image, axes, fraction):
    add_colorbar(fig, image, axes, "CCI share − MOLCOPA share (percentage points)", fraction,
                 formatter=plt.FuncFormatter(lambda v, _p: f"{v * 100:+.0f}"))


def plot_share_diff(pc, out_dir, thresholds, thr_labels):
    note = ("Share of the common valid area (pixels labelled in both maps). Red: CCI maps more of the class than "
            "MOLCOPA; blue: less.")
    for (region, year), pc_ry in pc.groupby(['Region', 'Year']):
        classes = present_classes(pc_ry)
        table = class_table(pc_ry, 'Share_Diff_CCI_minus_MOLCOPA', classes, thresholds)
        limit = max(float(np.nanmax(np.abs(table.to_numpy(dtype=float)))), 1e-6)
        fig, ax = plt.subplots(figsize=(10, 0.42 * len(classes) + 2.6), layout="constrained")
        image = draw_share_diff(ax, table, thr_labels, True, True, limit)
        add_share_colorbar(fig, image, [ax], 0.035)
        fig.suptitle(f"{title_of(region, year)}: class share in CCI HRLC minus MOLCOPA (percentage points of the common valid "
                     f"area)", x=0.01, ha='left',
                     fontsize=12)
        add_note(fig, note)
        save(fig, out_dir, f"cci_class_share_diff_heatmap_{region}_{year}")


# --------------------------------------------------------------- confusions ----

def confusion_table(conf, thresholds, top):
    """Rows: the `top` MOLCOPA -> CCI disagreement pairs (pixels summed over strategies);
    values: share of the MOLCOPA class pixels that CCI labels as the other class, per strategy."""
    off = conf[conf['MOLCOPA_Class'] != conf['CCI_Class']]
    if off.empty:
        return pd.DataFrame(columns=thresholds)
    pairs = off.groupby(['MOLCOPA_Class', 'CCI_Class'])['Pixels'].sum().nlargest(top).index
    class_totals = conf.groupby(['Strategy', 'MOLCOPA_Class'])['Pixels'].sum()
    pair_pixels = off.groupby(['Strategy', 'MOLCOPA_Class', 'CCI_Class'])['Pixels'].sum()
    table = pd.DataFrame(np.nan, index=[f"{a} as {b}" for a, b in pairs], columns=thresholds)
    for (a, b), label in zip(pairs, table.index):
        for thr in thresholds:
            total = class_totals.get((thr, a), 0)
            if total > 0:
                table.at[label, thr] = pair_pixels.get((thr, a, b), 0) / total
    return table


def draw_confusions(ax, table, thr_labels, ylabels, xlabels):
    vmax = max(float(np.nanmax(table.to_numpy(dtype=float))) if table.size else 0.0, 1e-6)
    return draw_heatmap(ax, table, thr_labels, heat_cmap(), ylabels, xlabels, vmax=vmax, fmt="{:.2f}", fontsize=7)


def plot_main_confusions(pl, out_dir, thresholds, thr_labels):
    note = (f"Rows: the {TOP_CONFUSIONS} class pairs with most disagreeing pixels (summed over strategies). "
            "'Forest as Shrubland' = MOLCOPA Forest pixels that CCI labels Shrubland; value = share of the MOLCOPA "
            "class.")
    for (region, year), conf in pl.groupby(['Region', 'Year']):
        table = confusion_table(conf, thresholds, TOP_CONFUSIONS)
        if table.empty:
            continue
        fig, ax = plt.subplots(figsize=(10.5, 0.42 * len(table) + 2.6), layout="constrained")
        image = draw_confusions(ax, table, thr_labels, True, True)
        add_colorbar(fig, image, [ax], "Share of the MOLCOPA class (%)", 0.035)
        fig.suptitle(f"{title_of(region, year)}: largest disagreements, MOLCOPA class labelled as another CCI class "
                     f"(% of the MOLCOPA class)",
                     x=0.01, ha='left', fontsize=12)
        add_note(fig, note)
        save(fig, out_dir, f"cci_main_confusions_{region}_{year}")


# -------------------------------------------------------------------- tiles ----

def class_stats(conf):
    """
    For one confusion (long form, one tile or region and one strategy):
    macro F1 = mean over classes of F1, each class weighted equally, over classes that cover at least
    MIN_CLASS_SHARE of the common pixels in either map; and the MOLCOPA class shares.
    """
    total = conf['Pixels'].sum()
    if total == 0:
        return np.nan, pd.Series(dtype=float)
    ref = conf.groupby('MOLCOPA_Class')['Pixels'].sum()
    cci = conf.groupby('CCI_Class')['Pixels'].sum()
    tp = conf[conf['MOLCOPA_Class'] == conf['CCI_Class']].groupby('MOLCOPA_Class')['Pixels'].sum()
    classes = [c for c in set(ref.index) | set(cci.index)
               if max(ref.get(c, 0), cci.get(c, 0)) / total >= MIN_CLASS_SHARE]
    f1 = [2 * tp.get(c, 0) / (ref.get(c, 0) + cci.get(c, 0)) for c in classes]
    return (float(np.mean(f1)) if f1 else np.nan), ref / total


def macro_f1_per_strategy(conf):
    return {thr: class_stats(g)[0] for thr, g in conf.groupby('Strategy')}


def tile_scores(tm_ry, conf_ry):
    scores = tm_ry.groupby('TID').agg(Mean_OA=('OA', 'mean'), Mean_Kappa=('Kappa', 'mean'),
                                      Min_OA=('OA', 'min'), Max_OA=('OA', 'max'),
                                      Mean_Common_Valid_Ratio=('Common_Valid_Ratio', 'mean'))
    rows = []
    for (tid, thr), g in conf_ry.groupby(['TID', 'Strategy']):
        f1, shares = class_stats(g)
        rows.append({'TID': tid, 'Strategy': thr, 'Macro_F1': f1, **{f"share::{c}": v for c, v in shares.items()}})
    stats = pd.DataFrame(rows)
    share_cols = [c for c in stats.columns if c.startswith("share::")]
    stats[share_cols] = stats[share_cols].fillna(0.0)
    mean_shares = stats.groupby('TID')[share_cols].mean()
    scores['Mean_Macro_F1'] = stats.groupby('TID')['Macro_F1'].mean()
    # dominant class: largest MOLCOPA share of the common pixels, averaged over the strategies
    scores['Dominant_Class'] = mean_shares.idxmax(axis=1).str.replace("share::", "", regex=False)
    scores['Dominant_Share'] = mean_shares.max(axis=1)
    scores['Eligible'] = scores['Mean_Common_Valid_Ratio'] >= MIN_COMMON_RATIO
    return scores


SCORE_CRITERIA = (('Mean_OA', 'OA'), ('Mean_Kappa', 'kappa'), ('Mean_Macro_F1', 'class F1'))


def select_tiles(scores):
    """Best/worst N_SELECTED by mean OA, mean kappa and mean class F1 among eligible tiles -> {TID: [reasons]}."""
    eligible = scores[scores['Eligible']]
    reasons = {}
    for column, name in SCORE_CRITERIA:
        ranked = eligible.sort_values(column, ascending=False)
        for tid in ranked.index[:N_SELECTED]:
            reasons.setdefault(tid, []).append(f"best {name}")
        for tid in ranked.index[::-1][:N_SELECTED]:
            reasons.setdefault(tid, []).append(f"worst {name}")
    return reasons


def plot_tile_ranking(scores, reasons, paired, region_oa, region, year, out_dir):
    scores = scores.sort_values('Mean_OA', ascending=True)
    rows = np.arange(len(scores))
    fig, ax = plt.subplots(figsize=(11.5, 0.32 * len(scores) + 2.2), layout="constrained")
    ax.hlines(rows, scores['Min_OA'], scores['Max_OA'], color=AXIS, linewidth=3, zorder=1)
    for column, color in (('Mean_OA', OA_COLOR), ('Mean_Kappa', KAPPA_COLOR), ('Mean_Macro_F1', F1_COLOR)):
        ax.scatter(scores[column], rows, s=46, color=color, edgecolor=SURFACE, linewidth=1.2, zorder=3)
    ax.axvline(region_oa, color=INK_2, linestyle='--', linewidth=1, zorder=0)
    ax.text(region_oa, len(rows) - 0.4, f" region pooled OA {region_oa:.3f}", fontsize=7.5, color=INK_2,
            va='bottom', ha='left')

    ax.set_yticks(rows, scores.index)
    for label, tid in zip(ax.get_yticklabels(), scores.index):
        if tid in reasons:
            label.set_fontweight('bold')
            label.set_color(INK)
        elif not scores.at[tid, 'Eligible']:
            label.set_color(MUTED)
    # right side: dominant class (explains high OA with low kappa), then why the tile was selected
    transform = ax.get_yaxis_transform()
    ax.text(1.01, len(rows) - 0.4, "Dominant class", transform=transform, fontsize=7.5, color=MUTED, va='bottom')
    for row, tid in zip(rows, scores.index):
        ax.text(1.01, row, f"{scores.at[tid, 'Dominant_Class']} {scores.at[tid, 'Dominant_Share']:.0%}",
                transform=transform, fontsize=7.5, va='center', color=INK_2)
        tag = (", ".join(reasons.get(tid, [])) or
               ("" if scores.at[tid, 'Eligible'] else "common area < 5%") or
               (f"selected in {'; '.join(o.split(':')[0] for o in paired[tid])}" if tid in paired else ""))
        if tag:
            ax.text(1.24, row, tag, transform=transform, fontsize=7.5, va='center',
                    color=INK_2 if tid in reasons else MUTED)
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.6, len(rows) - 0.1)
    ax.set_xlabel("Agreement with CCI HRLC (0-1)")
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    style_axes(ax)
    handles = [plt.Line2D([], [], color=AXIS, linewidth=3)] + [
        plt.Line2D([], [], linestyle='none', marker='o', markersize=7, markerfacecolor=c, markeredgecolor=SURFACE)
        for c in (OA_COLOR, KAPPA_COLOR, F1_COLOR)]
    fig.legend(handles, ["OA range over the 9 strategies", "Mean OA", "Mean kappa", "Mean class F1"],
               loc='outside right upper', frameon=False, fontsize=8)
    fig.suptitle(f"{title_of(region, year)}: agreement per tile (sorted by mean OA)", x=0.01, ha='left',
                 fontsize=12)
    add_note(fig, f"{CLASS_F1_NOTE}\n"
                  f"Dominant class: largest MOLCOPA share of the common valid pixels (mean over strategies). When one "
                  f"class dominates, OA can be high while kappa is low.\n"
                  f"Tiles whose common valid pixels are below {MIN_COMMON_RATIO:.0%} of the tile (mean over "
                  f"strategies) are not ranked (grey).")
    save(fig, out_dir, f"tile_ranking_{region}_{year}")


def draw_composition(ax, conf_tile, thresholds, thr_labels):
    """Two stacked bars per strategy: MOLCOPA and CCI class shares of the tile's common pixels."""
    classes = set(conf_tile['MOLCOPA_Class']) | set(conf_tile['CCI_Class'])
    order = stack_order(classes)
    ticks, labels = [], []
    y = 0.0
    for thr in thresholds:
        g = conf_tile[conf_tile['Strategy'] == thr]
        total = g['Pixels'].sum()
        for who, column in (("MOLCOPA", 'MOLCOPA_Class'), ("CCI", 'CCI_Class')):
            shares = g.groupby(column)['Pixels'].sum() / total if total else pd.Series(dtype=float)
            left = 0.0
            for cls in order:
                width = float(shares.get(cls, 0.0))
                if width > 0:
                    ax.barh(y, width, left=left, height=0.8, color=map_color(cls),
                            edgecolor=SURFACE, linewidth=0.8)
                left += width
            ticks.append(y)
            labels.append(f"{thr_labels[thr]}  {who}" if who == "MOLCOPA" else who)
            y += 0.9
        y += 0.6  # gap between strategies
    ax.set_yticks(ticks, labels, fontsize=7)
    ax.set_ylim(y - 0.6, -0.6)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    style_axes(ax)
    handles = [plt.Rectangle((0, 0), 1, 1, color=map_color(c)) for c in order]
    ax.legend(handles, order, loc='upper left', bbox_to_anchor=(1.01, 1), frameon=False, fontsize=7.5,
              handlelength=1.1)


def tile_share_table(conf_tile, thresholds):
    """CCI share - MOLCOPA share of the tile's common valid pixels, per class and strategy."""
    rows = []
    for thr, g in conf_tile.groupby('Strategy'):
        total = g['Pixels'].sum()
        molcopa = g.groupby('MOLCOPA_Class')['Pixels'].sum() / total
        cci = g.groupby('CCI_Class')['Pixels'].sum() / total
        for cls in set(molcopa.index) | set(cci.index):
            rows.append({'Class': cls, 'Strategy': thr, 'Diff': cci.get(cls, 0.0) - molcopa.get(cls, 0.0),
                         'Size': molcopa.get(cls, 0.0) + cci.get(cls, 0.0)})
    df = pd.DataFrame(rows)
    order = df.groupby('Class')['Size'].sum().sort_values(ascending=False).index
    return df.pivot_table(index='Class', columns='Strategy', values='Diff').reindex(index=order, columns=thresholds)


def plot_tile(tid, reasons, scores, tm_ry, pm_ry, region_f1, conf_tile, thresholds, thr_labels, region, year,
              out_dir):
    fig = plt.figure(figsize=(17, 12), layout="constrained")
    grid = fig.add_gridspec(2, 2, height_ratios=[1.25, 1], width_ratios=[1, 1.05])
    ax_metrics = fig.add_subplot(grid[0, 0])
    ax_comp = fig.add_subplot(grid[0, 1])
    ax_share = fig.add_subplot(grid[1, 0])
    ax_conf = fig.add_subplot(grid[1, 1])

    # 1. tile vs region, per strategy
    x = np.arange(len(thresholds))
    tile = tm_ry[tm_ry['TID'] == tid].set_index('Strategy').reindex(thresholds)
    tile['Macro_F1'] = pd.Series(macro_f1_per_strategy(conf_tile)).reindex(thresholds)
    region_pm = pm_ry.set_index('Strategy').reindex(thresholds)
    region_pm['Macro_F1'] = pd.Series(region_f1).reindex(thresholds)
    # the three tile dots are dodged around each strategy so equal values do not hide each other
    for offset, (column, color, name) in zip((-0.18, 0.0, 0.18), (('OA', OA_COLOR, 'OA'), ('Kappa', KAPPA_COLOR, 'kappa'),
                                                                 ('Macro_F1', F1_COLOR, 'class F1'))):
        ax_metrics.plot(x, region_pm[column], color=color, linewidth=1.5, alpha=0.5, label=f"Region {name}")
        ax_metrics.scatter(x + offset, tile[column], s=46, color=color, edgecolor=SURFACE, linewidth=1.2, zorder=3,
                           label=f"Tile {name}")
    ax_metrics.set_xticks(x, [thr_labels[t] for t in thresholds], rotation=30, ha='right', rotation_mode='anchor')
    ax_metrics.set_xlim(-0.5, len(thresholds) - 0.5)
    low = float(np.nanmin(tile[['OA', 'Kappa', 'Macro_F1']].to_numpy(dtype=float)))
    ax_metrics.set_ylim(min(0.0, low - 0.05), 1.0)
    ax_metrics.set_ylabel("Agreement (0-1)")
    ax_metrics.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax_metrics.set_axisbelow(True)
    style_axes(ax_metrics)
    ax_metrics.legend(loc='lower left', ncol=3, frameon=False, fontsize=8)
    ax_metrics.set_title("Agreement per strategy (0-1): this tile (dots) vs. the region pooled (lines)", loc='left',
                         fontsize=11)

    # 2. class composition of the tile, MOLCOPA and CCI side by side per strategy
    draw_composition(ax_comp, conf_tile, thresholds, thr_labels)
    ax_comp.set_title("Class composition, MOLCOPA and CCI (% of the common valid pixels)", loc='left', fontsize=11)

    # 3. class composition difference
    share = tile_share_table(conf_tile, thresholds)
    limit = max(float(np.nanmax(np.abs(share.to_numpy(dtype=float)))), 1e-6)
    image = draw_share_diff(ax_share, share, thr_labels, True, True, limit)
    add_share_colorbar(fig, image, [ax_share], 0.05)
    ax_share.set_title("Class share difference, CCI − MOLCOPA (percentage points of the common valid pixels)", loc='left', fontsize=11)

    # 4. main confusions
    table = confusion_table(conf_tile, thresholds, TOP_TILE_CONFUSIONS)
    if not table.empty:
        image = draw_confusions(ax_conf, table, thr_labels, True, True)
        add_colorbar(fig, image, [ax_conf], "Share of the MOLCOPA class (%)", 0.05)
    ax_conf.set_title("Largest disagreements, MOLCOPA class labelled as CCI class (% of the MOLCOPA class)", loc='left', fontsize=11)

    s = scores.loc[tid]
    fig.suptitle(f"{title_of(region, year)}, tile {tid}: {', '.join(reasons)}\n"
                 f"mean OA {s['Mean_OA']:.3f}, mean kappa {s['Mean_Kappa']:.3f}, "
                 f"mean class F1 {s['Mean_Macro_F1']:.3f}; dominant class {s['Dominant_Class']} "
                 f"{s['Dominant_Share']:.0%}; common area {s['Mean_Common_Valid_Ratio']:.0%}",
                 x=0.01, ha='left', fontsize=12)
    add_note(fig, f"All panels use the common valid pixels (labelled in both maps); common area = their share of "
                  f"the tile pixels, mean over strategies.\n"
                  f"{CLASS_F1_NOTE} Region lines: pooled over all tiles of the region.\n"
                  f"Class share difference in percentage points; values such as 3.0e-3 are non-zero but below the "
                  f"cell precision.")
    save(fig, out_dir, f"tile_{tid}_{region}_{year}")


def plot_tiles(tm, tl, pm, pl, out_dir, pack_dir, thresholds, thr_labels):
    """
    Tiles are selected per region and year. A tile selected in one year is also plotted for the other
    years of its region (marked "not selected"), so every selected tile can be compared across years.
    """
    groups = {}
    for (region, year), tm_ry in tm.groupby(['Region', 'Year']):
        conf_ry = tl[(tl['Region'] == region) & (tl['Year'] == year)]
        scores = tile_scores(tm_ry, conf_ry)
        groups[(region, year)] = (tm_ry, conf_ry, scores, select_tiles(scores))

    records = []
    for (region, year), (tm_ry, conf_ry, scores, reasons) in groups.items():
        # tiles selected in another year of the same region -> {TID: ["2024: worst kappa", ...]}
        paired = {}
        for (other_region, other_year), (_, _, _, other_reasons) in groups.items():
            if other_region != region or other_year == year:
                continue
            for tid, why in other_reasons.items():
                if tid not in reasons and tid in scores.index:
                    paired.setdefault(tid, []).append(f"{other_year}: {', '.join(why)}")

        pm_ry = pm[(pm['Region'] == region) & (pm['Year'] == year)]
        region_f1 = macro_f1_per_strategy(pl[(pl['Region'] == region) & (pl['Year'] == year)])
        plot_tile_ranking(scores, reasons, paired, float(pm_ry['OA'].mean()), region, year, out_dir)
        tiles = [(tid, why, True) for tid, why in reasons.items()]
        tiles += [(tid, [f"not selected in {year}; selected in {'; '.join(other)}"], False)
                  for tid, other in paired.items()]
        for tid, why, selected in tiles:
            plot_tile(tid, why, scores, tm_ry, pm_ry, region_f1, conf_ry[conf_ry['TID'] == tid], thresholds,
                      thr_labels, region, year, out_dir)
            figures = tm_ry[tm_ry['TID'] == tid].set_index('Strategy')['Comparison_Figure']
            s = scores.loc[tid]
            records.append({'Region': region, 'Year': year, 'TID': tid, 'Selected': selected,
                            'Reasons': "; ".join(why) if selected else "",
                            'Selected_In_Other_Year': "" if selected else "; ".join(paired[tid]),
                            'Mean_OA': s['Mean_OA'], 'Mean_Kappa': s['Mean_Kappa'],
                            'Mean_Macro_F1': s['Mean_Macro_F1'], 'Dominant_Class': s['Dominant_Class'],
                            'Dominant_Share': s['Dominant_Share'],
                            'Mean_Common_Valid_Ratio': s['Mean_Common_Valid_Ratio'],
                            **{f"Figure_{thr}": figures.get(thr, "") for thr in thresholds}})
    out = pack_dir / "selected_tiles.csv"
    selected = pd.DataFrame(records)
    if selected.empty:  # no tile with enough common valid pixels (MIN_COMMON_RATIO) anywhere
        print(f"[WARN] no tile selected: every tile has less than {MIN_COMMON_RATIO:.0%} common valid pixels")
    else:
        selected = selected.sort_values(['Region', 'TID', 'Year'])
    selected.to_csv(out, index=False)
    print(f"-> Saved: {out}")


# --------------------------------------------------------------------- main ----

def plot_all(pack_dir, out_dir=None):
    pack_dir = Path(pack_dir)
    out_dir = Path(out_dir) if out_dir else pack_dir / "figures"
    out_dir.mkdir(parents=True, exist_ok=True)
    pm, pc, pl, tm, tl = load_pack(pack_dir)
    if 'MOLCOPA_Valid_Ratio' not in pm:
        raise ValueError("pooled_metrics.csv has no MOLCOPA_Valid_Ratio; rebuild the pack with "
                         "build_cci_benchmark_pack.py")
    thresholds = ordered_thresholds(pm['Strategy'])
    thr_labels = {t: threshold_display_name(t) for t in thresholds}

    with plt.rc_context(RC):
        plot_agreement_coverage(pm, out_dir, thresholds, thr_labels)
        plot_ua_pa(pc, out_dir, thresholds, thr_labels)
        plot_share_diff(pc, out_dir, thresholds, thr_labels)
        plot_main_confusions(pl, out_dir, thresholds, thr_labels)
        plot_tiles(tm, tl, pm, pl, out_dir, pack_dir, thresholds, thr_labels)


def main():
    parser = argparse.ArgumentParser(description="Plot CCI HRLC benchmarking figures (PNG + SVG) from the data pack.")
    parser.add_argument("--pack_dir", required=True, help="Output directory of build_cci_benchmark_pack.py.")
    parser.add_argument("--out_dir", default=None, help="Directory for the figures. Defaults to <pack_dir>/figures.")
    args = parser.parse_args()
    plot_all(args.pack_dir, args.out_dir)


if __name__ == "__main__":
    main()
