#!/bin/bash
set -e  # Stop immediately if an error occurs to prevent a chain reaction.

# ================= Configuration Area =================
# List all the years you want to run here, separated by spaces.
# Each year waits for the previous one to finish successfully (afterok).
#
# 2019 is already produced. 2010 leads here: it is the strongest historical epoch
# (3 multi-class maps) and the one to regenerate once GUF arrives.
#
# 1990, 1995 and 2005 are deliberately EXCLUDED. MOLCA needs at least two multi-class
# maps to agree (molcx/molca.py: `if N < 2: continue`), and those epochs have only one
# (GLC_FCS30D) -- their other inputs are binary masks (GSW, FNF, GHS_BU_LDS), which
# refine an agreed class but never form the quorum. Running them would burn hours and
# write no tiles. Add them only if another multi-class product is sourced for those years.
YEARS=(2010 2015 2024 2000)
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
