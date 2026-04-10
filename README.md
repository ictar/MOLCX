

# Introduction

Folder Structure:
```py
├───config # Global default configuration
├───datasets # Classes for different datasets
├───docs # Documentation
├───downloader # For Data Downloading
├───matcher
│   ├───legend_matcher
│   ├───notebooks
├───molcx
│   ├───harmonized_rec_rules
├───notebooks
├───preprocessors # preprocess policy for different datasets
├───test_reports
├───tools
├───usecases
├───utils # utilities
└───validators # result validation
```

## Environment Setup

### Using conda

```sh
conda create -n grass_env -c conda-forge grass gdal python=3.11.7 -y
conda activate grass_env
# check versions
grass --version
python --version
python -c "from osgeo import gdal; print('GDAL Version:', gdal.__version__)"

# install requirements
pip install -r requirements.txt --force-reinstall --no-cache-dir
```

## Download
Mutiple Downloaders are implementaion
- Basic
  - `type=URL`: Based on the given url, the raster file can be obtained directly.
  - `type=URL_UNARCHIVE`: Based on the given url, an archived file is obtained and unarchive operation will be execute to get the raster file.
  - `type=GEE`: Download from Google Earth Egnine.
- Custom for some datasets
  - `type=GLC_FCS30D`: Used for GLC_FCS30D

```sh
# basic download
# download WorldCover dataset whose information are sepcified in  "WorldCover_Africa_download_links.csv", to the folder "Existing_products"
python .\downloader.py -f "WorldCover_Africa_download_links.csv" -o "Existing_products"

# download dataset hosted in GEE
# dwonload DynamicWolrd whose information are specified in "DynamicWorld_Africa_download_links.csv", to the folder "Existing_products", giving the authentication file "cci-hrlc-ph2-benchmarking-f54c633a7075.json"
python .\downloader.py -f "DynamicWorld_Africa_download_links.csv" -o "Existing_products" -k "cci-hrlc-ph2-benchmarking-f54c633a7075.json"

# download dataset with request header set
export GL30_Headers=""
python .\downloader.py -f "GL30_Africa_download_links.csv" -o "Existing_products"
```

## Matcher
### AOI and Dataset Converage
> The result of each execution will be saved into a csv file with timestamp as a postfix.

Use cases:
```sh
# Check intersection of Africa + Siberia areas and DynamicWorld dataset. "Used_Maps.yaml" which contains all the area and dataset information. Folder "Existing_products" contains all the datasets to check. Do not removed the unintersected images.
python .\matcher\aoi_dataset_matcher.py "Used_Maps.yaml" "Africa;Siberia" "DynamicWorld" false "Existing_products"

# Check intersection of all areas and datasets specified in "Used_Maps.yaml" which contains all the area and dataset information. Folder "Existing_products" contains all the datasets to check. Do not removed the unintersected images.
python .\matcher\aoi_dataset_matcher.py "Used_Maps.yaml" * * false "Existing_products"
```
### Legend Matcher
#### Idea
Legend matching based on the co-occurrence matrix between two maps.
> A co-occurrence matrix is a two-dimensional matrix where each element represents the frequency of occurrence of the same classification pairs in different maps.

Steps:
1. Calculate the co-occurrence matrix between maps.
   1. Make sure two maps are consistent in terms of CRS/Resolution/Extent
   2. Initialize an empty co-occurrence matrix for each category in the map legend.
   3. **Incrementally process tiles**: Process each tile in turn, calculate its co-occurrence with the categories at the same position in other maps, and update the co-occurrence matrix.
2. **Maximum likelihood matching**: Based on the co-occurrence matrix, use the maximum likelihood method to determine the matching relationship.
3. Save the matching results as a report 

#### Usage


## Map Generator

