'''
One-command GL30 tile downloader for the Southeast Asia kit.

For each tile it mints a download link and immediately fetches it, one tile at a
time. That ordering is the whole point: the portal's `create` endpoint builds a
single-use package whose uuid dies within minutes, so the old two-phase design
(resolve all ~67 links first, download afterwards) always ended up downloading
expired links -- which the portal answers with an HTML login page, landing on
disk as an "empty" .zip. Nothing is pre-fetched here, so nothing can go stale.

The tile list comes from the local GlobeLand30_*.geojson grids, so no CSV and no
Download_GL30.py run is needed. Requires `requests`, `geopandas`, `shapely`.

MUST run inside China: cloudcenter.tianditu.gov.cn blocks non-China IPs (418).
Both endpoints need the Cookie from GL30_Headers.md.

The portal shows a slider CAPTCHA after a handful of downloads. This script does
not attempt to solve it -- it detects the block, stops cleanly without writing
junk, and tells the user to clear it in a browser and re-run. Finished tiles are
skipped via marker files, so re-running always makes progress.

Usage (from inside this GL30 folder):
    python download_tiles.py                 # 2025, all 67 SEA tiles
    python download_tiles.py 2025 --limit 2  # quick test: just 2 tiles
    python download_tiles.py 2020 2025       # several years

Each tile is saved under:   <out>/<region>/<year>/GL30_<year>/<name>.tif
'''
import ast
import os
import re
import sys
import time
import random
import argparse
import zipfile

import requests

# Anchor paths to THIS script's folder so it works regardless of the current
# working directory (VSCode's Run button runs from the workspace root).
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
HEADERS_FILE = os.path.join(SCRIPT_DIR, "GL30_Headers.md")

# tuneable via environment, same names as the main project downloader
CHUNK_SIZE = int(os.environ.get("MOLCAP_DOWNLOAD_CHUNK_SIZE", 8192))
# The portal builds each archive asynchronously after `create` hands back a
# uuid, so fetching instantly returns 0 bytes. Wait before downloading, and
# retry the whole create+download cycle (with a longer wait) if it comes back
# empty. Both tuneable if the portal turns out to be slower/faster.
PACKAGE_WAIT = int(os.environ.get("GL30_PACKAGE_WAIT", 20))
CREATE_ATTEMPTS = int(os.environ.get("GL30_CREATE_ATTEMPTS", 3))
# The portal throttles after a few downloads and answers with the login page,
# but lets you back in after a short wait -- no slider needed. Probe early and
# often: a too-early probe just prints "still blocked" and costs one request,
# so short steps first, with longer ones only as a fallback. Total ~20 min
# before we conclude the cookie is actually dead.
COOLDOWNS = [int(s) for s in
             os.environ.get("GL30_COOLDOWNS", "60,60,120,180,300,600").split(",")]
DOWNLOAD_MAX_RETRIES = int(os.environ.get("MOLCAP_DOWNLOAD_MAX_RETRIES", 8))
DOWNLOAD_TIMEOUT = int(os.environ.get("MOLCAP_DOWNLOAD_TIMEOUT", 60))


def load_auth_headers(headers_file=HEADERS_FILE):
    """Parse the `headers = {...}` Python dict pasted into GL30_Headers.md
    (curlconverter.com's "Copy as cURL (bash)" -> python-requests output).
    The Cookie key, if present, must be uncommented -- requests reads it
    straight out of the headers dict, no separate cookies= param needed."""
    with open(headers_file, encoding="utf-8") as f:
        text = f.read()
    match = re.search(r"headers\s*=\s*(\{.*?\n\})", text, re.DOTALL)
    if not match:
        raise ValueError(f"No 'headers = {{...}}' dict found in {headers_file}")
    dict_text = re.sub(r"#.*", "", match.group(1))  # strip comment lines (e.g. a commented-out Cookie)
    return ast.literal_eval(dict_text)


def make_sure_dir(path):
    if not os.path.exists(path):
        os.makedirs(path)


