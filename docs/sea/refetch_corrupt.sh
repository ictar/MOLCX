#!/bin/bash
# Re-fetch individual truncated rasters, size-verified against the server.
#
# WHY: the batch downloader reports success whenever bytes are written, so a connection
# that drops mid-transfer leaves a plausible-looking file behind. Several 2019/2015/2000/1990
# rasters were left at ~176.5 MiB (185073664 or 184811520 bytes) when the source was
# 240+ MB. They are valid BigTIFF headers over missing data: they open under
# rasterio.open() and only fail on an actual strip read.
#
# This script re-downloads one URL at a time, refuses to install a file whose size does
# not match the server's Content-Length, and leaves the original untouched on failure.
#
# Usage:
#   ./refetch_corrupt.sh <url> <dest-file>
#
# The destination is replaced only after the new file is both full-length and verified
# readable by GDAL.

set -u

URL="${1:-}"; DEST="${2:-}"
[ -n "$URL" ] && [ -n "$DEST" ] || { echo "usage: $0 <url> <dest-file>"; exit 2; }

TMP="${DEST}.new"

EXPECTED=$(curl -sIL --connect-timeout 60 "$URL" | awk 'tolower($1)=="content-length:"{gsub(/\r/,"");v=$2}END{print v}')
[ -n "$EXPECTED" ] || { echo "ERROR: no Content-Length for $URL"; exit 1; }

echo "  expect $EXPECTED bytes -> $(basename "$DEST")"

# -C - resumes a partial .new from an earlier interrupted attempt.
for attempt in 1 2 3 4 5; do
    curl -sSL -C - --connect-timeout 60 --retry 5 --retry-delay 10 \
         -o "$TMP" "$URL"
    GOT=$(stat -c%s "$TMP" 2>/dev/null || echo 0)
    if [ "$GOT" -eq "$EXPECTED" ]; then
        break
    fi
    echo "  attempt $attempt: got $GOT / $EXPECTED, retrying"
    sleep $(( attempt * 5 ))
done

GOT=$(stat -c%s "$TMP" 2>/dev/null || echo 0)
if [ "$GOT" -ne "$EXPECTED" ]; then
    echo "  FAILED: $GOT != $EXPECTED -- leaving original in place"
    exit 1
fi

# Prove the new file actually decodes before replacing the old one.
if ! python -c "
import rasterio,sys
with rasterio.open('$TMP') as s:
    s.read(1, out_shape=(1,64,64))
" 2>/dev/null; then
    echo "  FAILED: new file does not decode -- leaving original in place"
    exit 1
fi

mv "$TMP" "$DEST"
echo "  OK: $(basename "$DEST") replaced ($GOT bytes, decodes)"
