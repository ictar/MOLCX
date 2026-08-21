# LCM-10 — Copernicus Global Land Cover Map 10 m v1 (LCFM)

| | |
|---|---|
| Producer | Copernicus LMS (EEA/JRC) |
| Resolution | 10 m |
| Map year | 2020 (→ 2019 epoch) |
| Tiles | 176 (3°×3° COGs) |
| Volume | ~6.8 GB |
| Product page | https://land.copernicus.eu/en/products/global-dynamic-land-cover/land-cover-2020-raster-10-m-global-annual |

## Status

**Done** — 176/176 tiles in `downloads/Southeast_Asia/2019/Copernicus_LCFM_LCM-10_2020/`,
6.4 GB. All verified: 36000×36000 (3° at 10 m), EPSG:4326, uint8, values
conforming to the legend.

## How to download

Needs CDSE S3 credentials (below), then — **on the login node**, since
`eodata.dataspace.copernicus.eu` is not reachable from compute nodes:

```bash
set -a; . downloads/SEA/LCM-10/.env; set +a
python3 downloader/downloader.py -f "downloads/SEA/LCM-10/Copernicus_LCFM_LCM-10_Southeast_Asia_download_links.csv" -o downloads
```

Then **run the repair script** — see the upstream defect section below.

The CSV is durable: a static tile index, not signed URLs.

## Credentials — CDSE S3

Access is via the Copernicus Data Space Ecosystem S3 endpoint, not plain HTTP. The CSV
references two env vars:

- `CDSE_S3_ACCESS_KEY`
- `CDSE_S3_SECRET_KEY`

Both live in `downloads/SEA/LCM-10/.env` beside this README (gitignored; see `.env.example`). To make a
new pair, generate one at https://eodata-s3keysmanager.dataspace.copernicus.eu/
with a free CDSE account — self-service and immediate, no per-dataset approval
needed (unlike HRLULC).

Handled natively by `CopernicusCDSES3Downloader` (`downloader/downloader.py:51`), which
reads the key names from the CSV's `access_key_env` / `secret_key_env` columns.

## How the links CSV was built

`Copernicus_LCFM_LCM-10_Southeast_Asia_download_links.csv` (176 rows) was produced with the
same method as the existing Africa / Philippines / Siberia / Amazon CSVs in
`downloads/CCI_HRLC_data_collection/CGLC 10m v1/`:

- Source index: `lcm_global_10m_yearly_v1_cog.csv` (2647 global COGs, `;`-separated,
  with a `bbox` WKT polygon and `s3_path` per tile) shipped in that reference folder.
- Filter: `shapely` intersect of each tile bbox with the SEA AOI box
  (lon 91.5–141.5°E, lat −11.5–29.5°N) — identical logic to
  `Download_Copernicus_LCM-10.py::get_links_for_region`.
- Schema matches the reference CSVs exactly: `region,year,map_name,map_year,type,url,
  access_key_env,secret_key_env` with `type=CDSE-S3`.

Sum of `content_length` over the 176 selected tiles = 6.84 GB.

## Known upstream defect — 51 tiles need `repair_aws_chunked.py`

51 of the 176 objects are stored **on Copernicus S3** with `aws-chunked` transfer framing
baked into the payload — the corruption is upstream, not in our download:

```
100000\r\n II*\0 <1 MiB data> \r\n 100000\r\n <1 MiB data> ... 0\r\n
x-amz-checksum-crc32:Eb1vDw==\r\n\r\n
```

Such files are ~85 bytes larger than the size S3 reports and will not open in
GDAL/rasterio. **Re-downloading does not help** — the bad bytes are what the server holds.

`repair_aws_chunked.py` strips the framing in place and reconstructs the original GeoTIFF.
It verifies each result against the CRC32 in the chunked trailer, then confirms the file
opens as a 36000×36000 raster before replacing the original. Verified byte-exact: repaired
sizes match S3's reported object sizes exactly and every CRC32 matched.

Run it after any (re-)download of this dataset:

```bash
python3 downloads/SEA/LCM-10/repair_aws_chunked.py
```

It is idempotent — files that already open cleanly are skipped. Other CDSE-S3 datasets may
be affected by the same ingestion bug; the script's `DIR` constant points at LCM-10 but the
`dechunk()` logic is generic.

**Note the batch downloader cannot detect this**: it reports success whenever bytes are
written, so `fail_downloaded.json` came back empty despite 51 unusable files. Always
validate CDSE-S3 output by opening the rasters.

## Legend

`LCM-10_legend.csv` / `.xlsx` — 13 classes (10 Tree cover … 110 Snow and ice,
254 Unclassified, 255 No Data), copied from the reference folder. The `.xlsx` also carries
an empty "legend matcher" sheet for the MOLCA class mapping.
