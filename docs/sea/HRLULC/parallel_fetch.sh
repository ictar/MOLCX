#!/bin/bash
# Parallel range-request fetcher for the JAXA HRLULC archive.
#
# WHY: www.eorc.jaxa.jp throttles each connection to ~450 KB/s, so a single stream
# needs ~3.5h for the 5.28 GB archive. The server honours Range requests (HTTP 206),
# and 8 concurrent ranges sustain ~3.1 MB/s -- about 7x faster.
#
# Each chunk is fetched to its own .part file and skipped if already complete, so the
# script is resumable: re-run it and only missing/short chunks are re-fetched.
#
# Credentials come from a .netrc (mode 600) so they never appear in the process list.
#
# Usage: ./parallel_fetch.sh [workdir]

set -u

URL="https://www.eorc.jaxa.jp/ALOS/lulc/data/2023SEA_v25.09.zip"
OUT="2023SEA_v25.09.zip"
WORKDIR="${1:-$(pwd)}"
NETRC="$WORKDIR/.netrc"
CHUNKS_DIR="$WORKDIR/.chunks"
JOBS=8
CHUNK=$(( 64 * 1024 * 1024 ))   # 64 MB

cd "$WORKDIR" || exit 1
[ -f "$NETRC" ] || { echo "ERROR: $NETRC not found (machine www.eorc.jaxa.jp login <user> password <pw>)"; exit 1; }
mkdir -p "$CHUNKS_DIR"

TOTAL=$(curl -sI --netrc-file "$NETRC" "$URL" | awk 'tolower($1)=="content-length:"{gsub(/\r/,"");print $2}')
[ -n "$TOTAL" ] || { echo "ERROR: could not determine content-length"; exit 1; }
NCHUNK=$(( (TOTAL + CHUNK - 1) / CHUNK ))
echo "Total: $TOTAL bytes ($(( TOTAL / 1048576 )) MB) in $NCHUNK chunks of $(( CHUNK / 1048576 )) MB, $JOBS parallel"

fetch_chunk() {
    local i=$1 start end want part
    start=$(( i * CHUNK ))
    end=$(( start + CHUNK - 1 ))
    [ "$end" -ge "$TOTAL" ] && end=$(( TOTAL - 1 ))
    want=$(( end - start + 1 ))
    part="$CHUNKS_DIR/part.$(printf '%05d' "$i")"

    # Skip chunks already fetched at full length.
    if [ -f "$part" ] && [ "$(stat -c%s "$part")" -eq "$want" ]; then
        return 0
    fi

    for attempt in 1 2 3 4 5; do
        curl -sS --netrc-file "$NETRC" -r "${start}-${end}" \
             --connect-timeout 60 --max-time 900 \
             -o "$part" "$URL" && \
        [ "$(stat -c%s "$part" 2>/dev/null || echo 0)" -eq "$want" ] && return 0
        sleep $(( attempt * 5 ))
    done
    echo "CHUNK $i FAILED" >&2
    return 1
}
export -f fetch_chunk
export URL NETRC CHUNKS_DIR CHUNK TOTAL

seq 0 $(( NCHUNK - 1 )) | xargs -P "$JOBS" -I{} bash -c 'fetch_chunk {}'
RC=$?

# Verify every chunk is present and full length before assembling.
missing=0
for i in $(seq 0 $(( NCHUNK - 1 ))); do
    start=$(( i * CHUNK )); end=$(( start + CHUNK - 1 ))
    [ "$end" -ge "$TOTAL" ] && end=$(( TOTAL - 1 ))
    want=$(( end - start + 1 ))
    part="$CHUNKS_DIR/part.$(printf '%05d' "$i")"
    if [ ! -f "$part" ] || [ "$(stat -c%s "$part")" -ne "$want" ]; then
        echo "MISSING/SHORT chunk $i"; missing=$(( missing + 1 ))
    fi
done
if [ "$missing" -gt 0 ]; then
    echo "$missing chunk(s) incomplete -- re-run this script to resume."; exit 1
fi

echo "All chunks present. Assembling $OUT ..."
cat "$CHUNKS_DIR"/part.* > "$OUT"
GOT=$(stat -c%s "$OUT")
if [ "$GOT" -ne "$TOTAL" ]; then
    echo "ERROR: assembled size $GOT != expected $TOTAL"; exit 1
fi
echo "OK: $OUT is $GOT bytes"
echo "Verifying zip integrity ..."
if unzip -t "$OUT" > /dev/null 2>&1; then
    echo "ZIP OK -- safe to remove $CHUNKS_DIR"
else
    echo "ZIP FAILED integrity test"; exit 1
fi
