# GUF — DLR Global Urban Footprint

| | |
|---|---|
| Producer | DLR |
| Resolution | 12 m (0.4 arcsec) |
| Map year | 2011 (→ 2010 epoch) |
| Epoch filled | 2010 |
| Delivery | 5°×5° GeoTIFF tiles, by email |

## Status

**Blocked — not scriptable, and nothing is on disk.** Waiting on DLR.

## Read this before trying to download

**Do not look for a download URL; there isn't one.** DLR's EOC Geoservice
publishes GUF only as WMS *view* layers (`GUF04_DLR_v1_Mosaic`,
`GUF28_DLR_v1_Mosaic`), which render map images and cannot return the source
rasters. This is why this folder has no links CSV while every other dataset
does — a process gap, not an oversight.

The rasters are released solely by emailing a signed licence agreement plus
order form.

## How to obtain it

1. Read `GUF_SEA_request.md` in this folder first — the AOI, resolution choice,
   precedent and delivery spec are already prepared. `GUF_SEA_request_email.md`
   is the drafted email; the licence PDF sits beside them.
2. **Write to `wsf@dlr.de`, not `guf@dlr.de`.** The GUF mailbox only bounces an
   auto-reply announcing that GUF has been superseded by WSF; it does not appear
   to reach a person.
3. State the AOI as **upper-left and bottom-right corners** in WGS84 decimal
   degrees, which is the form DLR asks for: **UL 91.5E 29.5N, BR 141.5E 11.5S**.
4. Ask for the **0.4 arcsec (12 m)** version. Two resolutions exist and the
   licence tier differs: 0.4 arcsec is granted for **scientific** use (which this
   project qualifies for), 2.8 arcsec (~84 m) for non-commercial use.
5. Fill in a **fresh** form. The Phase-1/Phase-2 PDFs in
   `downloads/CCI_HRLC_data_collection/GUF/` are filled under Politecnico di
   Milano names, and the licence is granted to a named licensee — they cannot be
   resubmitted as-is.

Someone has to actually send this. The epoch stays empty until DLR replies.

## Expect DLR to offer WSF instead — it is not a substitute

WSF covers 2015 and 2019 only, both of which this project already has or has
planned. **GUF is the sole built-up product covering the 2010 epoch** — every
other settlement layer misses it (GHS BU LDS 1990/2000/2014, GHS BU S1 2016,
GHS-BUILT-S 2018, WSF 2015/2019). GUF's value here is precisely that it is the
older product. The prepared email already makes this argument.

If DLR ultimately declines, **record 2010 built-up as a genuine coverage gap**,
not an outstanding download.

## On delivery

Tiles go to `downloads/Southeast_Asia/2010/GUF_2011/`, then add a manifest row.

**NoData is 128** (255 = built-up, 0 = non-built-up). Unusual — preprocessing
must mask 128 explicitly, or nodata survives as a mid-range value.

## Legend

`GUF_legend.csv`.
