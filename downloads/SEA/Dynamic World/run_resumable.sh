#!/bin/bash
# Resumable batch runner. Re-invokes the downloader if it exits before the
# CSV is exhausted -- the downloader skips tiles already on disk, so a restart
# resumes rather than redoing work. Unlike the old watchdog.sh, this NEVER
# kills a live process; it only restarts one that has already exited.
CSV="$1"; PROJ="$2"; EEHOME="$3"; LOG="$4"
cd /leonardo/home/userexternal/xtan0001/MOLCX
for i in $(seq 1 200); do
  if ! pgrep -f "downloader.py -f $CSV" > /dev/null; then
    echo "[$(date)] (re)starting attempt $i for $PROJ" >> "$LOG"
    HOME="$EEHOME" MOLCAP_GEE_OAUTH_PROJECT="$PROJ" MOLCAP_MAX_WORKERS=3 \
      .venv/bin/python3 -u downloader/downloader.py -f "$CSV" -o downloads >> "$LOG" 2>&1
    echo "[$(date)] exited with $?" >> "$LOG"
  fi
  sleep 60
done