# SEA AOI (matches Dynamic World). Same numbers as Download_GL30.py.
SEA_AOI = {"min_lat": -11.5, "max_lat": 29.5, "min_lon": 91.5, "max_lon": 141.5}
TILE_GRIDS = {
    2000: 'GlobeLand30_2000.f6ce8be0.geojson',
    2010: 'GlobeLand30_2010.805764b3.geojson',
    2020: 'GlobeLand30_2020.9cb53755.geojson',
    2025: 'GlobeLand30_2020.9cb53755.geojson',  # 2025 reuses the 2020 grid
}


def tile_names_for_year(year):
    """Tile names covering the SEA AOI, straight from the local geojson grid.

    No network involved -- this is why the whole pipeline can be one command:
    there is nothing to pre-fetch, so each tile's download link can be minted
    seconds before it is used.
    """
    import geopandas as gpd
    from shapely.geometry import box

    grid = os.path.join(SCRIPT_DIR, TILE_GRIDS[int(year)])
    if not os.path.exists(grid):
        raise FileNotFoundError(f"missing tile grid: {grid}")
    gdf = gpd.read_file(grid).to_crs(epsg=4326)
    bbox = box(SEA_AOI['min_lon'], SEA_AOI['min_lat'],
               SEA_AOI['max_lon'], SEA_AOI['max_lat'])
    return sorted(gdf[gdf.intersects(bbox)]['mapSheetName'].tolist())


class SessionExpired(Exception):
    """The portal stopped honouring our session (login page / CAPTCHA gate)."""


def looks_like_login_page(blob):
    """True if a response body is the Tianditu login/CAPTCHA page, not real data.

    The portal answers an unauthenticated or CAPTCHA-gated request with HTTP 200
    and an HTML login page, so status codes alone can't be trusted -- that page
    is what silently landed on disk as 'empty' .zip files.
    """
    if isinstance(blob, bytes):
        blob = blob[:2000].decode('utf-8', 'ignore')
    low = blob[:2000].lower()
    return ('<!doctype html' in low or '<html' in low
            # '登录' = "log in": matched against the portal's own HTML, not UI text
            or '登录' in blob[:2000] or 'captcha' in low)


def tile_api_name(year, name):
    """Mirror of Download_GL30.tile_api_name -- 2025 needs a suffixed name."""
    return f"{name}_2025LC030" if int(year) == 2025 else name


def create_fresh_uuid(year, name, headers):
    """Ask the portal for a NEW download package for this tile, return its uuid.

    This must happen immediately before downloading. The create endpoint builds a
    one-shot package per call and hands back a uuid that goes stale within
    minutes, which is why generating all ~67 uuids up front (Download_GL30.py)
    and only then downloading produced login pages instead of zips.
    """
    params = {'year': int(year), 'name': tile_api_name(year, name)}
    resp = requests.get(
        'https://cloudcenter.tianditu.gov.cn/api/portal/globeLand/create',
        params=params, headers=headers, timeout=DOWNLOAD_TIMEOUT,
    )
    if looks_like_login_page(resp.text):
        raise SessionExpired(
            "create returned the login/CAPTCHA page instead of JSON"
        )
    try:
        data = resp.json()
    except ValueError:
        raise SessionExpired(f"create returned non-JSON: {resp.text[:120]}")

    path = (data.get('data') or {}).get('path')
    if data.get('status') == 200 and path:
        return path
    # status 100 = the portal is throttling package creation; it is not fatal,
    # the caller retries this tile after a pause.
    return None


def dest_dir_for(base_out, row):
    """<base_out>/<region>/<year>/GL30_<map_year>/ -- mirrors the project layout."""
    region = str(row.get('region', 'Southeast_Asia'))
    year = str(row.get('year', ''))
    map_name = str(row.get('map_name', 'GL30'))
    map_year = str(row.get('map_year', ''))
    d = os.path.join(base_out, region, year, f'{map_name}_{map_year}')
    make_sure_dir(d)
    return d


