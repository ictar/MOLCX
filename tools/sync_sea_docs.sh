#!/bin/bash
# Sync the SEA data-collection docs between the work filesystem and the repo.
#
# WHY THIS EXISTS
# `downloads` is a symlink to the work filesystem, so git cannot see inside it. The
# actionable docs -- link CSVs, legends, per-dataset READMEs, helper scripts -- are
# therefore duplicated at docs/sea/ so they can be versioned. Two copies drift.
#
# Run this after adding a dataset, regenerating a links CSV, or editing either copy.
#
#   ./tools/sync_sea_docs.sh              # dry run, shows what WOULD change
#   ./tools/sync_sea_docs.sh --apply      # work tree -> repo (the usual direction)
#   ./tools/sync_sea_docs.sh --check      # exit 1 if out of sync (for CI/pre-commit)
#
# NEVER copied: credentials of any kind, and FROM-GLC30's WRS2_* shapefiles (35 MB of
# re-downloadable USGS reference data).
#
# Rasters are not touched -- only *.md, *.csv, *.tsv, *.xlsx, *.json, *.geojson,
# *.py, *.sh, *.pdf, *.txt, *.xml, *.prj.

set -uo pipefail
cd "$(dirname "$0")/.."

SRC="downloads/SEA/"
DST="docs/sea/"

[ -d "$SRC" ] || { echo "ERROR: $SRC not found (is the downloads symlink present?)"; exit 2; }

EXCL=(
  --exclude='credentials_account*'
  --exclude='.env'
  --exclude='*credentials*'
  --exclude='WRS2_ascending_0/'
  --exclude='WRS2_descending_0/'
  --exclude='*.tif'
  --exclude='*.zip'
  --exclude='*.tar.gz'
)

case "${1:-}" in
  --apply)
    # -u: never clobber a newer file on the destination, so edits made directly in
    # docs/ are preserved rather than silently overwritten by an older work-tree copy.
    rsync -au --itemize-changes "${EXCL[@]}" "$SRC" "$DST"
    echo
    echo "Synced. Files newer in docs/ than in the work tree were kept -- if you meant to"
    echo "overwrite them, copy that file by hand or re-run with rsync -a (no -u)."
    echo "Now: git add docs/sea && git commit"
    ;;
  --check)
    OUT=$(rsync -aun --itemize-changes "${EXCL[@]}" "$SRC" "$DST" | grep -v '^\.d' || true)
    if [ -n "$OUT" ]; then
      echo "docs/sea is OUT OF SYNC with downloads/SEA:"; echo "$OUT"
      echo; echo "Run: ./tools/sync_sea_docs.sh --apply"; exit 1
    fi
    echo "docs/sea is in sync with downloads/SEA"
    ;;
  *)
    echo "DRY RUN -- nothing written. Use --apply to sync, --check to test."
    echo
    rsync -aun --itemize-changes "${EXCL[@]}" "$SRC" "$DST" | grep -v '^\.d' || echo "  (already in sync)"
    ;;
esac
