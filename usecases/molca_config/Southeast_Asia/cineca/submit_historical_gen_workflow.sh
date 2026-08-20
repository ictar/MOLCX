#!/bin/bash
set -e  # Stop immediately if an error occurs to prevent a chain reaction.

# ================= Configuration Area =================
# Years to submit, in order. Each waits for the previous to finish successfully (afterok).
#
# ALL RUNNABLE EPOCHS ARE COMPLETE (2026-08-20):
#   2000  job 53212864  1h23  1,426 tiles
#   2010  job 53194584  1h02  1,424 tiles
#   2015  job 53212862  0h50  1,430 tiles
#   2019  job 53031733  6h24  1,434 tiles
#   2024  job 53212863  2h49  1,438 tiles
# Every output raster was verified readable (0 corrupt across 7,152 tiles). YEARS is
# left EMPTY on purpose so re-running this script does nothing: re-submitting a finished
# epoch would rebuild it from scratch unless you keep its existing_tid_list.txt, and the
# outputs are final.
#
# TO REGENERATE ONE EPOCH (the GUF case for 2010):
#   1. put the new rasters in <data>/Southeast_Asia/<epoch>/<DATASET>_<year>/
#   2. move the old output dir aside:
#        mv .../MOLCA/Southeast_Asia_2010_UTM{,.pre_guf}
#   3. YEARS=(2010) here, then ./submit_historical_gen_workflow.sh
#   Note GUF is a BINARY built-up mask: it refines the Built-up class but cannot change
#   the no-agreement share, which needs >=2 MULTI-CLASS maps (molcx/molca.py `if N < 2`).
#
# 1990, 1995 and 2005 are permanently EXCLUDED, not pending. Each carries exactly one
# multi-class product (GLC_FCS30D); the rest are binary masks, which refine an agreed
# class but never form the quorum. They would run for hours and write no tiles. They
# become viable only if a second multi-class product is ever sourced for those years.
YEARS=()
# ===========================================

# Initialize a variable to store the "ID of the previous assignment".
PREV_JOB_ID=""

echo "🚀 Start batch submitting jobs..."

# Start to loop
for YEAR in "${YEARS[@]}"; do
    # 1. get the slurm script name for this YEAR
    SCRIPT_NAME="molca_southeast_asia_${YEAR}_utm.slurm"

    # 2. Check if the script exists
    if [ ! -f "$SCRIPT_NAME" ]; then
        echo "❌ ERROR: Cannot find $SCRIPT_NAME, stop the script."
        exit 1
    fi

    # 3. Build dependency parameters
    if [ -z "$PREV_JOB_ID" ]; then
        # If PREV_JOB_ID is empty, it means this is the first job and does not require dependencies.
        DEP_ARG=""
        echo "📝 Submitting the first job ($YEAR)..."
    else
        # If it is not empty, it means there is a previous job that sets dependencies.
        DEP_ARG="--dependency=afterok:$PREV_JOB_ID"
        echo "🔗 Submitting the job ($YEAR), which relies on Job $PREV_JOB_ID..."
    fi

    # 4. Submit the job and get the job ID
    # Note：$DEP_ARG only takes effect when it is not empty.
    CURRENT_JOB_ID=$(sbatch --parsable $DEP_ARG "$SCRIPT_NAME" | cut -d';' -f1)

    echo "✅ Succeed: $SCRIPT_NAME -> Job ID: $CURRENT_JOB_ID"
    echo "----------------------------------------"

    # 5. [Key Step] Assign the current ID to PREV_JOB_ID for use in the next loop.
    PREV_JOB_ID=$CURRENT_JOB_ID

done

echo "🎉 All jobs have been submitted!"
