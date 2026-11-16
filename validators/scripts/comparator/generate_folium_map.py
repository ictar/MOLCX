#!/usr/bin/env python3
"""
generate_folium_map.py
======================
Generate an interactive Folium HTML map that visualises benchmark comparison
results across multiple MGRS tiles.

Features
--------
- Each MGRS tile is drawn at its real geographic position as a polygon.
- Multiple comparison groups are shown as separate toggleable layers.
- Clicking a tile opens a popup with a full metrics table and embedded chart.
- A colour-scale legend is included in the map.

Usage
-----
python3 generate_folium_map.py \
    --input_dir "/Volumes/CCI HRLC/.../benchmark_tiles" \
    [--output "map.html"]
"""

import argparse
import base64
import io
import re
import warnings
from pathlib import Path

import folium
import folium.plugins as plugins
import matplotlib
import matplotlib.pyplot as plt
import mgrs as mgrs_lib
import numpy as np
import pandas as pd
from folium import LayerControl
from matplotlib import cm, colors

# Suppress repetitive warnings
warnings.filterwarnings("ignore", category=RuntimeWarning, module="mgrs")
warnings.filterwarnings("ignore", category=matplotlib.MatplotlibDeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning, module="folium")

# ---------------------------------------------------------------------------
# MGRS helpers
# ---------------------------------------------------------------------------

def mgrs_to_bbox(tile_id: str):
    """
    Convert a 5-char MGRS tile code (e.g. '36PTQ') to a WGS-84 bounding box
    [[lat_min, lon_min], [lat_max, lon_max]].

    Strategy: sample a grid of points within the 100 km MGRS square and find
    the WGS-84 envelope.
    """
    m = mgrs_lib.MGRS()
    # Build the MGRS 100km-grid reference for the four corners + centre
    # A 100-km grid square has easting/northing offsets from 0 to 100 000 m
    sample_offsets = [0, 25000, 50000, 75000, 99999]
    lats, lons = [], []
    for e in sample_offsets:
        for n in sample_offsets:
            mgrs_str = f"{tile_id}{e:05d}{n:05d}"
            try:
                lat, lon = m.toLatLon(mgrs_str)
                lats.append(lat)
                lons.append(lon)
            except Exception:
                pass
    if not lats:
        return None
    return [[min(lats), min(lons)], [max(lats), max(lons)]]


def bbox_to_polygon_coords(bbox):
    """Return a list of [lat, lon] pairs forming the four corners of a bbox."""
    lat_min, lon_min = bbox[0]
    lat_max, lon_max = bbox[1]
    return [
        [lat_min, lon_min],
        [lat_min, lon_max],
        [lat_max, lon_max],
        [lat_max, lon_min],
        [lat_min, lon_min],  # close the ring
    ]


# ---------------------------------------------------------------------------
# Colour helpers
# ---------------------------------------------------------------------------

def score_to_color(value: float, cmap_name: str = "RdYlGn") -> str:
    """Map a value in [0,1] to a hex colour string."""
    cmap = matplotlib.colormaps[cmap_name]
    rgba = cmap(float(np.clip(value, 0, 1)))
    return colors.rgb2hex(rgba)


# ---------------------------------------------------------------------------
# Chart helpers
# ---------------------------------------------------------------------------

COMP_COLORS = ["#4C78A8", "#F58518", "#54A24B", "#B279A2", "#E45756", "#72B7B2", "#9D755D", "#EECA3B", "#BAB0AC"]


