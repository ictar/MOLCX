#!/bin/bash
#SBATCH --job-name=benchmark_cci_molca_mix
#SBATCH --output=benchmark_cci_molca_mix_job_%J.out # default slurm-<jobid>.out
#SBATCH --error=benchmark_cci_molca_mix_job_%J.err # default slurm-<jobid>.out
#SBATCH --time=23:59:59 # up to 24h
#SBATCH --account=IscrC_HSIGFM_0
#SBATCH --nodes=1 # 1 node
#SBATCH --partition=dcgp_usr_prod
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=32
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=qiongjie.xu@polimi.it

# Compare ESA CCI HRLC ph2 with MOLCA (= MOLCOPA N) and the MOLCOPA mix map (MixOAMajor_3_067), on every tile
# that has both a CCI and a MOLCA / MOLCOPA raster (TILES=all) or on the benchmark tiles only (TILES=benchmark).
# Outputs go to the comparison set $COMPARISON_SET (default cci_ph2_cycle2), never to benchmark_tiles unless TILES=benchmark:
#   compare   comparator.py per tile: MOLCA and MOLCOPA $MOLCOPA_STRATEGY, next to the products
#             in <Region>_<Year>_UTM/Comparison/$COMPARISON_SET/
#   molca     batch_aggregate_all.sh MOLCA -> $DATA_ROOT/comparison_summary/MOLCA/$COMPARISON_SET/
#   molcopa   batch_aggregate_all.sh MOLCOPA (reference strategy $MOLCOPA_STRATEGY)
#             -> $DATA_ROOT/comparison_summary/MOLCOPA/$COMPARISON_SET/
#   combined  one pack with MOLCA and $MOLCOPA_STRATEGY as two strategies, verified and plotted
#             -> $DATA_ROOT/comparison_summary/MOLCA_vs_$MOLCOPA_STRATEGY/$COMPARISON_SET/cci_benchmark_pack/
#
# CCI HRLC: products_ph2_cycle2_v1, of which only Siberia 2019 (static, HRLC10) is available for now, so by
# default only Siberia 2019 is compared. Set SKIP_REGIONS / SKIP_YEARS to an empty value to run everything.
#
# Options (sbatch --export=ALL,NAME=value,... comparator/benchmark_cci_molca_mix.slurm):
#   SKIP_YEARS="1990 1995"     years to skip (default: every year except 2019; empty = none)
#   SKIP_REGIONS="Amazon"      regions to skip: Amazon Siberia Africa (default: "Amazon Africa"; empty = none)
#   STEPS="combined"           steps to run (default: "compare molca molcopa combined")
#   COMPARISON_SET=...         output sub-folder of Comparison/ and comparison_summary/ (default cci_ph2_cycle2)
#   TILES=benchmark            compare the benchmark tiles only (default: all tiles with both rasters)
#   WORKERS=4                  parallel comparator.py runs (default 4)
#   MOLCOPA_STRATEGY=...       MOLCOPA map compared together with MOLCA (default MixOAMajor_3_067)
#   CCI_PRODUCTS_DIR=...       CCI HRLC product folder (default: $DATA_ROOT/CCI_products/products_ph2_cycle2_v1)
#   CCI_DIR_TEMPLATE=...       its layout per region/year, placeholders {products} {area} {res} {year}
#                              (default: cycle 2 static, '{products}/{area}/static/v2.1/geotiff/{res}/tiles/{year}';
#                              cycle 1: '{products}/{res}/{area}/{year}')
# Examples:
#   sbatch comparator/benchmark_cci_molca_mix.slurm                       # Siberia 2019
#   sbatch --export=ALL,SKIP_REGIONS=,SKIP_YEARS= comparator/benchmark_cci_molca_mix.slurm   # all regions and years

# activate conda environment (rasterio, pandas, matplotlib, openpyxl)
CONDA_PATH=$(conda info --base)
source "$CONDA_PATH/etc/profile.d/conda.sh"
conda activate grass_env
export PYTHONPATH=$PYTHONPATH:$HOME/scripts/MOLCX

