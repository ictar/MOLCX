# MOLCA Southeast Asia — download workspace

> **Repo layout.** `downloads/SEA/` (this folder) is committed to git — the link CSVs,
> legends, per-dataset READMEs and helper scripts, so anyone cloning can re-download the
> collection. Its siblings are **symlinks to the work filesystem and are gitignored**:
> `Southeast_Asia/` (148 GB of rasters), `PH_Adm0_Country.shp/` (199 MB) and
> `CCI_HRLC_data_collection/`. Credentials that live in this folder (`*/.env`,
> `*/credentials_account*`) are gitignored too; see `.env.example` at the repo root.
> Paths are unchanged from before, so every config and script keeps working.



One folder per dataset. Each folder holds its own `README.md` with the exact
steps to download it, plus the links CSV, the legend, and any generator script
it needs. **Nothing in this folder is data** — rasters go to the data tree.

- **What each dataset is** (version, gaps, class values, known quirks) →
  [`MOLCA_SEA_datasets.md`](MOLCA_SEA_datasets.md)
- **How to download one** → that dataset's own `README.md`, listed below.


## Where this folder lives

There is **one copy**, in the repo at `MOLCX/downloads/SEA/`. The work filesystem points
at it:

    /leonardo_work/.../MOLCA/Southeast_Asia/SEA  ->  MOLCX/downloads/SEA   (symlink)

So both paths reach the same files and nothing needs syncing. The reverse holds for the
data: `MOLCX/downloads/Southeast_Asia`, `PH_Adm0_Country.shp` and
`CCI_HRLC_data_collection` are symlinks *into* the work filesystem, and are gitignored —
the rasters are 148 GB and never enter git.

Net effect: **docs and download recipes are versioned, data is not**, and every path that
existed before still resolves.

## Folder rule

**Everything needed to download a dataset lives in that dataset's folder** — its links
CSV, legend, `.env` (plus a committed `.env.example`), any GEE credential files, and any
script that only serves it. Nothing dataset-specific sits at this level.

**Sibling links.** `downloads/` also carries `ESA_CCI_HRLC_Phase2` -> the results tree
on the work filesystem, so the generated products are reachable from the repo without
leaving it:

    downloads/ESA_CCI_HRLC_Phase2/Historic_products_processing/MOLCA/Southeast_Asia_<epoch>_UTM/Tiffs
    downloads/ESA_CCI_HRLC_Phase2/Historic_products_processing/MOLCOPA/Southeast_Asia_<epoch>_UTM/Tiffs
    downloads/ESA_CCI_HRLC_Phase2/Static_products_processing/MOLCA/Philippines_2019_UTM/Tiffs

It is gitignored (86 GB), as are the other data symlinks.

**This level holds only what spans the whole collection:**

| | |
|---|---|
| `MOLCA_SEA_datasets.md` | Tables 1–4: provenance, availability, download status, generation runs |
| `README.md` | This index and the two shared auth mechanisms |
| `DOWNLOAD_MANIFEST.tsv` | Expected file count per dataset-epoch |
| `sea_aoi_bounding_box.geojson` | The AOI every links CSV was generated against |
| `run_locally_ee_oauth_setup.py` | GEE OAuth setup, shared by Dynamic World and FNF |

Generic tooling that is not SEA-specific lives in the repo's `tools/` instead —
`validate_rasters.py`, `parallel_fetch.sh`, `refetch_corrupt.sh`.


## AOI

Bounding box: **lon 91.5–141.5°E, lat −11.5–29.5°N**. Every links CSV in this
tree is built against it; the polygon is in
[`sea_aoi_bounding_box.geojson`](sea_aoi_bounding_box.geojson).

In a links CSV, GEE-type rows need the nested-bracket form `[[[...]]]`, while
`URL_UNARCHIVE` rows need the **flat** `[[...]]` form — the flat form is what
`_bboxstr2coordrange` expects, and giving it a nested one crashes it with a
`float()`-on-list error.

