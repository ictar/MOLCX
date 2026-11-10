"""
Download products from the RSLab S3-compatible storage to a local folder (laptop or CINECA).

Connection info (endpoint / bucket / product root / access key / secret key) can be given,
in increasing priority, by:
  1. a credentials file  (--credentials-file, KEY=VALUE lines, e.g. ~/.rslab_s3.env)
  2. environment variables
  3. command-line arguments

  Variable name           CLI flag
  RSLAB_S3_ENDPOINT       --endpoint
  RSLAB_S3_BUCKET         --bucket
  RSLAB_S3_PRODUCT_ROOT   --product-root   (prefix inside the bucket, e.g. "MOLCA/v1")
  RSLAB_S3_ACCESS_KEY     --access-key
  RSLAB_S3_SECRET_KEY     --secret-key

Prefer the file / env vars for the keys: CLI arguments are visible in `ps` and shell history.

Examples
--------
  # list what would be downloaded
  python tools/download_rslab_s3.py --credentials-file ~/.rslab_s3.env --dest ./products --dry-run

  # download only the 2019 africa tiffs, 16 parallel workers
  python tools/download_rslab_s3.py --credentials-file ~/.rslab_s3.env \
      --sub-path africa/2019 --include "*.tif" --dest $WORK/molca_products --workers 16

The relative folder structure under <product root> is kept under --dest. Files whose local size
already matches the remote size are skipped, so an interrupted run can simply be restarted.
"""
import argparse
import fnmatch
import logging
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import boto3
from boto3.s3.transfer import TransferConfig
from botocore.config import Config
from botocore.exceptions import ClientError, EndpointConnectionError

try:
    from tqdm import tqdm
except ImportError:  # tqdm is optional
    tqdm = None

ENV_KEYS = {
    "endpoint": "RSLAB_S3_ENDPOINT",
    "bucket": "RSLAB_S3_BUCKET",
    "product_root": "RSLAB_S3_PRODUCT_ROOT",
    "access_key": "RSLAB_S3_ACCESS_KEY",
    "secret_key": "RSLAB_S3_SECRET_KEY",
}

log = logging.getLogger("rslab_s3")


# ----------------------------------------------------------------------------- config
def read_credentials_file(path: str) -> dict:
    """Parse a simple KEY=VALUE file (comments with '#', optional 'export ' and quotes)."""
    values = {}
    p = Path(path).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"Credentials file not found: {p}")
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        key, val = line.split("=", 1)
        values[key.strip()] = val.strip().strip('"').strip("'")
    return values


def resolve_settings(args) -> dict:
    file_vals = read_credentials_file(args.credentials_file) if args.credentials_file else {}
    settings = {}
    for name, env_name in ENV_KEYS.items():
        cli_val = getattr(args, name)
        settings[name] = cli_val or os.environ.get(env_name) or file_vals.get(env_name)
    settings["resolve"] = os.environ.get("RSLAB_S3_RESOLVE") or file_vals.get("RSLAB_S3_RESOLVE")

    missing = [ENV_KEYS[k] for k in ("endpoint", "bucket", "access_key", "secret_key") if not settings[k]]
    if missing:
        sys.exit(f"Missing connection settings: {', '.join(missing)} "
                 f"(set them via CLI, environment, or --credentials-file)")

    if not settings["endpoint"].startswith(("http://", "https://")):
        settings["endpoint"] = "https://" + settings["endpoint"]
    return settings


def build_prefix(product_root: str, sub_path: str) -> str:
    parts = [p.strip("/") for p in (product_root or "", sub_path or "") if p and p.strip("/")]
    prefix = "/".join(parts)
    return prefix + "/" if prefix else ""


# ----------------------------------------------------------------------------- dns override
def install_resolve_overrides(entries):
    """Pin hostnames to IPs inside this process, like `curl --resolve HOST:IP`.

    Useful where the endpoint's name does not resolve (e.g. on CINECA). The hostname is kept
    for TLS (SNI + certificate check) and for the S3 request signature; only DNS is bypassed.
    """
    import socket
    mapping = {}
    for entry in entries:
        host, sep, ip = entry.rpartition(":") if entry.count(":") == 1 else entry.partition("=")
        if not sep or not host or not ip:
            sys.exit(f"Bad --resolve value '{entry}', expected HOST:IP (or HOST=IP for IPv6)")
        mapping[host.strip().lower()] = ip.strip()
    if not mapping:
        return
    orig = socket.getaddrinfo

    def patched(host, *a, **kw):
        if isinstance(host, str) and host.lower() in mapping:
            host = mapping[host.lower()]
        return orig(host, *a, **kw)

    socket.getaddrinfo = patched
    for h, ip in mapping.items():
        log.info("DNS override: %s -> %s", h, ip)


# ----------------------------------------------------------------------------- s3
def make_client(settings: dict, verify_ssl: bool, workers: int):
    cfg = Config(
        s3={"addressing_style": "path"},          # most on-prem S3 (Ceph/MinIO) need path-style
        retries={"max_attempts": 10, "mode": "adaptive"},
        max_pool_connections=max(10, workers * 2),
        connect_timeout=30,
        read_timeout=120,
    )
    return boto3.client(
        "s3",
        endpoint_url=settings["endpoint"],
        aws_access_key_id=settings["access_key"],
        aws_secret_access_key=settings["secret_key"],
        region_name="us-east-1",
        config=cfg,
        verify=verify_ssl,
    )


def list_objects(client, bucket: str, prefix: str, includes, excludes):
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith("/"):  # folder placeholder
                continue
            rel = key[len(prefix):]
            name = os.path.basename(key)
            if includes and not any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(name, p) for p in includes):
                continue
            if excludes and any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(name, p) for p in excludes):
                continue
            yield key, rel, obj["Size"]