def filename_from_response(resp, url, tile_name=None):
    """Work out the archive filename from the GET response we already have.

    Deliberately NOT a separate HEAD request: each download?uuid= package is
    single-use, so a HEAD spends it and the real GET then returns 0 bytes --
    which is exactly the empty-file symptom this kit hit. Read the filename
    off the response we are already streaming.
    """
    cd = resp.headers.get('Content-Disposition', '')
    if 'filename=' in cd:
        raw = cd.split('filename=')[-1].strip('"; ').strip()
        if raw.lower().startswith("utf-8''"):
            from urllib.parse import unquote
            raw = unquote(raw[7:])
        if raw:
            return raw
    if tile_name:
        return f'{tile_name}.rar'
    uuid = url.split('uuid=')[-1] if 'uuid=' in url else 'tile'
    return f'{uuid}.rar'


def navigation_headers(headers):
    """Reshape the captured XHR headers into what a browser NAVIGATION sends.

    GL30_Headers.md is copied from the `create` request, which is an XHR:
    Accept: application/json, Sec-Fetch-Dest: empty, Sec-Fetch-Mode: cors.
    But `download?uuid=` is not an XHR -- the browser navigates to it, which
    sends Accept: text/html..., Sec-Fetch-Dest: document, Mode: navigate.
    Sending XHR-shaped headers to it can come back empty, so swap in the
    navigation values while keeping the Cookie and User-Agent intact.
    """
    h = dict(headers)
    h['Accept'] = ('text/html,application/xhtml+xml,application/xml;q=0.9,'
                   'image/avif,image/webp,image/apng,*/*;q=0.8')
    h['Sec-Fetch-Dest'] = 'document'
    h['Sec-Fetch-Mode'] = 'navigate'
    h['Sec-Fetch-Site'] = 'same-origin'
    h['Sec-Fetch-User'] = '?1'
    h['Upgrade-Insecure-Requests'] = '1'
    h.pop('X-Requested-With', None)
    return h


def download_one(url, dest_dir, headers, tile_name=None):
    """Fetch one archive in a SINGLE GET; returns the saved path or None.

    No HEAD pre-flight and no Range/resume: a download?uuid= package is
    single-use, so any extra request against the same uuid spends it and leaves
    the real GET with an empty body. If a transfer breaks we mint a brand-new
    uuid instead of resuming (handled by the caller).
    """
    headers = navigation_headers(headers)
    try:
        resp = requests.get(url, headers=headers, stream=True,
                            timeout=DOWNLOAD_TIMEOUT, allow_redirects=True)
        if resp.status_code == 404:
            print(f"  [404] not found: {url}")
            return None
        if resp.status_code != 200:
            print(f"  [fail] HTTP {resp.status_code}")
            return None

        # An expired session / CAPTCHA gate answers with HTTP 200 and an HTML
        # login page; without this it lands on disk as a bogus archive.
        ctype = resp.headers.get('Content-Type', '').lower()
        if 'html' in ctype or 'json' in ctype:
            raise SessionExpired(f"download returned {ctype!r}, not a file")

        file_name = filename_from_response(resp, url, tile_name)
        if not file_name.lower().endswith(('.zip', '.tar', '.tar.gz', '.tgz', '.rar')):
            file_name += '.rar'
        save_path = os.path.join(dest_dir, file_name)
        part_path = save_path + '.part'
        print(f"  downloading {file_name} ...")

        first = True
        with open(part_path, 'wb') as f:
            for chunk in resp.iter_content(chunk_size=CHUNK_SIZE):
                if first:
                    first = False
                    if looks_like_login_page(chunk):
                        f.close()
                        os.remove(part_path)
                        raise SessionExpired("download body is the login/CAPTCHA page")
                f.write(chunk)

        got = os.path.getsize(part_path)
        total = resp.headers.get('Content-Length')
        if total and got < int(total):
            os.remove(part_path)
            print(f"  [fail] incomplete: {got} of {total} bytes")
            return None
        # An empty/tiny body is never a real tile -- usually the package was
        # already spent, or the portal had not finished building it.
        if got < 1024:
            os.remove(part_path)
            print(f"  [empty] server sent {got} bytes")
            return None

        os.replace(part_path, save_path)
        print(f"  [done] {file_name} ({got / 1e6:.1f} MB)")
        return save_path
    except SessionExpired:
        raise  # never swallow this; the caller must pause for a human
    except (requests.RequestException, IOError) as e:
        print(f"  [fail] {type(e).__name__}: {e}")
        return None


