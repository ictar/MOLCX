"""Export JAXA FNF / FNF4 for the SEA AOI from Earth Engine, tile by tile.

Pipeline: OAuth credentials -> Earth Engine -> Google Drive -> local.

Why OAuth and not a service account: a service account has no Drive storage quota of its
own, so its export tasks compute fine and then FAIL at the upload stage (observed
2026-08-04: state=FAILED, progress 0.5, "Write Files to Destination" never completes,
nothing lands in Drive). OAuth writes into the signed-in user's real Drive quota instead.

Why not the batch downloader: its GEE path exports the whole AOI as ONE image and then
blocks in a polling loop until the task finishes. At 25 m the SEA AOI is ~40 Gpx per
epoch (~40 GB uncompressed), which is what stalled the Dynamic World exports. This script
splits the AOI into 5-degree tiles, submits all tasks without blocking, and skips tiles
with no data (ocean), so each task is small enough to actually complete.

Prerequisite: run `earthengine authenticate` once (already done for
xiaotan.polimi@gmail.com; credentials live in ~/.config/earthengine/credentials).

Usage:
    python export_fnf_gee.py submit      # start export tasks (non-blocking)
    python export_fnf_gee.py status      # show task states
    python export_fnf_gee.py fetch       # download finished tiles from Drive
"""
import json
import os
import sys
import time

import ee
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "..", ".."))

EE_PROJECT = "ee-xiaoo-01-503707"
EE_CREDS = os.path.expanduser("~/.config/earthengine/credentials")
# The earthengine CLI's own installed-app client, needed to refresh the stored token.
OAUTH_CLIENT_ID = ("517222506229-vsmmajv00ul0bs7p89v5m89qs8eb9359"
                   ".apps.googleusercontent.com")
OAUTH_CLIENT_SECRET = "RUP0RZ6e0pPhDzsqIJ7KlNd1"

AOI = (91.5, -11.5, 141.5, 29.5)       # W, S, E, N
TILE_DEG = 5
SCALE = 25
DRIVE_FOLDER = "MOLCAP_FNF_SEA"

# epoch -> (collection, map_year). GEE's FNF stops at 2017 and FNF4 at 2020, so the
# 2024 epoch uses FNF4 2020 as its proxy (no newer FNF exists anywhere right now:
# JAXA pulled the direct downloads pending a 2026 re-release).
EPOCHS = [
    (2005, "JAXA/ALOS/PALSAR/YEARLY/FNF",  2007),
    (2010, "JAXA/ALOS/PALSAR/YEARLY/FNF",  2010),
    (2015, "JAXA/ALOS/PALSAR/YEARLY/FNF",  2015),
    (2019, "JAXA/ALOS/PALSAR/YEARLY/FNF4", 2019),
    (2024, "JAXA/ALOS/PALSAR/YEARLY/FNF4", 2020),
]


