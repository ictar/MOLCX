"""Fetch only the Southeast Asia AEZ tiles out of the 15.5 GB global WorldCereal zip.

Zenodo serves HTTP Range requests, and the archive stores one independently-deflated
entry per AEZ, so each SEA tile can be pulled without downloading the rest. That turns a
15.5 GB download + global extraction into ~2.8 GB transferred / ~4 GB on disk.

Usage:  python fetch_sea_aez.py [-o OUTDIR]
Resumable: already-complete .tif files are skipped on re-run.
"""
import argparse
import json
import os
import struct
import sys
import zlib

import requests

URL = ("https://zenodo.org/api/records/7875105/files/"
       "WorldCereal_2021_tc-annual_temporarycrops_classification.zip/content")

# AEZ ids whose polygon intersects the SEA AOI (lon 91.5-141.5E, lat -11.5-29.5N),
# derived from WorldCereal_AEZ.geojson (16 of 106).
SEA_AEZ = {5012, 8023, 8052, 12046, 18084, 18085, 25100, 25144, 25147,
           26101, 26178, 27105, 28108, 49182, 49184, 49186}

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(SCRIPT_DIR, "..", "..", "Southeast_Asia", "2019",
                           "WorldCereal_temporarycrops_2021")


def _get_range(session, start, end, retries=5):
    """GET bytes [start, end] with retries; Zenodo drops connections often."""
    for attempt in range(retries):
        try:
            r = session.get(URL, headers={"Range": f"bytes={start}-{end}"}, timeout=300)
            r.raise_for_status()
            return r.content
        except Exception as exc:  # noqa: BLE001 - retry anything transient
            if attempt == retries - 1:
                raise
            print(f"    retry {attempt + 1}/{retries - 1} after {type(exc).__name__}")


def read_central_directory(session):
    """Return [(name, compressed_size, uncompressed_size, local_header_offset)]."""
    size = int(session.head(URL, allow_redirects=True, timeout=60).headers["content-length"])
    tail = _get_range(session, size - 66000, size - 1)
    i = tail.rfind(b"PK\x06\x06")            # zip64 end-of-central-directory
    cd_size, cd_off = struct.unpack("<QQ", tail[i + 40:i + 56])
    cd = _get_range(session, cd_off, cd_off + cd_size - 1)

    entries, p = [], 0
    while p < len(cd) and cd[p:p + 4] == b"PK\x01\x02":
        csz, usz = struct.unpack("<II", cd[p + 20:p + 28])
        nl, el, cl = struct.unpack("<HHH", cd[p + 28:p + 34])
        lho = struct.unpack("<I", cd[p + 42:p + 46])[0]
        name = cd[p + 46:p + 46 + nl].decode()
        extra = cd[p + 46 + nl:p + 46 + nl + el]

        # Values >4 GB live in the zip64 extra field, in this order.
        vals, q = [], 0
        while q < len(extra):
            hid, hsz = struct.unpack("<HH", extra[q:q + 4])
            if hid == 1:
                vals = list(struct.unpack("<" + "Q" * (hsz // 8),
                                          extra[q + 4:q + 4 + (hsz // 8) * 8]))
            q += 4 + hsz
        vi = 0
        if usz == 0xFFFFFFFF:
            usz = vals[vi]; vi += 1
        if csz == 0xFFFFFFFF:
            csz = vals[vi]; vi += 1
        if lho == 0xFFFFFFFF:
            lho = vals[vi]

        entries.append((name, csz, usz, lho))
        p += 46 + nl + el + cl
    return entries


def fetch_entry(session, name, csz, usz, lho, out_dir):
    """Range-fetch one zip entry and inflate it to out_dir."""
    base = os.path.basename(name)
    dest = os.path.join(out_dir, base)
    if os.path.exists(dest) and os.path.getsize(dest) == usz:
        print(f"  skip (complete): {base}")
        return

    # The local file header repeats the name/extra with its own lengths, so read it
    # first to learn where the compressed payload actually starts.
    lfh = _get_range(session, lho, lho + 29)
    nl, el = struct.unpack("<HH", lfh[26:30])
    data_start = lho + 30 + nl + el

    print(f"  fetching {base} ({csz / 1e6:.0f} MB compressed)")
    blob = _get_range(session, data_start, data_start + csz - 1)

    tmp = dest + ".part"
    with open(tmp, "wb") as fh:
        fh.write(zlib.decompress(blob, -zlib.MAX_WBITS))
    got = os.path.getsize(tmp)
    if got != usz:
        os.remove(tmp)
        raise ValueError(f"{base}: inflated {got} bytes, expected {usz}")
    os.replace(tmp, dest)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", default=DEFAULT_OUT)
    args = ap.parse_args()
    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)

    session = requests.Session()
    print("reading central directory...")
    entries = read_central_directory(session)

    selected = [e for e in entries
                if int(os.path.basename(e[0]).split("_")[0]) in SEA_AEZ]
    if len(selected) != len(SEA_AEZ):
        found = {int(os.path.basename(e[0]).split("_")[0]) for e in selected}
        sys.exit(f"expected {len(SEA_AEZ)} AEZs, matched {len(selected)}; "
                 f"missing {sorted(SEA_AEZ - found)}")

    total = sum(e[1] for e in selected)
    print(f"{len(selected)} SEA AEZs, {total / 1e9:.2f} GB compressed "
          f"(vs {sum(e[1] for e in entries) / 1e9:.2f} GB for the full archive)")

    for name, csz, usz, lho in sorted(selected, key=lambda e: e[1]):
        fetch_entry(session, name, csz, usz, lho, out_dir)

    print(f"done -> {out_dir}")


if __name__ == "__main__":
    main()