## Running a download

From the repo root:

```bash
python3 downloader/downloader.py -f "<csv path>" -o downloads
```

`-f` takes one CSV; `-d <dir>` takes every CSV in a directory (use exactly one
of the two). Output lands in:

```
downloads/Southeast_Asia/<epoch>/<DATASET>_<source_year>/
```

The parent folder is the **project epoch**, the folder name keeps the
**product's own year** — so `2019/WorldCover_2020` is the 2020 map filling the
2019 epoch. Expected tif counts per folder are in
[`DOWNLOAD_MANIFEST.tsv`](DOWNLOAD_MANIFEST.tsv).

Useful environment variables: `MOLCAP_MAX_WORKERS` (default 5) caps parallel
rows — raise it for GEE exports, lower it for hosts that drop connections.

**Run on the login node**, not a compute node: several hosts
(`eodata.dataspace.copernicus.eu`, Azure Blob, JRC) are unreachable from
compute nodes.

## Datasets

| Dataset | Epochs | Status |
|---|---|---|
| [Dynamic World](Dynamic%20World/) | 2019, 2024 | Done |
| [FNF](FNF/) | 2005, 2010, 2015, 2019, 2024 | Done |
| [FROM-GLC10](FROM-GLC10/) | 2019 | Done |
| [FROM-GLC30](FROM-GLC30/) | 2010, 2015 | Done |
| [GFC](GFC/) | 2019 | Done |
| [GHS-BUILT-S R2023A](GHS-BUILT-S%20R2023A/) | 2019 | Done |
| [GHS BU LDS](GHS%20BU%20LDS/) | 1990, 2000, 2015 | Done |
| [GHS BU S1](GHS%20BU%20S1/) | 2019 | Done |
| [GL30](GL30/) | 2000, 2010, 2019, 2024 | Done |
| [GLAD](GLAD/) | 2015, 2019, 2024 | Done |
| [GLC_FCS30D](GLC_FCS30D/) | all 8 | Done |
| [GSW Yearly History](GSW%20Yearly%20History/) | all 8 | Done |
| [GUF](GUF/) | 2010 | **Blocked** — email-only release |
| [GWL_FCS30D](GWL_FCS30D/) | 2000–2024 | Done |
| [HRLULC](HRLULC/) | 2024 | Done |
| [LCM-10](LCM-10/) | 2019 | Done |
| [LULC Annual v2](LULC%20Annual%20v2/) | 2019, 2024 | Done |
| [Tree canopy cover](Tree%20canopy%20cover/) | 2000 | Done |
| [WorldCereal](WorldCereal/) | 2019 | Done |
| [WorldCover](WorldCover/) | 2019, 2024 | Done |
| [WSF](WSF/) | 2015, 2019 | Done |

---

## Shared mechanism A — GEE OAuth

Needed by **Dynamic World** and **FNF**. One-time setup, and it must be done on
a machine with a browser (not the CINECA login node).

1. Locally: `pip install earthengine-api`, then run
   [`run_locally_ee_oauth_setup.py`](run_locally_ee_oauth_setup.py). Log into a
   real Google account when the browser opens.
2. It writes `~/.config/earthengine/credentials` and prints the account's Drive
   quota as a sanity check — it should be nonzero.
3. Copy that file to the CINECA login node at the same path.
4. Run the downloader with `-k ""` (or omit `-k`) — `GEEDownloader` in
   `downloader/basic_downloader.py` auto-detects OAuth mode.

**The service-account key has been deleted (2026-08-21).** `legend-harmonization-bef585567274.json`
(client `gee-downloader@legend-harmonization.iam.gserviceaccount.com`, key id
`bef5855672740694a1e2ead9306f7c50fea0520e`) was removed from the data tree — it was
referenced by nothing and could not have worked for exports anyway. **Revoke that key in
the GCP console** if it has not been revoked already: deleting the file does not
invalidate it, and it sat at mode 644 for a period, so a copy may exist elsewhere.
Console → IAM & Admin → Service Accounts → that account → Keys.