def init():
    """Initialise Earth Engine and Drive from the same stored OAuth credentials."""
    ee.Initialize(project=EE_PROJECT)
    stored = json.load(open(EE_CREDS))
    creds = Credentials(
        None,
        refresh_token=stored["refresh_token"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=OAUTH_CLIENT_ID,
        client_secret=OAUTH_CLIENT_SECRET,
        scopes=stored["scopes"],
    )
    return build("drive", "v3", credentials=creds)


def tiles():
    """5-degree tiles clipped to the AOI, as (name, w, s, e, n)."""
    w0, s0, e0, n0 = AOI
    out = []
    lo = int(w0 // TILE_DEG) * TILE_DEG
    while lo < e0:
        la = int(s0 // TILE_DEG) * TILE_DEG
        while la < n0:
            w, s = max(lo, w0), max(la, s0)
            e, n = min(lo + TILE_DEG, e0), min(la + TILE_DEG, n0)
            if w < e and s < n:
                ns = "N" if la >= 0 else "S"
                out.append((f"{ns}{abs(la):02d}E{lo:03d}", w, s, e, n))
            la += TILE_DEG
        lo += TILE_DEG
    return out


def image_for(collection, map_year):
    """Mosaic of the collection for one year, as a single 'fnf' band."""
    return (ee.ImageCollection(collection)
            .filter(ee.Filter.calendarRange(map_year, map_year, "year"))
            .select("fnf")
            .mosaic())


def submit(only_epoch=None):
    init()
    submitted = skipped = 0
    for epoch, coll, map_year in EPOCHS:
        if only_epoch is not None and epoch != only_epoch:
            continue
        img = image_for(coll, map_year)
        name = "FNF4" if coll.endswith("FNF4") else "FNF"
        for tname, w, s, e, n in tiles():
            region = ee.Geometry.Rectangle([w, s, e, n], proj="EPSG:4326", geodesic=False)

            # Skip ocean-only tiles: a cheap coarse count before committing a task.
            count = img.reduceRegion(ee.Reducer.count(), region,
                                     scale=2000, maxPixels=1e9).get("fnf").getInfo()
            if not count:
                skipped += 1
                continue

            prefix = f"{name}_{map_year}_{tname}"
            task = ee.batch.Export.image.toDrive(
                image=img.clip(region).unmask(0).toUint8(),
                description=prefix[:100],
                fileNamePrefix=prefix,
                folder=DRIVE_FOLDER,
                region=region,
                scale=SCALE,
                crs="EPSG:4326",
                maxPixels=1e13,
                fileFormat="GeoTIFF",
            )
            task.start()
            submitted += 1
            print(f"  submitted {prefix}")
    print(f"submitted {submitted} tasks, skipped {skipped} empty tiles")


def status():
    init()
    from collections import Counter
    c = Counter()
    rows = []
    for t in ee.data.listOperations():
        md = t.get("metadata", {})
        desc = md.get("description", "")
        if not desc.startswith(("FNF_", "FNF4_")):
            continue
        st = md.get("state", "?")
        c[st] += 1
        if st in ("FAILED", "CANCELLED"):
            rows.append((desc, st, md.get("error", {}).get("message", "")[:80]))
    print("task states:", dict(c))
    for r in rows[:10]:
        print("  ", r)


def fetch():
    drive = init()
    dest_root = os.path.join(REPO, "downloads", "Southeast_Asia")
    q = f"mimeType!='application/vnd.google-apps.folder' and trashed=false"
    page = None
    got = 0
    while True:
        r = drive.files().list(q=q, fields="nextPageToken,files(id,name,size)",
                               pageSize=200, pageToken=page).execute()
        for f in r.get("files", []):
            if not f["name"].startswith(("FNF_", "FNF4_")):
                continue
            # FNF4_2019_N05E100...tif -> epoch folder from the EPOCHS table
            parts = f["name"].split("_")
            map_year = int(parts[1])
            epoch = next(ep for ep, _, my in EPOCHS if my == map_year)
            name = parts[0]
            d = os.path.join(dest_root, str(epoch), f"{name}_{map_year}")
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, f["name"])
            if os.path.exists(p) and os.path.getsize(p) == int(f.get("size", 0)):
                continue
            with open(p, "wb") as fh:
                dl = MediaIoBaseDownload(fh, drive.files().get_media(fileId=f["id"]))
                done = False
                while not done:
                    _, done = dl.next_chunk()
            got += 1
            print(f"  fetched {f['name']}")
        page = r.get("nextPageToken")
        if not page:
            break
    print(f"fetched {got} files")


def clear_drive():
    """Delete exported FNF tiles from Drive (run after fetch, to free quota)."""
    drive = init()
    n = 0
    page = None
    while True:
        r = drive.files().list(q="trashed=false", fields="nextPageToken,files(id,name)",
                               pageSize=200, pageToken=page).execute()
        for f in r.get("files", []):
            if f["name"].startswith(("FNF_", "FNF4_")):
                drive.files().delete(fileId=f["id"]).execute()
                n += 1
        page = r.get("nextPageToken")
        if not page:
            break
    print(f"deleted {n} files from Drive")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    arg = int(sys.argv[2]) if len(sys.argv) > 2 else None
    if cmd == "submit":
        submit(arg)
    elif cmd == "clear":
        clear_drive()
    else:
        {"status": status, "fetch": fetch}[cmd]()
