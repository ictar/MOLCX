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
import seaborn as sns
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

def make_popup_chart(tid: str, tile_all_comps: dict) -> str:
    """
    Return a base64-encoded PNG string showing PA, UA, and F1
    for this tile across all comparisons.
    """
    sns.set_theme(style="whitegrid", context="notebook")
    # 3 rows, 1 column for PA, UA, F1
    fig, axes = plt.subplots(3, 1, figsize=(8, 12), sharex=True)

    records = []
    for comp_name, info in tile_all_comps.items():
        if not info: continue
        metrics_list = info.get("class_metrics", [])
        short_comp = comp_name.replace("compare_", "")
        for m in metrics_list:
            records.append({
                "Comparison": short_comp, 
                "Class": m["Class"], 
                "PA": float(m["PA"]),
                "UA": float(m["UA"]),
                "F1": float(m["F1"])
            })

    if records:
        df = pd.DataFrame(records)
        target_metrics = ["PA", "UA", "F1"]
        for idx, metric in enumerate(target_metrics):
            sns.lineplot(data=df, x="Class", y=metric, hue="Comparison", marker='o', markersize=8, linewidth=2, ax=axes[idx])
            axes[idx].set_ylim(0, 1.1)
            axes[idx].set_ylabel(metric)
            if idx == 0:
                axes[idx].set_title(f"Class-wise Performance: {tid}", fontsize=14)
            if idx < 2:
                axes[idx].get_legend().remove()
            else:
                axes[idx].legend(title="Comparison", bbox_to_anchor=(0.5, -0.3), loc='upper center', ncol=2)
                axes[idx].tick_params(axis="x", labelsize=10, rotation=35)
    else:
        for ax in axes:
            ax.text(0.5, 0.5, "No Data", ha="center", va="center")

    plt.tight_layout()
    buf = io.BytesIO()
    plt.savefig(buf, format="png", dpi=100)
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


def build_popup_html(tid: str, tile_all_comps: dict) -> str:
    """Build a rich HTML popup string with a combined table and chart."""
    chart_b64 = make_popup_chart(tid, tile_all_comps)

    comp_names = sorted([c for c in tile_all_comps.keys() if tile_all_comps[c]])
    th_cols = "".join([f"<th style='text-align:right;padding:3px'>{c.replace('compare_', '')}</th>" for c in comp_names])

    # 1. Main Metrics Table (OA, Kappa, F1)
    metric_rows = ""
    key_order = ["Overall_Accuracy", "Kappa", "F1"]
    for k in key_order:
        td_cols = ""
        has_data = False
        for c in comp_names:
            info = tile_all_comps[c]
            val = info["metrics"].get(k, None)
            if val is not None:
                has_data = True
                try:
                    v_fmt = f"{float(val):.4f}"
                except:
                    v_fmt = str(val)
            else:
                v_fmt = "-"
            td_cols += f"<td style='text-align:right'>{v_fmt}</td>"
        if has_data:
            metric_rows += f"<tr style='border-bottom:1px solid #ddd'><td><b>{k}</b></td>{td_cols}</tr>"

    # 2. Class Support Table
    # Headers for each comparison
    th_sup_cols = "".join([f"<th style='text-align:right;padding:2px'>{c.replace('compare_', '')}</th>" for c in comp_names])
    
    support_rows = ""
    # Get a master list of classes (ordered as found)
    all_classes = []
    for c in comp_names:
        for m in tile_all_comps[c].get("class_metrics", []):
            if m["Class"] not in all_classes:
                all_classes.append(m["Class"])
    
    for cls in all_classes:
        td_sup_cols = ""
        for c in comp_names:
            sup_val = "-"
            for m in tile_all_comps[c].get("class_metrics", []):
                if m["Class"] == cls:
                    try:
                        sup_val = f"{int(m.get('Support', 0))}"
                    except:
                        sup_val = str(m.get('Support', "-"))
                    break
            td_sup_cols += f"<td style='text-align:right'>{sup_val}</td>"
        support_rows += f"<tr style='border-bottom:1px solid #eee'><td>{cls}</td>{td_sup_cols}</tr>"

    html = f"""
    <div style="font-family:sans-serif;width:480px">
      <h4 style="margin:4px 0;color:#333">Tile: {tid}</h4>
      
      <p style="font-size:12px;margin:8px 0 4px 0"><b>Summary Metrics</b></p>
      <table style="width:100%;border-collapse:collapse;font-size:11px;margin-bottom:10px">
        <tr style="background:#f0f0f0">
          <th style="text-align:left;padding:3px">Metric</th>
          {th_cols}
        </tr>
        {metric_rows}
      </table>

      <p style="font-size:12px;margin:8px 0 4px 0"><b>Class Support (Pixels)</b></p>
      <div style="max-height:150px;overflow-y:auto;border:1px solid #ddd;margin-bottom:10px">
        <table style="width:100%;border-collapse:collapse;font-size:10px">
          <tr style="background:#f9f9f9;position:sticky;top:0">
            <th style="text-align:left;padding:2px">Class</th>
            {th_sup_cols}
          </tr>
          {support_rows}
        </table>
      </div>

      <img src="data:image/png;base64,{chart_b64}" style="width:100%;border-radius:4px"/>
    </div>
    """
    return html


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

def build_map(data: dict, output_path: Path, year: int = 2019):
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

                popup_html = build_popup_html(tid, tile_all_comps)
                popup = folium.Popup(
                    folium.Html(popup_html, script=True),
                    max_width=500,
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
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    output_path = Path(args.output) if args.output else \
        input_dir / "aggregated_results" / "benchmark_map.html"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"Loading data from: {input_dir}")
    data = load_comparison_data(input_dir)

    total_tiles = sum(len(v) for v in data.values())
    print(f"Found {len(data)} comparison group(s), {total_tiles} tile entries total.")

    build_map(data, output_path, year=args.year)
