# GLC_FCS30D — Global Land Cover with Fine Classification System, 30 m

| | |
|---|---|
| Producer | CAS AIR |
| Resolution | 30 m |
| Map years | 1985–2022 (annual from 2000) |
| Epochs filled | all 8 (1990, 1995, 2000, 2005, 2010, 2015, 2019, 2024→2022) |
| Tiles | 71 per epoch (568 total) |
| Volume | ~43–59 GB per epoch |
| Source | Zenodo record 8239305, "GLC_FCS30D_19852022maps" |

## Status

**Done** — 71/71 tiles in every one of the 8 epochs.

## How to download

CSV is durable. From the repo root:

```bash
python3 downloader/downloader.py -f "downloads/SEA/GLC_FCS30D/GLC_FCS30D_Southeast_Asia_download_links.csv" -o downloads
```

This is by far the largest dataset in the collection (~390 GB total). Expect a
long run.

**Submit it as a batch job, not on the login node.** Login nodes here enforce a
600 s CPU-time ulimit that silently kills long CPU-bound extraction partway
through, leaving a folder that looks populated but is short. A minimal job:

```bash
#SBATCH --time=04:00:00 --account=iscrc_hsigfm --partition=boost_usr_prod
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=8 --mem=16G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
module load python/3.11.7 && source .venv/bin/activate
python downloader/downloader.py \
  -f "downloads/SEA/GLC_FCS30D/GLC_FCS30D_Southeast_Asia_download_links.csv" \
  -o "downloads"
```

The 48 CSV rows resolve to only 6 unique Zenodo band-zips, reused across 8 years;
`downloader.py`'s per-URL lock downloads each once rather than 8 times.

## Source layout

The source publishes **6 ten-degree longitude bands** (E90–E95 … E140–E145), and
**each zip contains all 8 epochs** — you are not downloading one archive per
year. The downloader unpacks and sorts them into the per-epoch folders.

## Why the leftover zips are bigger than the extracted tifs

In each epoch folder the retained `.zip` files total far more than the `.tif`
files beside them — e.g. `2000/GLC_FCS30D_2000` holds **9.1 GB of tifs but
49.6 GB of zips**. This is expected, and it is not a sign the extraction failed.

Each zip carries **all 8 epochs plus latitudes outside the SEA AOI** (86 entries,
~7.6 GB uncompressed for one band). The folder then keeps only the 71 tifs for
*its own* epoch and AOI, and the same 6 zips are downloaded into **every** epoch
folder — so one band's archive is stored 8 times over while each copy yields
only one epoch's worth of rasters.

**The zips are redundant once the tifs are extracted** and can be deleted to
reclaim the space. Also watch for `.zip.part` fragments (abandoned resumable
downloads) — those are pure waste; the completed `.zip` sits beside them.

## Legend

`GLC_FCS30_legend.csv` — fine classification system, multi-class.

## Related

[GWL_FCS30D](../GWL_FCS30D/) is the wetland-only binary companion from the same
CAS AIR source family.
