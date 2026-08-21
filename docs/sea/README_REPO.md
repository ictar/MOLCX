# SEA data collection — repo copy

Everything needed to **re-download the Southeast Asia input datasets**, versioned here
because the working copy lives at `downloads/SEA/`, a **symlink to the work filesystem**
that git cannot see inside.

## What is here

| | |
|---|---|
| `<Dataset>/*_download_links.csv` | **The actionable part** — every source URL for the SEA AOI, ready to feed to the downloader |
| `<Dataset>/README.md` | What the dataset is, how to download it, and the gotchas that would otherwise cost repeated failed attempts |
| `<Dataset>/*_legend.csv` / `.xlsx` | Class codes, needed to interpret or reclassify the rasters |
| `<Dataset>/*.py`, `*.sh` | Link generators, resumable fetchers, repair scripts |
| `MOLCA_SEA_datasets.md` | Tables 1–4: provenance, temporal availability, download status, and every map-generation run with its findings |
| `README.md` | Index, plus the two shared auth mechanisms (GEE OAuth, `downloadResource` link minting) |
| `DOWNLOAD_MANIFEST.tsv` | Expected file count per dataset-epoch — check a download against this |

## Downloading a dataset

Most are a single command from the repo root:

```sh
python3 downloader/downloader.py -f "docs/sea/<Dataset>/<name>_download_links.csv" -o downloads
```

Read that dataset's `README.md` first — several have constraints that will waste hours
otherwise. The recurring ones:

- **GLC_FCS30D** must be a batch job, not the login node: a 600 s CPU-time ulimit
  silently kills long extractions partway through.
- **LULC Annual v2** is the opposite — login node only, Azure Blob is blocked from
  compute nodes.
- **Dynamic World** and **FNF** need GEE OAuth. A service account will *not* work; it has
  no Drive quota, so exports have nowhere to land.
- **GUF** is email-only. The filled order form is in `GUF/`.
- **LCM-10** has 51 objects with `aws-chunked` framing baked in upstream; re-downloading
  does not help. `repair_aws_chunked.py` strips it.

## Verify what you downloaded

File counts alone are not enough — a truncated download keeps a valid TIFF header, opens
cleanly, and only fails on a pixel read. 314 rasters in this collection were in exactly
that state.

```sh
python tools/validate_rasters.py <tile_dir>          # window read, fast
python tools/validate_rasters.py <tile_dir> --full   # every block, conclusive
```

Stronger still, where a per-file URL exists: compare the file size to the server's
`Content-Length`. That is what caught a raster short by 159 KB of 185 MB that pixel reads
had passed.

## Credentials

None are in this repo. They live in `~/.config/molcx/env` (mode 600); see `.env.example`
at the repo root for the variable names.

## Not included

- The rasters themselves (146 GB) and `downloads/Southeast_Asia/`
- `FROM-GLC30/WRS2_*` shapefiles (35 MB of re-downloadable USGS reference data)

## Keeping the two copies in sync

`downloads/SEA/` is the working copy beside the data; `docs/sea/` is the versioned one.
After adding a dataset, regenerating a links CSV, or editing either side:

```sh
./tools/sync_sea_docs.sh            # dry run -- shows what would change
./tools/sync_sea_docs.sh --apply    # work tree -> repo
./tools/sync_sea_docs.sh --check    # exit 1 if out of sync
git add docs/sea && git commit
```

It never copies credentials, rasters or archives, and it uses `rsync -u` so a file you
edited directly in `docs/sea/` is not clobbered by an older copy in the work tree. If you
genuinely want the work-tree version to win for one file, copy it by hand.

`--check` is suitable for a pre-commit hook if you want the two kept honest
automatically.