export MOLCX_SCRIPT_HOME=$HOME/scripts/MOLCX
export DATA_ROOT=$WORK/$USER/ESA_CCI_HRLC_Phase2
# read by the batch compare scripts
export CCI_DATA_DIR=$DATA_ROOT/CCI_products
export CCI_PRODUCTS_DIR=${CCI_PRODUCTS_DIR:-$CCI_DATA_DIR/products_ph2_cycle2_v1}
export CCI_DIR_TEMPLATE=${CCI_DIR_TEMPLATE:-'{products}/{area}/static/v2.1/geotiff/{res}/tiles/{year}'}
export CCI_RECLASS_RULE=${CCI_RECLASS_RULE:-$CCI_DATA_DIR/reclassify_rules/CCI_phase2_to_molca.csv}
export MOLCA_DATA_DIR=$DATA_ROOT
export MOLCX_PROCESSING_ROOT=$DATA_ROOT
export LEGEND_CSV=$MOLCX_SCRIPT_HOME/config/MOLCA_legend.csv

# ${VAR-default}: the default only when unset, so an empty value (SKIP_YEARS=) means "skip nothing"
SKIP_YEARS=${SKIP_YEARS-"1990 1995 2000 2005 2010 2015 2024"}
SKIP_REGIONS=${SKIP_REGIONS-"Amazon Africa"}
STEPS=${STEPS:-"compare molca molcopa combined"}
WORKERS=${WORKERS:-4}
MOLCOPA_STRATEGY=${MOLCOPA_STRATEGY:-MixOAMajor_3_067}
export COMPARISON_SET=${COMPARISON_SET:-cci_ph2_cycle2}  # read by the compare scripts and batch_aggregate_all.sh
TILES=${TILES:-all}
TILE_FLAG=""
[ "$TILES" = "all" ] && TILE_FLAG="--all-tiles"
export MOLCA_COMPARE_WORKERS=$WORKERS
export MOLCOPA_COMPARE_WORKERS=$WORKERS

COMPARATOR_DIR=$MOLCX_SCRIPT_HOME/validators/scripts/comparator
BASE_DIRS=(
    "$DATA_ROOT/Historic_products_processing/MOLCA"
    "$DATA_ROOT/Static_products_processing/MOLCA"
    "$DATA_ROOT/Historic_products_processing/MOLCOPA"
    "$DATA_ROOT/Static_products_processing/MOLCOPA"
)
PACK_DIR=$DATA_ROOT/comparison_summary/MOLCA_vs_${MOLCOPA_STRATEGY}/${COMPARISON_SET}/cci_benchmark_pack

has_step() { [[ " $STEPS " == *" $1 "* ]]; }

python --version
# print the environment variables that are used by the scripts, for logging
echo "Steps: $STEPS | skip years: '${SKIP_YEARS}' | skip regions: '${SKIP_REGIONS}' | workers: $WORKERS | MOLCOPA strategy: $MOLCOPA_STRATEGY"
echo "CCI: $CCI_PRODUCTS_DIR, layout $CCI_DIR_TEMPLATE"
echo "Comparison set: $COMPARISON_SET | tiles: $TILES"

# precheck: inputs the compare step needs (a missing region/year CCI folder is only logged by the compare scripts)
missing=0
# -> check the existence of the CCI products folder, the reclass rule, and the legend CSV
for p in "$CCI_PRODUCTS_DIR" "$CCI_RECLASS_RULE" "$LEGEND_CSV"; do
    if [ -e "$p" ]; then echo "[OK]      $p"; else echo "[MISSING] $p"; missing=1; fi
done
# -> check the existence of the MOLCA / MOLCOPA products folders (the compare scripts will skip missing regions/years)
for p in "${BASE_DIRS[@]}"; do
    if [ -e "$p" ]; then echo "[OK]      $p"; else echo "[ABSENT]  $p (no products there, skipped)"; fi
