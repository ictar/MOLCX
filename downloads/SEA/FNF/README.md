# FNF — JAXA ALOS/PALSAR Forest / Non-Forest

| | |
|---|---|
| Producer | JAXA-EORC |
| Resolution | 25 m |
| Map years | 2007, 2010, 2015, 2019 |
| Epochs filled | 2005, 2010, 2015, 2019 |
| Source | GEE — `JAXA/ALOS/PALSAR/YEARLY/FNF`, and **`FNF4`** for 2019 |
| Tiles | 5°×5°, land-filtered — count differs per epoch |

## Status

**Done — all 4 in-scope epochs.** Fetched from Drive 2026-08-19.

| Epoch | Folder | Tiles |
|---|---|---|
| 2005 | `2005/FNF_2007` | 94 |
| 2010 | `2010/FNF_2010` | 97 |
| 2015 | `2015/FNF_2015` | 87 |
| 2019 | `2019/FNF4_2019` | 82 |

**The per-epoch counts legitimately differ** — ocean-only tiles are skipped at
export time (`reduceRegion` count check before submitting each task), so the
number of land tiles varies with the year's actual coverage. Do not "fix" 82 up
to 97.

### 2024 is out of scope — do not re-export it

`export_fnf_gee.py`'s `EPOCHS` table still contains a `(2024, FNF4, 2020)` row,
and running `submit` with no argument **will export it again**. Table 2 does not
claim FNF for 2024, so that output is unwanted: an 81-tile `2024/FNF4_2020`
folder was exported, fetched, and then **deleted on 2026-08-19** for this reason.

The gap is real rather than a sourcing failure — GEE's FNF4 stops at **2020**, so
a 2024 epoch could only ever be filled by a four-year-old map. Pass an explicit
epoch (`submit 2015`) rather than re-running the whole table.

## How to download

**Not a `downloader.py` dataset.** The batch downloader exports the whole AOI as
one image and blocks until it finishes — at 25 m that is ~40 Gpx per epoch, the
same shape that stalled Dynamic World. `export_fnf_gee.py` in this folder is the
real tool: it splits the AOI into 5° tiles, submits all tasks non-blocking, and
skips ocean.

The pipeline is **Earth Engine → Google Drive → local**, in three steps:

```bash
python3 downloads/SEA/FNF/export_fnf_gee.py submit    # start exports (non-blocking)
python3 downloads/SEA/FNF/export_fnf_gee.py status    # watch task states
python3 downloads/SEA/FNF/export_fnf_gee.py fetch     # pull finished tiles down
```

`submit` takes an optional epoch argument (`submit 2015`) to do one at a time.

**`fetch` is safe to re-run** — it skips any file already on disk at matching
size, so an interrupted fetch just resumes. It is also slow (359 files ≈ 20+
min); run it detached rather than under a short timeout.

Once the local copies are verified, `export_fnf_gee.py clear` deletes the
exported tiles from Drive to free quota. Only run it after checking the rasters
open.

## Credentials — must be `credentials_account2`

The script is hardcoded to GCP project **`ee-xiaoo-01-503707`**, which only
works with the **`credentials_account2`** token (xiaotan.polimi@gmail.com). Any
other account gives a confusing IAM-looking error:

> Caller does not have required permission to use project ee-xiaoo-01-503707

The credential JSONs store only `refresh_token`/`scopes` — **no project field** —
so you cannot tell which account a file belongs to by reading it. Before running:

```bash
cp ~/.config/earthengine/credentials_account2 ~/.config/earthengine/credentials
```

A service account will not work here: it has no Drive storage quota of its own,
so tasks compute fine and then fail at the upload stage with nothing landing in
Drive.

## Things that look like bugs but aren't

- **Check Drive before re-exporting.** Exports can sit in Drive fetched-but-not-
  downloaded, so an epoch that looks "not started" locally may already be done
  upstream. In August 2026, 359 tiles across four epochs were waiting in Drive
  while three epochs showed as empty on disk — the export had succeeded months
  earlier and only the fetch step was missing. Run `status` and list Drive first.
- **`FNF_Southeast_Asia_download_links.csv` is not the download path.** It holds
  5 whole-bbox rows, one per epoch, left over from an attempt to use the batch
  downloader. It is kept only for the epoch → source-year mapping in its `year` /
  `map_year` columns (2005→2007, 2010, 2015, 2019, 2024→2020).
- **The collection ID changes between epochs** — `FNF` for the early years,
  `FNF4` for 2019/2024. The folder name reflects this (`FNF_2007` vs `FNF4_2019`).
- **The 2024 epoch uses FNF4 2020**, not a 2024 map. No newer FNF exists: GEE's
  FNF stops at 2017 and FNF4 at 2020, and JAXA pulled the direct downloads
  pending a 2026 re-release.

## Legend

`FNF_legend.csv` — confirmed against the rasters. Values are 0 (no data / ocean,
from `unmask(0)` at export), 1 (dense forest, >90% crown cover), 2 (non-dense
forest, 10–90%), 3 (non-forest), and 4 (water) in the FNF4 epochs.

A second file, `FNF_legend_2class.csv`, used to sit here describing a
**collapsed** scheme (1=forest, 2=non-forest, 3=water). It did **not** match
these rasters — applying it would have mislabelled non-dense forest as
non-forest and non-forest as water — so it was **deleted on 2026-08-19**. If a
2-class product is ever needed, derive it from the 4-class values (1+2 → forest)
rather than reintroducing a legend that silently disagrees with the data.