def _rar_tool():
    """Locate a command-line unpacker that can read .rar, or None.

    Checked in order: anything on PATH, then WinRAR/7-Zip's default install
    dirs (the friend is on Windows and these are rarely on PATH).
    """
    import shutil
    for exe in ('unrar', 'unar', '7z', '7za'):
        found = shutil.which(exe)
        if found:
            return found
    for cand in (r'C:\Program Files\WinRAR\UnRAR.exe',
                 r'C:\Program Files\WinRAR\Rar.exe',
                 r'C:\Program Files\7-Zip\7z.exe',
                 r'C:\Program Files (x86)\7-Zip\7z.exe'):
        if os.path.exists(cand):
            return cand
    return None


def _try_rar_extract(archive_path, dest_dir, tile_name):
    """Best-effort .rar unpack. Returns True only if a .tif actually appeared.

    Never raises: if no unpacker exists we simply keep the .rar, which is a
    perfectly fine outcome -- the data is on disk either way.
    """
    import subprocess
    tool = _rar_tool()
    if not tool:
        return False

    before = set(os.listdir(dest_dir))
    base = os.path.basename(tool).lower()
    if base.startswith(('7z', '7za')):
        cmd = [tool, 'e', '-y', archive_path, f'-o{dest_dir}', '*.tif', '-r']
    elif base.startswith('unar'):
        cmd = [tool, '-f', '-o', dest_dir, archive_path]
    else:  # unrar / rar
        cmd = [tool, 'e', '-y', archive_path, dest_dir]
    try:
        subprocess.run(cmd, capture_output=True, timeout=600)
    except (OSError, subprocess.SubprocessError):
        return False

    new_tifs = [f for f in set(os.listdir(dest_dir)) - before
                if f.lower().endswith('.tif')]
    if not new_tifs:
        return False
    if tile_name and len(new_tifs) == 1:
        src = os.path.join(dest_dir, new_tifs[0])
        dst = os.path.join(dest_dir, f'{tile_name}.tif')
        if src != dst:
            os.replace(src, dst)
    os.remove(archive_path)
    print(f"  extracted {len(new_tifs)} .tif from .rar ({os.path.basename(tool)}), removed archive")
    return True


def extract(archive_path, dest_dir, tile_name=None):
    """Extract the archive; keep only .tif files. Returns True if a .tif landed.

    A False result means the download was not real data (almost always an HTML
    login page saved under a .zip name), so the caller must NOT mark the tile
    as done.

    When `tile_name` is given the .tif is renamed to '<tile_name>.tif'. The
    portal names the .tif inside every zip after the package, not the tile, so
    without this each tile overwrites the previous one and 67 downloads leave a
    single file on disk.
    """
    if not zipfile.is_zipfile(archive_path):
        # NOT necessarily junk: the portal serves .rar for some tiles, and a
        # .rar is perfectly good data we simply cannot open with the stdlib.
        # Only genuine login pages get discarded -- everything else is KEPT,
        # because deleting a real archive loses a download that cost a CAPTCHA.
        with open(archive_path, 'rb') as f:
            head = f.read(4096)
        if looks_like_login_page(head):
            print(f"  [warn] login page, not data -- deleting "
                  f"{os.path.basename(archive_path)}")
            os.remove(archive_path)
            return False

        size = os.path.getsize(archive_path)
        if size < 1024:
            print(f"  [warn] {os.path.basename(archive_path)} is only {size} bytes "
                  f"-- not real data, deleting so it gets retried")
            os.remove(archive_path)
            return False
        if _try_rar_extract(archive_path, dest_dir, tile_name):
            return True
        print(f"  [keep] {os.path.basename(archive_path)} ({size / 1e6:.1f} MB) "
              f"is a real archive but not a .zip -- saved, unpack it later")
        return True  # the download SUCCEEDED; don't make the friend redo it
    kept = 0
    with zipfile.ZipFile(archive_path) as zf:
        tifs = [m for m in zf.namelist() if m.lower().endswith('.tif')]
        for member in tifs:
            if tile_name and len(tifs) == 1:
                out_name = f'{tile_name}.tif'
            elif tile_name:
                out_name = f'{tile_name}_{os.path.basename(member)}'
            else:
                out_name = os.path.basename(member)
            target = os.path.join(dest_dir, out_name)
            if os.path.exists(target):
                kept += 1
                continue
            with zf.open(member) as src, open(target, 'wb') as dst:
                dst.write(src.read())
            kept += 1
    if kept:
        os.remove(archive_path)
        print(f"  extracted {kept} .tif, removed zip")
        return True
    print(f"  [warn] no .tif inside {os.path.basename(archive_path)}; keeping zip for inspection")
    return False