def download_one(client, bucket, key, local_path: Path, size: int, transfer_cfg, overwrite: bool):
    if not overwrite and local_path.is_file() and local_path.stat().st_size == size:
        return "skipped", size
    local_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = local_path.with_name(local_path.name + ".part")
    client.download_file(bucket, key, str(tmp_path), Config=transfer_cfg)
    if tmp_path.stat().st_size != size:
        tmp_path.unlink(missing_ok=True)
        raise IOError(f"size mismatch for {key}")
    os.replace(tmp_path, local_path)  # atomic: never leave half-written files under the final name
    return "downloaded", size


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


# ----------------------------------------------------------------------------- main
def parse_args():
    ap = argparse.ArgumentParser(description="Download products from the RSLab S3-compatible storage.",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--endpoint", help="S3 endpoint URL, e.g. https://s3.rslab.example.it")
    ap.add_argument("--bucket", help="Bucket name")
    ap.add_argument("--product-root", dest="product_root", help="Prefix of the products inside the bucket")
    ap.add_argument("--access-key", dest="access_key")
    ap.add_argument("--secret-key", dest="secret_key")
    ap.add_argument("--credentials-file", help="KEY=VALUE file holding the RSLAB_S3_* variables")

    ap.add_argument("--sub-path", default="", help="Optional sub-folder below the product root")
    ap.add_argument("--dest", required=True, help="Local destination directory")
    ap.add_argument("--include", action="append", default=[], help="Glob to include (repeatable), e.g. '*.tif'")
    ap.add_argument("--exclude", action="append", default=[], help="Glob to exclude (repeatable)")
    ap.add_argument("--workers", type=int, default=8, help="Parallel file downloads (default 8)")
    ap.add_argument("--overwrite", action="store_true", help="Re-download even if a same-size file exists")
    ap.add_argument("--dry-run", action="store_true", help="Only list the matching objects")
    ap.add_argument("--no-verify-ssl", action="store_true", help="Disable TLS certificate check")
    ap.add_argument("--resolve", action="append", default=[], metavar="HOST:IP",
                    help="Pin a hostname to an IP (repeatable), e.g. "
                         "s3.rslab-tech.disi.unitn.it:193.205.194.91. Also via RSLAB_S3_RESOLVE")
    ap.add_argument("--log-level", default="info")
    return ap.parse_args()


def main():
    args = parse_args()
    logging.basicConfig(level=args.log_level.upper(), format="%(asctime)s %(levelname)s %(message)s")
    settings = resolve_settings(args)
    install_resolve_overrides(args.resolve or ([settings["resolve"]] if settings.get("resolve") else []))
    prefix = build_prefix(settings["product_root"], args.sub_path)
    dest = Path(args.dest).expanduser().resolve()

    client = make_client(settings, verify_ssl=not args.no_verify_ssl, workers=args.workers)
    log.info("Endpoint %s | bucket %s | prefix '%s' -> %s", settings["endpoint"], settings["bucket"], prefix, dest)

    try:
        objects = list(list_objects(client, settings["bucket"], prefix, args.include, args.exclude))
    except EndpointConnectionError as e:
        host = settings["endpoint"].split("://", 1)[-1].split("/")[0].split(":")[0]
        sys.exit(f"{e}\nNetwork problem (not a credentials problem). From this node check:\n"
                 f"  getent hosts {host}\n"
                 f"  curl -sv --max-time 15 -o /dev/null https://{host}/\n"
                 f"  env | grep -i proxy\n"
                 f"Compute nodes usually have no internet; RSLab may also only accept whitelisted IPs.")
    except ClientError as e:
        sys.exit(f"Listing failed: {e}")

    total_bytes = sum(s for _, _, s in objects)
    log.info("Found %d objects, %s", len(objects), human(total_bytes))
    if not objects:
        return
    if args.dry_run:
        for _, rel, size in objects:
            print(f"{size:>14d}  {rel}")
        return

    transfer_cfg = TransferConfig(multipart_threshold=64 * 1024**2, multipart_chunksize=64 * 1024**2,
                                  max_concurrency=4, use_threads=True)
    counts = {"downloaded": 0, "skipped": 0, "failed": 0}
    failed = []
    lock = threading.Lock()
    bar = tqdm(total=total_bytes, unit="B", unit_scale=True, unit_divisor=1024) if tqdm else None

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(download_one, client, settings["bucket"], key, dest / rel, size,
                        transfer_cfg, args.overwrite): (key, size)
            for key, rel, size in objects
        }
        for fut in as_completed(futures):
            key, size = futures[fut]
            try:
                status, _ = fut.result()
            except Exception as e:  # keep going, report at the end
                status = "failed"
                failed.append((key, str(e)))
                log.error("FAILED %s: %s", key, e)
            with lock:
                counts[status] += 1
                if bar:
                    bar.update(size)
                elif (sum(counts.values()) % 50) == 0:
                    log.info("progress %d/%d", sum(counts.values()), len(objects))
    if bar:
        bar.close()

    log.info("Done: %d downloaded, %d skipped (already present), %d failed",
             counts["downloaded"], counts["skipped"], counts["failed"])
    if failed:
        fail_log = dest / "rslab_s3_failed.txt"
        fail_log.write_text("\n".join(f"{k}\t{err}" for k, err in failed) + "\n")
        log.error("Failed keys written to %s (re-run the same command to retry)", fail_log)
        sys.exit(1)


if __name__ == "__main__":
    main()