**A service account will not work.** It has no Drive storage quota of its own,
so exports have nowhere to land. This is why OAuth against a real user account
is the only supported path here.

**Set the GCP project.** `ee.Initialize()` 403s without an explicitly
registered project. `GEE_OAUTH_PROJECT` in `downloader/basic_downloader.py`
defaults to `ee-xiaoo-01`; override it with `MOLCAP_GEE_OAUTH_PROJECT`. If a run
403s on project registration, register the project at
`console.cloud.google.com/earth-engine/configuration?project=<name>`.

**Two different ceilings — tell them apart before reacting:**

| Symptom | Cause | Fix |
|---|---|---|
| Project's Quotas page shows 100% used, `Adjustable: No` | **EECU-seconds/month**, which is **per project** (3.6M/month, resets the 1st, PT) | Switch `MOLCAP_GEE_OAUTH_PROJECT` to a fresh project — even under the same account |
| Tasks sit in `READY` (`start_timestamp_ms: 0`) while quota is barely touched | **Concurrent-task limit**, which is **per Google account** | Only a different Google account helps; more projects under the same account will not |

**Running under a second Google account.** `ee.oauth`'s credentials path is
hardcoded, so only one token can sit there at a time:

1. Locally, run `python run_locally_ee_oauth_setup.py --label account2`, logging
   into the *other* Google account. This writes both `credentials` and a sibling
   `credentials_account2`.
2. Copy **both** to CINECA's `~/.config/earthengine/`.
3. Run with `MOLCAP_GEE_CREDENTIALS_FILE=~/.config/earthengine/credentials_account2`
   — `GEEDownloader.init_google_service()` copies it over the real path before
   each `ee.Initialize()`.
4. Set `MOLCAP_GEE_OAUTH_PROJECT` to a project belonging to **that** account. A
   project from account A with account B's token returns `USER_PROJECT_DENIED`.

Refresh tokens keep working indefinitely unless revoked from the Google
account's security settings.

---

## Shared mechanism B — `downloadResource` link generation

Needed by **FROM-GLC10** and both **FROM-GLC30** vintages. All three are served
from `data-starcloud.pcl.ac.cn` behind signed Huawei OBS URLs, so links must be
minted fresh rather than stored.

1. **Capture auth** (one-time, lasts ~7 days). Open the product's map page, log
   in, open DevTools (F12) → Network (Fetch/XHR), click any tile's download
   button once, find the request to `starcloud/api/file/downloadResource` →
   right-click → **Copy → Copy as cURL (bash)**. The "(bash)" variant
   specifically — the plain one is not it.
2. **Convert to a headers dict.** Paste that curl into
   [curlconverter.com](https://curlconverter.com/) and copy its `headers = {...}`
   output. Paste it into the dataset's `FROM_GLC_Headers.md`, replacing what is
   there. A raw curl command pasted directly does not work.
3. **Uncomment the Cookie line.** curlconverter comments it out by default
   (`# 'Cookie': 'JSESSIONID=...'`); remove the leading `# `. Auth fails without
   it — `generate_sea_links.py` will refuse to run and say so if you forget.
4. Run that dataset's `generate_sea_links.py`. It reads `FROM_GLC_Headers.md`
   directly, so the script itself never needs editing.
5. **Run the downloader immediately** — the minted URLs expire ~1 hour after
   generation.

To check whether a captured JWT is still valid, decode its middle segment:
`base64.urlsafe_b64decode(token.split('.')[1] + '==')` → JSON with an `exp`
field.

**Expected warning, not an error:** `[WARN] HEAD request failed ... falling back
to URL basename`. A HEAD against these signed URLs 403s with
`SignatureDoesNotMatch` because OBS binds the HTTP method into the signature.
`URLDownloader.get_filename_from_resp` already catches this.
