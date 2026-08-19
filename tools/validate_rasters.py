"""
Validate rasters by actually decoding pixels, not just opening headers.

WHY THIS EXISTS
A truncated download produces a file that looks entirely healthy: the (Big)TIFF header
and IFD are intact, `rasterio.open()` succeeds, and the reported width/height/CRS are
correct. Only decoding the image data reveals the missing bytes. In the SEA collection
313 rasters were in this state across five datasets.

TWO LEVELS, AND WHY THE FAST ONE IS NOT ENOUGH
  --window (default) reads one small window. Fast, and catches badly truncated files.
      It is NOT conclusive: JRC_GFC2020_V3_S20_E110.tif was short by 159,806 bytes out
      of 185 MB and passed a 256x256 window read, because the window landed inside the
      intact head of the file.
  --full reads every block of band 1. Slow but conclusive for a local file.

THE STRONGEST CHECK IS NOT IN THIS SCRIPT
Comparing the file size to the server's Content-Length is what actually proves
completeness, and it is what caught S20_E110. Use it wherever the dataset has a
per-file URL. Beware that some collections (e.g. GLAD annual croplands) reuse the same
filename across years -- key the lookup on (year, basename), or you will compare a
2019 file against a 2024 size and get 24 phantom mismatches.

Usage:
    python tools/validate_rasters.py <dir> [<dir> ...] [--full]
"""

import sys
import glob
import os
import gc

import numpy as np
import rasterio


def validate_dir(tile_dir, full=False, expected_values=None):
    files = sorted(glob.glob(os.path.join(tile_dir, "*.tif")))
    if not files:
        print(f"  {os.path.basename(tile_dir):<40} no .tif files")
        return []

    bad, odd = [], []
    for f in files:
        try:
            with rasterio.open(f) as src:
                if full:
                    # Every block of band 1: bounded memory, complete coverage.
                    for _, win in src.block_windows(1):
                        src.read(1, window=win)
                else:
                    w = min(256, src.width)
                    h = min(256, src.height)
                    data = src.read(1, window=rasterio.windows.Window(0, 0, w, h))
                    if expected_values is not None:
                        extra = set(np.unique(data).tolist()) - set(expected_values)
                        if extra:
                            odd.append((os.path.basename(f), sorted(extra)))
        except Exception as exc:
            bad.append((os.path.basename(f), str(exc).split("\n")[0][:80]))
        gc.collect()

    flag = "  <== CORRUPT" if bad else ""
    print(f"  {os.path.basename(tile_dir):<40}{len(files):>5} tifs   bad={len(bad):>4}{flag}", flush=True)
    for name, err in bad[:8]:
        print(f"        {name}: {err}", flush=True)
    if len(bad) > 8:
        print(f"        ... and {len(bad) - 8} more", flush=True)
    for name, vals in odd[:5]:
        print(f"        {name}: unexpected values {vals}", flush=True)
    return bad


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        sys.exit(2)
    full = "--full" in sys.argv
    total_bad = 0
    for d in args:
        total_bad += len(validate_dir(d, full=full))
    print(f"\n{'FULL' if full else 'WINDOW'} scan complete: {total_bad} corrupt file(s)")
    sys.exit(1 if total_bad else 0)
