"""Repair LCM-10 tiles that Copernicus ingested with aws-chunked framing intact.

Affected objects are stored on S3 with the transfer encoding baked into the payload:
    <hex-size>\r\n<1 MiB of data>\r\n<hex-size>\r\n...0\r\nx-amz-checksum-crc32:...\r\n\r\n
Our download is byte-faithful; the corruption is upstream. Stripping the framing
reconstructs the original GeoTIFF exactly.
"""
import glob
import os
import re
import sys
import zlib

import rasterio

DIR = r"downloads/Southeast_Asia/2019/Copernicus_LCFM_LCM-10_2020"
CHUNK_HDR = re.compile(rb"([0-9a-fA-F]+)\r\n")


def dechunk(raw: bytes) -> bytes:
    """Decode aws-chunked framing into the raw payload."""
    out = bytearray()
    p = 0
    while p < len(raw):
        m = CHUNK_HDR.match(raw, p)
        if not m:
            raise ValueError(f"no chunk header at offset {p}: {raw[p:p + 24]!r}")
        size = int(m.group(1), 16)
        p = m.end()
        if size == 0:
            break                      # terminal chunk; trailer follows
        out += raw[p:p + size]
        p += size
        if raw[p:p + 2] == b"\r\n":    # CRLF between chunks
            p += 2
    return bytes(out)


def expected_crc32(raw: bytes):
    """Pull the base64 CRC32 from the aws-chunked trailer, if present."""
    import base64
    m = re.search(rb"x-amz-checksum-crc32:([A-Za-z0-9+/=]+)", raw[-120:])
    if not m:
        return None
    return int.from_bytes(base64.b64decode(m.group(1)), "big")


def main():
    files = sorted(glob.glob(os.path.join(DIR, "*.tif")))
    broken = []
    for f in files:
        try:
            with rasterio.open(f):
                pass
        except Exception:  # noqa: BLE001
            broken.append(f)

    print(f"{len(files)} files, {len(broken)} need repair")
    fixed = failed = 0
    for f in broken:
        name = os.path.basename(f)
        try:
            raw = open(f, "rb").read()
            body = dechunk(raw)

            want = expected_crc32(raw)
            if want is not None and zlib.crc32(body) != want:
                raise ValueError(f"CRC32 mismatch: got {zlib.crc32(body):08x}, want {want:08x}")

            tmp = f + ".fixed"
            with open(tmp, "wb") as fh:
                fh.write(body)
            with rasterio.open(tmp) as s:      # prove it is a real raster
                assert s.width == 36000 and s.height == 36000, f"{s.width}x{s.height}"
            os.replace(tmp, f)
            fixed += 1
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  FAIL {name}: {exc!r:.110}")
            if os.path.exists(f + ".fixed"):
                os.remove(f + ".fixed")

    print(f"repaired {fixed}, still failing {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