done
if [ $missing -ne 0 ] && has_step compare; then
    echo ">> [ERROR] missing inputs, see above."
    exit 1
fi

cd "$MOLCX_SCRIPT_HOME/validators/scripts"

# Run the steps
# -> compare step: comparator.py per tile, MOLCA and MOLCOPA $MOLCOPA_STRATEGY, next to the products
if has_step compare; then
    echo ""
    echo ">> [compare] MOLCA vs CCI HRLC at " `date`
    # $SKIP_REGIONS / $SKIP_YEARS unquoted on purpose: empty -> the flag without values (= skip nothing)
    python -u comparator/batch_compare_molca_ph2_esa_cci_benchmarking.py \
        --skip-regions $SKIP_REGIONS --skip-years $SKIP_YEARS $TILE_FLAG
    echo ""
    echo ">> [compare] MOLCOPA $MOLCOPA_STRATEGY vs CCI HRLC at "  `date`
    python -u comparator/batch_compare_molcopa_ph2_esa_cci_benchmarking.py \
        --skip-regions $SKIP_REGIONS --skip-years $SKIP_YEARS --strategies "$MOLCOPA_STRATEGY" $TILE_FLAG

    echo ""
    echo ">> [compare] finished at " `date`
fi

# -> molca step: batch_aggregate_all.sh MOLCA -> $DATA_ROOT/comparison_summary/MOLCA/$COMPARISON_SET/
if has_step molca; then
    echo ""
    echo ">> [molca] aggregation of MOLCA vs CCI HRLC at "  `date`
    PYTHON=python PROCESSING_ROOT=$DATA_ROOT bash "$COMPARATOR_DIR/batch_aggregate_all.sh" MOLCA
    echo ""
    echo ">> [molca] finished at " `date`
fi
# -> molcopa step: batch_aggregate_all.sh MOLCOPA (reference strategy $MOLCOPA_STRATEGY)
if has_step molcopa; then
    echo ""
    echo ">> [molcopa] aggregation of MOLCOPA $MOLCOPA_STRATEGY vs CCI HRLC at "  `date`
    # only $MOLCOPA_STRATEGY was compared in this comparison set, so it is the pack's reference (default N)
    PYTHON=python PROCESSING_ROOT=$DATA_ROOT REFERENCE_STRATEGY=$MOLCOPA_STRATEGY \
        bash "$COMPARATOR_DIR/batch_aggregate_all.sh" MOLCOPA
    echo ""
    echo ">> [molcopa] finished at " `date`
fi

# -> combined step: one pack with MOLCA and $MOLCOPA_STRATEGY as two strategies, verified and plotted
if has_step combined; then
    echo ""
    echo ">> [combined] CCI pack with MOLCA and $MOLCOPA_STRATEGY -> $PACK_DIR at "  `date`
    mkdir -p "$PACK_DIR"
    # --map_name MOLCOPA: column names expected by plot_cci_benchmark.py; MOLCA is the strategy 'MOLCA' (= N)
    python comparator/build_cci_benchmark_pack.py --base_dirs "${BASE_DIRS[@]}" \
        --legend "$LEGEND_CSV" --map_name MOLCOPA \
        --strategies MOLCA "$MOLCOPA_STRATEGY" --reference_strategy "$MOLCOPA_STRATEGY" \
        --comparison_set "$COMPARISON_SET" --out_dir "$PACK_DIR"
    if python comparator/verify_cci_benchmark_pack.py --base_dirs "${BASE_DIRS[@]}" --map_name MOLCOPA \
        --strategies MOLCA "$MOLCOPA_STRATEGY" --comparison_set "$COMPARISON_SET" --pack_dir "$PACK_DIR"; then
        python comparator/plot_cci_benchmark.py --pack_dir "$PACK_DIR"
    else
        echo ">> [ERROR] pack verification failed; figures are NOT generated. See the FAIL lines above."
    fi
    echo ""
    echo ">> [combined] finished at " `date`
fi

echo ""
echo ">> Finished at " `date`
