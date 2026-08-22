#!/bin/bash
set -e
# ================= Configuration Area =================
# MOLCOPA epochs to run, chained afterok.
#
# ONLY epochs with >=3 multi-class maps belong here. MOLCOPA's thresholds have different
# minimums: N needs M=2, but the six Majority variants and N-1 need M=3 (molcx/molcopa.py,
# `if N >= M`). An epoch with exactly 2 multi-class maps still writes all 9 rasters per
# tile -- 7 of them entirely empty, which is worse than absent because they look like
# genuine no-agreement.
#
#   epoch  multi-class  N (M=2)  Majority/N-1 (M=3)
#   1990   1            no       no
#   1995   1            no       no
#   2000   2            yes      NO   <- 7 of 9 outputs would be empty
#   2005   1            no       no
#   2010   3            yes      yes
#   2015   2            yes      NO   <- same
#   2019   7            yes      yes   (done: job 53582543)
#   2024   6            yes      yes
#
# Run MOLCOPA at num_workers 24, not 48: at 48 the per-tile GRASS sessions contend and
# the pool dies with BrokenProcessPool. See MOLCA_SEA_datasets.md.
YEARS=(2010 2024)
# ===========================================
PREV_JOB_ID=""
echo "Submitting MOLCOPA jobs..."
for YEAR in "${YEARS[@]}"; do
    SCRIPT_NAME="molcopa_southeast_asia_${YEAR}_utm.slurm"
    [ -f "$SCRIPT_NAME" ] || { echo "ERROR: $SCRIPT_NAME not found"; exit 1; }
    if [ -z "$PREV_JOB_ID" ]; then DEP_ARG=""; else DEP_ARG="--dependency=afterok:$PREV_JOB_ID"; fi
    CURRENT_JOB_ID=$(sbatch --parsable $DEP_ARG "$SCRIPT_NAME" | cut -d';' -f1)
    echo "  $YEAR -> job $CURRENT_JOB_ID${PREV_JOB_ID:+ (after $PREV_JOB_ID)}"
    PREV_JOB_ID=$CURRENT_JOB_ID
done
echo "Done."
