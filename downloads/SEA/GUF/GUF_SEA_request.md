# GUF (DLR) — SEA data request

**GUF cannot be downloaded programmatically.** There is no public URL, no API, no
token-based endpoint. DLR distributes it only by email request against a signed
licence agreement. This file is the prepared request; someone has to send it.

## Why there is no download script

The DLR EOC Geoservice publishes GUF as **WMS view layers only**
(`GUF04_DLR_v1_Mosaic`, `GUF28_DLR_v1_Mosaic`) — those render map images and cannot
be used to retrieve the source rasters. The official access page
(https://www.dlr.de/en/eoc/research-transfer/projects-missions/global-urban-footprint/guf-data-and-access)
states the only route to the raster data is emailing a completed licence + order
form. This is why the `GUF` folder has no links CSV while every other dataset does:
it is a process gap, not an oversight.

## How to request

Send to **guf@dlr.de**, attaching the completed licence agreement / order form
(`DLR-GUF_LicenseAgreement-and-OrderForm.pdf`, in
`downloads/CCI_HRLC_data_collection/GUF/`), and state in the mail body:

1. **Resolution:** 0.4 arcsec (~12 m) — the version MOLCA needs (Table 1 lists GUF
   at 12 m). This one is restricted to **scientific use**, which this project is.
   The 2.8 arcsec (~84 m) version is the non-commercial fallback and is *not* what
   the dataset table specifies.
2. **Area of interest**, in WGS84 decimal degrees — the SEA AOI bounding box:

   | | |
   |---|---|
   | West | 91.5 |
   | East | 141.5 |
   | South | -11.5 |
   | North | 29.5 |

   (matches `downloads/SEA/sea_aoi_bounding_box.geojson`)

DLR tiles the delivery itself in **5°×5° working units**, so the AOI box above is
what they need — there is no need to enumerate tile filenames in the request. For
scale expectation, that box spans an 11 × 9 = **99-tile** 5°×5° grid, though tiles
that are entirely ocean may not be delivered.

## Precedent in this project

Phase 1 (Amazon 2010) and Phase 2 were both obtained this way, by Politecnico di
Milano. The filled-in Phase-2 form (`..._ph2.pdf`) records the answers that were
accepted: **University/research institute**, use = **Scientific**, applications =
spatial reference / spatial analysis / input for further analyses / maps, field =
**Land use and land use change**. Reusing those answers for SEA is consistent.

Note the Phase-1/Phase-2 forms are filled in under Politecnico di Milano names and
addresses. **Do not resubmit them as-is** — the licence is granted to a named
licensee, so the SEA request needs its own form with the current requester's name,
institution, department and email.

## On delivery

- Product: binary GeoTIFF, LZW-compressed, 8-bit.
- **Values: 255 = built-up, 0 = non-built-up, NoData = 128.** Note the nodata is
  128, not 0 and not 255 — preprocessing must mask it explicitly, or nodata will be
  read as built-up-ish mid-range values.
- Reference year **2011** (imagery 2011–2012 for 93%, gap-filled with 2013/2014) —
  fills the 2010 epoch.
- Naming convention:
  `GUF[res_tenth_arcsec]_[producer]_[version]_[ul_lon]_[ul_lat]_[lr_lon]_[lr_lat]_[de_facto_res]`
  e.g. `GUF04_DLR_v01_w115_n60_w110_n55_OGR06`.
- Citation: *Global Urban Footprint (GUF); DLR 2016.* Scientific publications should
  additionally cite Esch et al. 2018 (RS 10, doi:10.3390/rs10060895), Esch et al.
  2017 (ISPRS JPRS 134, 30–42), and Esch et al. 2011 (IEEE TGRS 49(6), 1911–1925).

Once the data arrives, place it at
`downloads/Southeast_Asia/2010/GUF_2011/` and add a row to
`downloads/SEA/DOWNLOAD_MANIFEST.tsv`.