def main():
    ap = argparse.ArgumentParser(
        description="Download GL30 SEA tiles: mints each download link right "
                    "before fetching that tile, so links never expire.")
    ap.add_argument('years', nargs='*', default=['2025'],
                    help='year(s) to download, e.g. 2025 or "2020 2025" (default 2025)')
    ap.add_argument('--out', default='tiles', help='output base folder')
    ap.add_argument('--limit', type=int, default=0,
                    help='stop after N tiles -- use --limit 2 for a quick test')
    ap.add_argument('--region', default='Southeast_Asia', help='region folder name')
    args = ap.parse_args()

    out_dir = args.out if os.path.isabs(args.out) else os.path.join(SCRIPT_DIR, args.out)

    raw_years = " ".join(args.years).replace(",", " ").split()
    try:
        years = [int(y) for y in raw_years]
    except ValueError:
        print(f"[ERROR] years must be numbers, got: {raw_years}")
        sys.exit(1)
    bad = [y for y in years if y not in TILE_GRIDS]
    if bad:
        print(f"[ERROR] unknown year(s) {bad}. Valid: {sorted(TILE_GRIDS)}")
        sys.exit(1)

    headers = load_auth_headers()
    if "Cookie" not in headers:
        print(
            f"[ERROR] No 'Cookie' key in {HEADERS_FILE}'s headers dict -- uncomment the "
            "'# Cookie': ... line (remove the leading '# ') before running this.\n"
            f"Open {os.path.basename(HEADERS_FILE)} and make sure the "
            "'Cookie': ... line is present and not commented out."
        )
        sys.exit(1)

    # Build the work list offline from the local tile grids -- no portal calls,
    # so nothing can go stale between here and the downloads below.
    tasks = []
    for year in years:
        names = tile_names_for_year(year)
        print(f"year {year}: {len(names)} tiles over the SEA AOI")
        tasks += [(year, n) for n in names]
    if args.limit:
        tasks = tasks[:args.limit]
        print(f"--limit {args.limit}: only doing the first {len(tasks)} tile(s)")

    total = len(tasks)
    print(f"{total} tiles -> {out_dir}/\n")
    make_sure_dir(out_dir)

    link_tmp = 'https://cloudcenter.tianditu.gov.cn/api/portal/globeLand/download?uuid={uuid}'
    failed, done_count = [], 0

    for idx, (year, name) in enumerate(tasks):
        row = {'region': args.region, 'year': year,
               'map_name': 'GL30', 'map_year': year}
        dest_dir = dest_dir_for(out_dir, row)
        label = f"[{idx + 1}/{total}] {name} ({year})"

        # Skip finished tiles BEFORE touching the network -- every create call
        # counts toward the portal's CAPTCHA threshold, so re-runs must not
        # burn quota on tiles already on disk. A marker file records which grid
        # name a download satisfied, because the .tif inside the zip is named by
        # the portal and does not reliably match the grid name.
        marker = os.path.join(dest_dir, f'.{name}.done')
        if os.path.exists(marker):
            print(f"{label} [skip] already downloaded")
            continue

        print(label)
        try:
            # create() returns a uuid immediately, but the portal still has to
            # BUILD the archive server-side. Downloading too early yields a
            # 0-byte file, so give it a moment and retry the whole
            # create+download cycle if what comes back is empty.
            path = None
            for attempt in range(CREATE_ATTEMPTS):
                uuid = create_fresh_uuid(year, name, headers)
                if uuid is None:
                    print("  portal busy (status 100), waiting 50s...")
                    time.sleep(50)
                    uuid = create_fresh_uuid(year, name, headers)
                if uuid is None:
                    print(f"  [fail] portal would not build a package for "
                          f"'{tile_api_name(year, name)}'")
                    break

                wait = PACKAGE_WAIT * (attempt + 1)
                print(f"  waiting {wait}s for the portal to build the archive...")
                time.sleep(wait)

                path = download_one(link_tmp.format(uuid=uuid), dest_dir,
                                    headers, tile_name=name)
                if path is not None:
                    break
                if attempt < CREATE_ATTEMPTS - 1:
                    print(f"  empty/failed download -- retrying this tile "
                          f"({attempt + 2}/{CREATE_ATTEMPTS})")
        except SessionExpired as e:
            # The portal throttles bursts: after a handful of downloads it
            # starts answering with the login/CAPTCHA page. In practice this
            # clears BY ITSELF after a few minutes without anyone solving a
            # slider, so wait it out instead of stopping. Only if the block
            # survives every COOLDOWNS step is the session really dead.
            print(f"  blocked: {e}")
            recovered = False
            for pause in COOLDOWNS:
                nice = f"{pause}s" if pause < 60 else f"{pause / 60:g} min"
                print(f"  waiting {nice} then retrying "
                      f"(the portal usually unblocks on its own)...")
                time.sleep(pause)
                try:
                    if create_fresh_uuid(year, name, headers) is not None:
                        print("  unblocked, continuing")
                        recovered = True
                        break
                    print("  still throttled")
                except SessionExpired:
                    print("  still blocked")
            if not recovered:
                print(f"\n{'=' * 62}")
                print("  STILL BLOCKED after waiting. The cookie has probably")
                print("  expired. To continue:")
                print("    1. In the browser, open")
                print("       https://cloudcenter.tianditu.gov.cn/landCover")
                print("       and download one tile by hand (solve the slider")
                print("       if it appears).")
                print("    2. Copy fresh headers into GL30_Headers.md")
                print("       (keep the 'Cookie' line uncommented).")
                print("    3. Run this script again - finished tiles are skipped.")
                print(f"  Downloaded {done_count} tile(s) before stopping.")
                print(f"{'=' * 62}")
                sys.exit(2)
            failed.append(name)  # retry this tile on the next run
            continue

        if path is None:
            failed.append(name)
            # If nothing has ever worked this run, stop rather than grinding
            # through all 67 tiles. Usually means the portal expects a
            # different `name` form for this year (see tile_api_name).
            if done_count == 0 and len(failed) >= 3:
                print(f"\n{'=' * 62}")
                print(f"  First {len(failed)} tiles all failed for year {year}.")
                print(f"  The portal may expect a different tile-name form for")
                print(f"  this year. We are sending: '{tile_api_name(year, name)}'")
                print(f"  Stopping so you can report this instead of retrying 67x.")
                print(f"{'=' * 62}")
                sys.exit(3)
            continue
        if extract(path, dest_dir, tile_name=name):
            with open(marker, 'w') as f:
                f.write(str(year))
            done_count += 1
        else:
            failed.append(name)
        time.sleep(random.uniform(3, 6))  # be gentle; delays the CAPTCHA gate

    if failed:
        with open(os.path.join(SCRIPT_DIR, 'failed_downloads.txt'), 'w') as f:
            f.write('\n'.join(failed))
        print(f"\n{done_count} downloaded, {len(failed)} failed. "
              f"See failed_downloads.txt. Re-run to retry (finished tiles are skipped).")
    else:
        print(f"\nAll tiles downloaded ({done_count} this run).")


if __name__ == '__main__':
    main()
