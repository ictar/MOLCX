import pandas as pd
import contextily as ctx  # use for basemaps
import geopandas as gpd
import matplotlib.pyplot as plt
from scipy.stats import gaussian_kde

import numpy as np

###############################################################################
# Methods for Statistical Analysis
###############################################################################
def calculate_class_distribution(gdf, class_col, label_codes=None):
    """
    Calculate the class distribution of sample points.
    Args:
        gdf: GeoDataFrame containing sample points with a class column.
        class_col: Name of the column containing class labels.
        label_codes: Optional dictionary mapping class codes to labels (if needed).
    Returns:
        A DataFrame with class labels and their corresponding counts and percentages.
    """
    total_samples = len(gdf)
    distribution = gdf[class_col].value_counts().reset_index()
    distribution.columns = [class_col, 'count']
    if label_codes:
        distribution[class_col + '_label'] = distribution[class_col].map(label_codes)
    distribution['percentage'] = distribution['count'] / total_samples * 100
    return distribution


###############################################################################
# Methods for Plotting
###############################################################################

def plot_spatial_distribution(region, legend_path, gpkg_path, layer_name, class_col, crs_epsg=3857, figarr=(2,1), figsize=(16, 14), out_path=None):
    # load legend info
    legend_df = pd.read_csv(legend_path)
    legend_lst = legend_df.to_dict('records')
    label_codes = { int(ele['Class code']): ele['Label'] for ele in legend_lst if ele['Label'].upper() != 'NO DATA'}
    # load data
    gdf = gpd.read_file(gpkg_path, layer=layer_name)
    class_label_col = class_col + "_label"
    gdf[class_label_col] = gdf[class_col].replace(label_codes)

    fig, axes = plt.subplots(*figarr, figsize=figsize)
    # plot in CartoDB.Positron
    gdf.to_crs(epsg=crs_epsg).plot(ax=axes[0], column=class_label_col, categorical=True, legend=True, legend_kwds={'bbox_to_anchor': (1, 1)}, cmap="tab20", markersize=10, alpha=0.8)
    ctx.add_basemap(axes[0], source=ctx.providers.CartoDB.Positron)
    axes[0].set_title(f"Spatial Distribution of Sample Points ({region})")
    axes[0].axis("off")
    # plot in NASAGIBS.BlueMarble
    gdf.to_crs(epsg=crs_epsg).plot(ax=axes[1], column=class_label_col, categorical=True, legend=True, legend_kwds={'bbox_to_anchor': (1, 1)}, cmap="tab20", markersize=10, alpha=0.8)
    ctx.add_basemap(axes[1], source=ctx.providers.NASAGIBS.BlueMarble)
    #axes[1].set_title(f"Spatial Distribution of Sample Points ({region})")
    axes[1].axis("off")
    
    plt.tight_layout()
    
    if out_path:
        plt.savefig(out_path, dpi=300, bbox_inches='tight')
        print(f"Saved to {out_path}")
        plt.close(fig)
    else:
        plt.show()
        
    out_hotspot_path = out_path.with_stem(out_path.stem + "_hotspot") if out_path else None
    plot_hotspot_map(gdf, title=f"Hotspot Map of Sample Points ({region})", out_path=out_hotspot_path)
    

def plot_hotspot_map(gdf, bandwidth=500, cmap="YlOrBr", title="Hotspot Map of Sample Points", out_path=None):
    """
    Generate a hotspot map based on sample points.
    Args:
        gdf: GeoDataFrame containing point geometries of sample locations.
        bandwidth: Bandwidth for KDE in meters (default: 500m).
        cmap: Colormap for the hotspot (default: "YlOrBr").
        title: Title of the plot.
        out_path: Path to save the output image (optional).
    """
    # Transform to Web Mercator (meters)
    gdf_proj = gdf.to_crs(epsg=3857)
    coords = np.array([(point.x, point.y) for point in gdf_proj.geometry])

    if len(coords) < 2:
        print("Not enough points for KDE. At least 2 points are required.")
        return

    # Estimate bandwidth in terms of the coordinate units (meters in Web Mercator)
    kde = gaussian_kde(coords.T, bw_method=bandwidth / np.std(coords))
    
    # Construct grid for plotting
    x_min, y_min, x_max, y_max = gdf_proj.total_bounds
    x_grid, y_grid = np.mgrid[x_min:x_max:500j, y_min:y_max:500j]
    grid_coords = np.vstack([x_grid.ravel(), y_grid.ravel()])
    density = kde(grid_coords).reshape(x_grid.shape)

    # Visualize with contextily basemap
    fig, ax = plt.subplots(figsize=(10, 8))
    ax.imshow(np.rot90(density), cmap=cmap, extent=[x_min, x_max, y_min, y_max])
    gdf_proj.plot(ax=ax, markersize=2, color="black", alpha=0.5)  # overlay sample points
    ctx.add_basemap(ax, crs=gdf_proj.crs)
    ax.set_title(title)
    ax.axis("off")
    plt.tight_layout()
    if out_path:
        plt.savefig(out_path, dpi=300, bbox_inches='tight')
        print(f"Saved to {out_path}")
        plt.close(fig)
    else:
        plt.show()

def plot_sample_points_hist(sample_df, sample_col_name, out_path=None):
    #print(sample_df[sample_col_name])
    ax = sample_df[sample_col_name].hist(bins=30, color='skyblue', edgecolor='black', grid=True)
    ax.set_title(f"Value Distribution of Sample Points (total={len(sample_df)})")
    ax.set_xlabel("Value")
    ax.set_ylabel("Count")
    if out_path:
        plt.savefig(out_path, dpi=300, bbox_inches='tight')
        print(f"Saved to {out_path}")
        plt.close()
    else:
        plt.show()