### MOLCA
#### Windows
> Make sure we have set the environment variable "MOLCX_DIR" to the path of this repo.
1. Open GRASS GIS
2. Run the following commands in GRASS GIS terminal:
```sh
cd %MOLCX_DIR%/usecases
set GISDBASE=C:\Users\XU\Documents\grassdata
set LOCATION_NAME=MOLCX_Cycle1
set MAPSET=PERMANENT
python molca_cycle1_tiles.py "%MOLCX_DIR%/usecases/molca_cycle1_tiles_africa_2019_config.yaml"
```

#### MacOS

#### CINECA


### MOLCOPA

#### Windows

#### MacOS
> Make sure we have set the environment variable "MOLCX_DIR" to the path of this repo.
1. Open GRASS GIS
2. Run the following commands in GRASS GIS terminal:
```sh
cd $MOLCX_DIR/usecases
export GISDBASE=/Users/qiong/grassdata
export LOCATION_NAME=MOLCX_Cycle1
export MAPSET=PERMANENT
python molca_cycle1_tiles.py molcopa_cycle1_tiles_africa_2019_config_macos.yaml
```

#### CINECA

# How to run in CINECA

## Using GRASS GIS
1. Install grass gis in CINECA
```sh
wget https://github.com/OSGeo/grass/releases/download/8.4.1/grass-8.4.1.tar.gz
tar -xvzf grass-8.4.1.tar.gz
cd grass-8.4.1
CFLAGS="-g -Wall" ./configure --prefix=$HOME/local/grass-8.4.1 --with-zstd-includes=$HOME/local/zstd/include --with-zstd-libs=$HOME/local/zstd/lib  --with-proj-includes=$HOME/local/proj-9.3.1/include --with-proj-libs=$HOME/local/proj-9.3.1/lib64 --with-proj-share=$HOME/local/proj-9.3.1/share --without-pdal --with-fftw-libs=$HOME/local/fftw/lib --with-fftw-includes=$HOME/local/fftw/include --with-gdal=$HOME/local/gdal-3.10.0/bin/gdal-config

make
```
1. Create a new grass data location
```
export GISDBASE=$WORK/GRASSDATA
mkdir -p $GISDBASE
grass -c EPSG:4326 $GISDBASE/my_location
grass $GISDBASE/my_location/PERMANENT
```
1. Upload scripts to CINECA
2. Upload required data to CINECA
3. Write a job (a `.slurm` script)
4. Submit a job

## Validators

The `validators` package provides a suite of tools for evaluating generated LULC maps and performing statistical analysis.

### Key Tools

#### 1. End-to-End Evaluation Pipeline (`evaluate_molcopa_threshold.py`)

This script evaluates multi-threshold LULC label rasters against validation/test samples.

- **Stratified Split**: Automatically splits GeoJSON samples into validation and test sets.
- **Precision Sampling**: Extracts pixel values from threshold rasters with **automatic CRS alignment** (handles UTM zone differences).
- **Comprehensive Metrics**: Computes OA, Kappa, F1-Score, UA/PA, IoU, and MCC.
- **Robustness Analysis**: Identifies sample points valid across all thresholds.
- **Visual Reports**: Generates PR curves, confusion matrices, and a final Markdown report.

#### 2. NoData Analysis (`nodata.py`)

Used for quick statistical analysis of NoData and valid pixels in individual or batch rasters.

- **Pixel Statistics**: Counts total vs. NoData pixels and calculates ratios.
- **Class Distribution**: Reports class-wise pixel counts and percentages.
- **Batch Processing**: Scans directories for matching tiles and generates summary CSVs.

### Core Modules

- **`indices.py`**: Core metrics calculation logic and efficient spatial sampling.
- **`error_matrix.py`**: Utilities for generating and visualizing multi-class confusion matrices.
- **`comparator.py`**: Computes consistency matrices between different map versions/thresholds.
- **`sample_analysis.py`**: Advanced spatial analysis of sample points (hotspot maps, distribution plots).
- **`stats.py`**: Tile-based area and pixel count calculation.
