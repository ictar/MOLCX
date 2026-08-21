#!/bin/bash
# Generic parallel range-request fetcher for large single-file downloads.
#
# WHY: several sources used by this collection throttle each connection hard
# (jaxa.jp ~450 KB/s), so a single stream takes hours for a multi-GB archive. Where the
# server honours Range requests (HTTP 206 + accept-ranges: bytes), N concurrent ranges
# are dramatically faster -- ~7x for the JAXA HRLULC archive.
#
# It is also the safer way to fetch: each chunk is verified to be exactly the requested
# length before assembly, and the assembled file is checked against Content-Length. Both
# integrity failures seen in this collection (JAXA truncation, GHS BU LDS truncation)
# were silent -- bytes were written, the file looked plausible, and only a pixel read
# exposed the damage. Size-verified chunks make that failure mode impossible.
#
# Resumable: completed chunks are skipped, so re-running continues where it left off.
# Credentials, when needed, come from a .netrc (mode 600) so they never appear in the
# process list or shell history.
#
# Usage:
#   ./parallel_fetch.sh -u <url> -o <output-file> [-d <workdir>] [-j <jobs>] [-n <netrc>]
#
# Examples:
#   ./parallel_fetch.sh -u "$JAXA_URL" -o 2023SEA_v25.09.zip -d /path/staging -n /path/.netrc
#   ./parallel_fetch.sh -u "$GHS_URL"  -o GHS_BUILT_LDS1990_...zip -d /path/staging

set -u

URL=""; OUT=""; WORKDIR="$(pwd)"; JOBS=8; NETRC=""
CHUNK=$(( 64 * 1024 * 1024 ))   # 64 MB

while getopts "u:o:d:j:n:c:" opt; do
    case $opt in
        u) URL="$OPTARG" ;;
        o) OUT="$OPTARG" ;;
        d) WORKDIR="$OPTARG" ;;
        j) JOBS="$OPTARG" ;;
        n) NETRC="$OPTARG" ;;
        c) CHUNK=$(( OPTARG * 1024 * 1024 )) ;;
        *) echo "usage: $0 -u <url> -o <out> [-d workdir] [-j jobs] [-n netrc] [-c chunk_mb]"; exit 2 ;;
    esac
done
[ -n "$URL" ] && [ -n "$OUT" ] || { echo "ERROR: -u and -o are required"; exit 2; }

mkdir -p "$WORKDIR" && cd "$WORKDIR" || exit 1
CHUNKS_DIR="$WORKDIR/.chunks_$(basename "$OUT")"
mkdir -p "$CHUNKS_DIR"

AUTH=()
[ -n "$NETRC" ] && AUTH=(--netrc-file "$NETRC")

TOTAL=$(curl -sIL "${AUTH[@]}" "$URL" | awk 'tolower($1)=="content-length:"{gsub(/\r/,"");v=$2}END{print v}')
[ -n "$TOTAL" ] || { echo "ERROR: could not determine content-length for $URL"; exit 1; }
NCHUNK=$(( (TOTAL + CHUNK - 1) / CHUNK ))
echo "Total: $TOTAL bytes ($(( TOTAL / 1048576 )) MB) in $NCHUNK chunks of $(( CHUNK / 1048576 )) MB, $JOBS parallel"

fetch_chunk() {
    local i=$1 start end want part
    start=$(( i * CHUNK )); end=$(( start + CHUNK - 1 ))
    [ "$end" -ge "$TOTAL" ] && end=$(( TOTAL - 1 ))
    want=$(( end - start + 1 ))
    part="$CHUNKS_DIR/part.$(printf '%05d' "$i")"

    if [ -f "$part" ] && [ "$(stat -c%s "$part")" -eq "$want" ]; then
        return 0
    fi

    local a=(); [ -n "$NETRC" ] && a=(--netrc-file "$NETRC")
    for attempt in 1 2 3 4 5; do
        curl -sSL "${a[@]}" -r "${start}-${end}" \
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
    echo "$missing chunk(s) incomplete -- re-run to resume."; exit 1
fi

echo "All chunks present. Assembling $OUT ..."
cat "$CHUNKS_DIR"/part.* > "$OUT"
GOT=$(stat -c%s "$OUT")
if [ "$GOT" -ne "$TOTAL" ]; then
    echo "ERROR: assembled size $GOT != expected $TOTAL"; exit 1
fi
echo "OK: $OUT is $GOT bytes"

case "$OUT" in
    *.zip)
        echo "Verifying zip integrity ..."
        if unzip -t "$OUT" > /dev/null 2>&1; then
            echo "ZIP OK -- safe to remove $CHUNKS_DIR"
        else
            echo "ZIP FAILED integrity test"; exit 1
        fi
        ;;
esac