def make_popup_chart(classes, comp_labels, per_comp_metrics) -> str:
    """
    One compact chart (base64 PNG, shown 340 px wide) of PA / UA / F1 per class and map:
    for every class one bar per map = F1, with PA (down triangle) and UA (up triangle) on the bar.
    classes: x order (as in the popup table); per_comp_metrics: [{class: {"PA", "UA", "F1"}}] per map.
    """
    n_comp = len(comp_labels)
    fig, ax = plt.subplots(figsize=(3.4, 2.1), dpi=160)
    width = 0.8 / max(n_comp, 1)
    x = np.arange(len(classes))
    for j, (label, metrics) in enumerate(zip(comp_labels, per_comp_metrics)):
        color = COMP_COLORS[j % len(COMP_COLORS)]
        xs = x - 0.4 + width * (j + 0.5)

        def values(field):
            out = []
            for cls in classes:
                try:
                    out.append(float(metrics.get(cls, {}).get(field)))
                except (TypeError, ValueError):
                    out.append(np.nan)
            return np.array(out)

        ax.bar(xs, values("F1"), width=width * 0.9, color=color, alpha=0.85, label=label, zorder=2)
        marker_size = 16 if n_comp <= 2 else 9
        ax.scatter(xs, values("PA"), marker="v", s=marker_size, color="#222", linewidths=0, zorder=3)
        ax.scatter(xs, values("UA"), marker="^", s=marker_size, color="#222", linewidths=0, zorder=3)

    ax.set_ylim(0, 1.02)
    ax.set_yticks([0, 0.5, 1])
    ax.set_xticks(x)
    ax.set_xticklabels([c if len(c) <= 10 else c[:9] + "." for c in classes], rotation=35, ha="right", fontsize=6.5)
    ax.tick_params(axis="y", labelsize=6.5, length=2, pad=1)
    ax.tick_params(axis="x", length=0, pad=1)
    ax.yaxis.grid(True, color="#e5e5e5", linewidth=0.5, zorder=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_linewidth(0.5)
        ax.spines[side].set_color("#999")
    ax.set_xlim(-0.5, len(classes) - 0.5)

    # legend: maps (colours) + markers
    handles = [plt.Rectangle((0, 0), 1, 1, color=COMP_COLORS[j % len(COMP_COLORS)], alpha=0.85) for j in range(n_comp)]
    names = [f"F1 {l}" if n_comp == 1 else l for l in comp_labels]
    handles += [plt.Line2D([], [], marker="v", linestyle="none", color="#222", markersize=4),
                plt.Line2D([], [], marker="^", linestyle="none", color="#222", markersize=4)]
    names += ["PA", "UA"]
    ax.legend(handles, names, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=min(len(names), 6),
              fontsize=6.5, frameon=False, handlelength=1.0, handletextpad=0.3, columnspacing=0.8, borderaxespad=0.2)

    fig.tight_layout(pad=0.3)
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def short_comp_name(comp_name: str) -> str:
    """compare_molcx_MixOAMajor_3_067_esa_cci_ph2 -> MixOAMajor_3_067, compare_molca_esa_cci_ph2 -> MOLCA."""
    name = comp_name.replace("compare_", "", 1)
    name = re.sub(r'_esa_cci_ph\d+$', '', name)
    if name.startswith("molcx_"):
        name = name[len("molcx_"):]
    if name == "molca":
        return "MOLCA"
    match = re.match(r'^(Majority|MixOAMajor)_\d+_(\d+)$', name)  # e.g. MixOAMajor_3_067 -> Mix 0.67
    if match:
        digits = match.group(2)
        threshold = float(f"{digits[0]}.{digits[1:]}") if len(digits) > 1 else float(digits)
        return f"{'Mix' if match.group(1) == 'MixOAMajor' else 'Maj'} {threshold:g}"
    return name


def _cell(value, bold=False, pad="1px 3px"):
    """Table cell coloured like the map (red-yellow-green over 0-1)."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "<td style='text-align:center;color:#999'>-</td>"
    weight = "font-weight:600;" if bold else ""
    return (f"<td style='text-align:center;padding:{pad};{weight}"
            f"background:{score_to_color(v)}cc'>{v:.2f}</td>")


SUMMARY_METRICS = [("Overall_Accuracy", "OA"), ("Kappa", "Kappa"), ("MCC", "MCC")]


def build_popup_html(tid: str, tile_all_comps: dict, with_chart: bool = True) -> str:
    """
    Compact popup: one summary row per comparison (OA / Kappa / MCC) and one class table, cells coloured by value.
    With one or two comparisons the class table shows PA / UA / F1 per comparison, with more only F1.
    Classes are sorted by their share of the reference pixels (Support); hover a class for its pixel count.
    with_chart=True adds one compact chart below the table: F1 bars per class and map, PA / UA markers.
    """
    comp_names = sorted(c for c in tile_all_comps if tile_all_comps[c])
    labels = [short_comp_name(c) for c in comp_names]
    th = "padding:2px 3px;background:#f0f0f0;font-weight:600"

    # 1. summary: one row per comparison
    summary_head = "".join(f"<th style='{th}'>{short}</th>" for _, short in SUMMARY_METRICS)
    summary_rows = ""
    for c, label in zip(comp_names, labels):
        metrics = tile_all_comps[c]["metrics"]
        summary_rows += (f"<tr><td style='padding:1px 3px;white-space:nowrap' title='{c}'>{label}</td>"
                         + "".join(_cell(metrics.get(k), bold=(k == "Overall_Accuracy")) for k, _ in SUMMARY_METRICS)
                         + "</tr>")

    # 2. classes x comparisons
    per_comp = {c: {m["Class"]: m for m in tile_all_comps[c].get("class_metrics", [])} for c in comp_names}
    support = {}
    for c in comp_names:
        for cls, m in per_comp[c].items():
            try:
                support[cls] = max(support.get(cls, 0), int(float(m.get("Support", 0))))
            except (TypeError, ValueError):
                support.setdefault(cls, 0)
    total = sum(support.values()) or 1
    classes = sorted(support, key=lambda k: -support[k])
    fields = ["PA", "UA", "F1"] if len(comp_names) <= 2 else ["F1"]
    wide = len(comp_names) * len(fields) > 3  # two maps x PA / UA / F1: smaller font and narrower class column
    pad, class_width = ("0 2px", 72) if wide else ("1px 3px", 110)

    if len(comp_names) > 1:
        group_head = "<tr><th></th><th></th>" + "".join(
            f"<th colspan='{len(fields)}' style='{th};border-left:2px solid #fff;white-space:normal'>{label}</th>" for label in labels) + "</tr>"
    else:
        group_head = ""
    field_head = (f"<tr><th style='{th};text-align:left'>Class</th><th style='{th}' title='share of the reference pixels'>%</th>"
                  + "".join(f"<th style='{th}'>{f}</th>" for _ in comp_names for f in fields) + "</tr>")
    class_rows = ""
    for cls in classes:
        share = 100 * support[cls] / total
        row = (f"<tr title='{support[cls]:,} reference pixels'>"
               f"<td style='padding:1px 3px;white-space:nowrap;max-width:{class_width}px;overflow:hidden;text-overflow:ellipsis'>{cls}</td>"
               f"<td style='text-align:right;padding:1px 3px;color:#555'>{share:.0f}</td>")
        for c in comp_names:
            m = per_comp[c].get(cls, {})
            row += "".join(_cell(m.get(f), bold=(f == "F1"), pad=pad) for f in fields)
        class_rows += row + "</tr>"

    chart = ""
    if with_chart:
        png = make_popup_chart(classes, labels, [per_comp[c] for c in comp_names])
        chart = f"<img src='data:image/png;base64,{png}' style='width:100%;margin-top:4px'/>"

    return f"""
    <div style="font-family:sans-serif;font-size:11px;width:340px">
      <div style="font-size:13px;font-weight:700;margin:0 0 4px 0">Tile {tid}</div>
      <table style="border-collapse:collapse;width:100%;margin-bottom:6px">
        <tr><th style="{th};text-align:left">Map</th>{summary_head}</tr>
        {summary_rows}
      </table>
      <div style="max-height:220px;overflow-y:auto">
        <table style="border-collapse:collapse;width:100%;font-size:{'10px' if wide else '11px'}">
          {group_head}{field_head}
          {class_rows}
        </table>
      </div>
      <div style="color:#777;font-size:10px;margin-top:3px">PA / UA / F1 per class (CCI vs reference map); % = share of the reference pixels</div>
      {chart}
    </div>
    """


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def extract_tid(filename: str) -> str:
    match = re.search(r'_([0-9]{2}[A-Z]{3})_', filename)
    if match:
        return match.group(1)
    match = re.search(r'([0-9]{2}[A-Z]{3})', filename)
    return match.group(1) if match else "UNKNOWN"


def load_comparison_data(benchmark_dir: Path):
    """
    Returns a dict:
      {
        comp_name: {
          tid: {
            "metrics": {col: val, ...},
            "class_metrics": [{"Class": c, "PA": p, "UA": u, "F1": f}, ...],
          },
          ...
        },
        ...
      }
    """
    data = {}
    comp_dirs = [d for d in benchmark_dir.iterdir() if d.is_dir() and d.name != "aggregated_results"]

    for comp_dir in comp_dirs:
        comp_name = comp_dir.name
        data[comp_name] = {}

        metric_files = [f for f in comp_dir.glob("*_all_metrics_summary.csv")
                        if not f.name.startswith("._")]
        report_files = [f for f in comp_dir.glob("*_classification_report.csv")
                        if not f.name.startswith("._")]

        # Build a tid → metrics dict
        metrics_by_tid = {}
        for f in metric_files:
            tid = extract_tid(f.name)
            if tid == "UNKNOWN": continue
            try:
                df = pd.read_csv(f).fillna(0)
                if "Metric" in df.columns and "Value" in df.columns:
                    metrics_by_tid[tid] = dict(zip(df["Metric"], df["Value"]))
            except Exception as e:
                print(f"  [WARN] Could not read {f.name}: {e}")

        # Build a tid → class_metrics dict
        class_metrics_by_tid = {}
        for f in report_files:
            tid = extract_tid(f.name)
            if tid == "UNKNOWN": continue
            try:
                df = pd.read_csv(f).fillna(0)
                if all(c in df.columns for c in ["Class", "PA", "UA", "F1", "Support"]):
                    class_metrics_by_tid[tid] = df[["Class", "PA", "UA", "F1", "Support"]].to_dict("records")
            except Exception as e:
                print(f"  [WARN] Could not read {f.name}: {e}")

        # Merge
        all_tids = set(metrics_by_tid) | set(class_metrics_by_tid)
        for tid in all_tids:
            data[comp_name][tid] = {
                "metrics": metrics_by_tid.get(tid, {}),
                "class_metrics": class_metrics_by_tid.get(tid, []),
            }

    return data


# ---------------------------------------------------------------------------
# Legend
# ---------------------------------------------------------------------------

def add_colorbar_legend(m: folium.Map):
    """Add a simple RdYlGn colour-scale legend."""
    colormap = folium.LinearColormap(
        colors=["#d73027", "#fee08b", "#1a9850"],
        vmin=0, vmax=1,
        caption="Score",
    )
    colormap.add_to(m)


# ---------------------------------------------------------------------------
# Main map builder
# ---------------------------------------------------------------------------

def build_map(data: dict, output_path: Path, year: int = 2019, popup_chart: bool = True):
    # Start centred on the world; Folium will fit bounds later
    m = folium.Map(location=[0, 20], zoom_start=4, tiles=None)

    # Base Maps
    folium.TileLayer(
        tiles='CartoDB positron',
        name='Light Map (CartoDB)',
        overlay=False,
        control=True
    ).add_to(m)

    folium.TileLayer(
        tiles='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
        attr='Esri World Imagery',
        name='Esri Satellite (Recent)',
        overlay=False,
        control=True
    ).add_to(m)

    folium.TileLayer(
        tiles=f'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-{year}_3857/default/GoogleMapsCompatible/{{z}}/{{y}}/{{x}}.jpg',
        attr=f'Sentinel-2 cloudless {year} by EOX',
        name=f'Sentinel-2 {year} (Satellite)',
        overlay=False,
        control=True
    ).add_to(m)

    all_bounds = []
    
    # We will create layers for these key metrics
    target_metrics = ["Overall_Accuracy", "Kappa"]

    grouped_layers = {}
    popup_cache = {}  # tid -> popup HTML

    # Iterate over combinations of (Comparison, Metric)
    for comp_idx, (comp_name, tile_dict) in enumerate(sorted(data.items())):
        # Calculate concentric scale factor (1.0 for first, 0.8 for second, 0.6 for third, etc.)
        scale = max(0.4, 1.0 - (comp_idx * 0.2))
        
        group_label = f"Compare: {comp_name.replace('compare_', '')}"
        grouped_layers[group_label] = []

        for i, metric_name in enumerate(target_metrics):
            # Only show the first metric of the first comparison by default
            show_layer = (i == 0 and comp_idx == 0)
            fg = folium.FeatureGroup(name=f"{metric_name}", show=show_layer)
            grouped_layers[group_label].append(fg)

            for tid, info in tile_dict.items():
                bbox = mgrs_to_bbox(tid)
                if bbox is None:
                    if i == 0 and comp_idx == 0:
                        print(f"  [SKIP] Could not resolve MGRS bbox for {tid}")
                    continue

                if i == 0 and comp_idx == 0:
                    all_bounds.append(bbox[0])
                    all_bounds.append(bbox[1])

                # Apply scaling for concentric polygons
                lat_min, lon_min = bbox[0]
                lat_max, lon_max = bbox[1]
                lat_center = (lat_min + lat_max) / 2
                lon_center = (lon_min + lon_max) / 2
                d_lat = (lat_max - lat_min) / 2
                d_lon = (lon_max - lon_min) / 2
                
                scaled_bbox = [
                    [lat_center - d_lat * scale, lon_center - d_lon * scale],
                    [lat_center + d_lat * scale, lon_center + d_lon * scale]
                ]

                metrics = info["metrics"]

                # Use the target metric for color. Fallback to 0 if not found.
                metric_val = float(metrics.get(metric_name, 0))
                fill_color = score_to_color(metric_val)

                # Gather data for ALL comparisons for this specific tile
                tile_all_comps = {c_name: data[c_name].get(tid) for c_name in data if tid in data[c_name]}

                if tid not in popup_cache:
                    popup_cache[tid] = build_popup_html(tid, tile_all_comps, with_chart=popup_chart)
                popup = folium.Popup(
                    folium.Html(popup_cache[tid], script=True),
                    max_width=360,
                )

                tooltip_text = (
                    f"<b>{tid}</b><br/>"
                    f"OA: {float(metrics.get('Overall_Accuracy', 0)):.3f}<br/>"
                    f"Kappa: {float(metrics.get('Kappa', 0)):.3f}"
                )

                folium.Polygon(
                    locations=bbox_to_polygon_coords(scaled_bbox),
                    color="#555",
                    weight=1.5,
                    fill=True,
                    fill_color=fill_color,
                    fill_opacity=0.6,
                    popup=popup,
                    tooltip=folium.Tooltip(tooltip_text),
                ).add_to(fg)

            fg.add_to(m)

    # Fit map to data bounds
    if all_bounds:
        lats = [b[0] for b in all_bounds]
        lons = [b[1] for b in all_bounds]
        m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]])

    # Controls
    plugins.GroupedLayerControl(
        grouped_layers,
        collapsed=False,
        exclusive_groups=False
    ).add_to(m)
    
    # LayerControl handles basemaps
    LayerControl(position='topleft', collapsed=True).add_to(m)
    add_colorbar_legend(m)
    plugins.Fullscreen().add_to(m)
    plugins.MeasureControl().add_to(m)

    m.save(str(output_path))
    print(f"\n✅ Map saved to: {output_path}")


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate an interactive Folium map of benchmark results."
    )
    parser.add_argument(
        "--input_dir", required=True,
        help="Path to benchmark_tiles directory containing comparison subdirectories."
    )
    parser.add_argument(
        "--output", default=None,
        help="Output HTML file path. Default: <input_dir>/aggregated_results/benchmark_map.html"
    )
    parser.add_argument(
        "--year", type=int, default=2019,
        help="Imagery year for the Sentinel-2 basemap (e.g. 2019)."
    )
    parser.add_argument(
        "--no_popup_chart", action="store_true",
        help="Popups with the tables only, without the PA / UA / F1 chart (smaller HTML)."
    )
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    output_path = Path(args.output) if args.output else \
        input_dir / "aggregated_results" / "benchmark_map.html"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"Loading data from: {input_dir}")
    data = load_comparison_data(input_dir)

    total_tiles = sum(len(v) for v in data.values())
    print(f"Found {len(data)} comparison group(s), {total_tiles} tile entries total.")

    build_map(data, output_path, year=args.year, popup_chart=not args.no_popup_chart)
