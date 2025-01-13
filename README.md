

# Introduction
## Download
Mutiple Downloaders are implementaion
- Basic
  - `type=URL`
  - `type=URL_UNARCHIVE`
  - `type=GEE`
- Custom for some datasets
  - `type=GLC_FCS30D`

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

### MOLCAP

# How to run in CINECA

## Using GRASS GIS
1. Install grass gis
```

```
2. Create a new grass data location
3. Upload scripts to CINECA
4. Upload required data to CINECA
5. Write a job (a `.slurm` script)
6. Submit a job