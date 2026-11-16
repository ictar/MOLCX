#!/bin/bash
#SBATCH --job-name=benchmark_cci_molca_mix
#SBATCH --output=benchmark_cci_molca_mix_job_%J.out # default slurm-<jobid>.out
#SBATCH --error=benchmark_cci_molca_mix_job_%J.err # default slurm-<jobid>.out
#SBATCH --time=23:59:59 # up to 24h
#SBATCH --account=IscrC_HSIGFM_0
#SBATCH --nodes=1 # 1 node
#SBATCH --partition=dcgp_usr_prod
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=32 # >= WORKERS x TILE_WORKERS; memory is usually allocated per CPU
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=qiongjie.xu@polimi.it

# Compare ESA CCI HRLC ph2 with MOLCA (= MOLCOPA N) and the MOLCOPA mix map (MixOAMajor_3_067), on every tile
# that has both a CCI and a MOLCA / MOLCOPA raster (TILES=all) or on the benchmark tiles only (TILES=benchmark).
# Outputs go to the comparison set $COMPARISON_SET (default cci_ph2_cycle2), never to benchmark_tiles unless TILES=benchmark:
#   compare_molca    comparator.py per tile: MOLCA vs CCI HRLC, next to the products
#   compare_molcopa  comparator.py per tile: MOLCOPA $MOLCOPA_STRATEGY vs CCI HRLC, next to the products
#                    (both in <Region>_<Year>_UTM/Comparison/$COMPARISON_SET/; "compare" = both, one after the other)
#   molca     batch_aggregate_all.sh MOLCA -> $DATA_ROOT/comparison_summary/MOLCA/$COMPARISON_SET/
#   molcopa   batch_aggregate_all.sh MOLCOPA (reference strategy $MOLCOPA_STRATEGY)
#             -> $DATA_ROOT/comparison_summary/MOLCOPA/$COMPARISON_SET/
#   combined  one pack with MOLCA and $MOLCOPA_STRATEGY as two strategies, verified and plotted
#             -> $DATA_ROOT/comparison_summary/MOLCA_vs_$MOLCOPA_STRATEGY/$COMPARISON_SET/cci_benchmark_pack/
#   maps      batch_generate_maps.sh: one folium map per <Region>_<Year>_UTM and product (aggregated_results/
#             benchmark_map.html) and one dashboard with MOLCA and MOLCOPA
#             -> $DATA_ROOT/comparison_summary/MOLCA_vs_$MOLCOPA_STRATEGY/$COMPARISON_SET/super_dashboard.html
#   gpkg      batch_export_gpkg.sh: one GeoPackage per <Region>_<Year>_UTM and product, plus one with both
#             -> $DATA_ROOT/comparison_summary/MOLCA_vs_$MOLCOPA_STRATEGY/$COMPARISON_SET/benchmark_results.gpkg
#
# CCI HRLC: products_ph2_cycle2_v1, of which only Siberia 2019 (static, HRLC10) is available for now, so by
# default only Siberia 2019 is compared. Set SKIP_REGIONS / SKIP_YEARS to an empty value to run everything.
#
# Options (sbatch --export=ALL,NAME=value,... comparator/benchmark_cci_molca_mix.slurm):
#   SKIP_YEARS="1990 1995"     years to skip (default: every year except 2019; empty = none)
#   SKIP_REGIONS="Amazon"      regions to skip: Amazon Siberia Africa (default: "Amazon Africa"; empty = none)
#   STEPS="combined"           steps to run (default: "compare molca molcopa combined maps gpkg"); compare_molca and
#                              compare_molcopa run one compare only, so the two can be separate jobs at the same time
#   COMPARISON_SET=...         output sub-folder of Comparison/ and comparison_summary/ (default cci_ph2_cycle2)
#   TILES=benchmark            compare the benchmark tiles only (default: all tiles with both rasters)
#   OVERWRITE=1                recompute every tile (default: resume, the tiles with <TID>.done are skipped)
#   CHECK_COMPLETE=0           aggregate without checking that every compared tile has its <TID>.done
#   TILE_WORKERS=8             tiles compared at the same time inside one comparator.py, one process each (default 8)
#   WORKERS=1                  region/year folders compared at the same time (default 1); total processes =
#                              WORKERS x TILE_WORKERS, keep it <= --cpus-per-task and check the memory (seff <jobid>)
#   SAVE_SVG=0                 save only the PNG of the per-tile comparison figure, not the (large, slow) SVG (default 1)
#
# Resume: comparator.py writes <TID>.done next to the outputs once a tile is complete. After a timeout or scancel,
# resubmit the same job: finished tiles are skipped, a tile cut half-way is redone from scratch. Before the
# aggregation steps, the job stops if a tile in $COMPARISON_SET has outputs but no <TID>.done (partial results).
#   MOLCOPA_STRATEGY=...       MOLCOPA map compared together with MOLCA (default MixOAMajor_3_067)
#   CCI_PRODUCTS_DIR=...       CCI HRLC product folder (default: $DATA_ROOT/CCI_products/products_ph2_cycle2_v1)
#   CCI_DIR_TEMPLATE=...       its layout per region/year, placeholders {products} {area} {res} {year}
#                              (default: cycle 2 static, '{products}/{area}/static/v2.1/geotiff/{res}/tiles/{year}';
#                              cycle 1: '{products}/{res}/{area}/{year}')
# Examples:
#   sbatch comparator/benchmark_cci_molca_mix.slurm                       # Siberia 2019
#   sbatch --export=ALL,SKIP_REGIONS=,SKIP_YEARS= comparator/benchmark_cci_molca_mix.slurm   # all regions and years
#   # the two compares as two jobs at the same time, then the aggregation once both succeeded:
#   J1=$(sbatch --parsable --export=ALL,STEPS=compare_molca comparator/benchmark_cci_molca_mix.slurm)
#   J2=$(sbatch --parsable --export=ALL,STEPS=compare_molcopa comparator/benchmark_cci_molca_mix.slurm)
#   sbatch --dependency=afterok:$J1:$J2 --export=ALL,STEPS="molca molcopa combined" comparator/benchmark_cci_molca_mix.slurm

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
export LEGEND_CSV=$MOLCX_SCRIPT_HOME/config/MOLCA_legend_color.csv

# ${VAR-default}: the default only when unset, so an empty value (SKIP_YEARS=) means "skip nothing"
SKIP_YEARS=${SKIP_YEARS-"1990 1995 2000 2005 2010 2015 2024"}
SKIP_REGIONS=${SKIP_REGIONS-"Amazon Africa"}
STEPS=${STEPS:-"compare molca molcopa combined maps gpkg"}
WORKERS=${WORKERS:-1}
TILE_WORKERS=${TILE_WORKERS:-8}
SAVE_SVG=${SAVE_SVG:-1}
MOLCOPA_STRATEGY=${MOLCOPA_STRATEGY:-MixOAMajor_3_067}
export COMPARISON_SET=${COMPARISON_SET:-cci_ph2_cycle2}  # read by the compare scripts and batch_aggregate_all.sh
TILES=${TILES:-all}
TILE_FLAG=""
[ "$TILES" = "all" ] && TILE_FLAG="--all-tiles"
OVERWRITE=${OVERWRITE:-0}
[ "$OVERWRITE" = "1" ] && TILE_FLAG="$TILE_FLAG --overwrite"
CHECK_COMPLETE=${CHECK_COMPLETE:-1}
export MOLCA_COMPARE_WORKERS=$WORKERS
export MOLCOPA_COMPARE_WORKERS=$WORKERS
export COMPARATOR_TILE_WORKERS=$TILE_WORKERS   # read by comparator.py (--tile_workers default)
export COMPARATOR_SAVE_SVG=$SAVE_SVG
# one thread per process: the parallelism comes from the tile workers, not from numpy / BLAS / GDAL threads
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 GDAL_NUM_THREADS=1
export MPLBACKEND=Agg

COMPARATOR_DIR=$MOLCX_SCRIPT_HOME/validators/scripts/comparator
BASE_DIRS=(
    "$DATA_ROOT/Historic_products_processing/MOLCA"
    "$DATA_ROOT/Static_products_processing/MOLCA"
    "$DATA_ROOT/Historic_products_processing/MOLCOPA"
    "$DATA_ROOT/Static_products_processing/MOLCOPA"
)
SUMMARY_DIR=$DATA_ROOT/comparison_summary/MOLCA_vs_${MOLCOPA_STRATEGY}/${COMPARISON_SET}
PACK_DIR=$SUMMARY_DIR/cci_benchmark_pack

has_step() { [[ " $STEPS " == *" $1 "* ]]; }
# "compare" = compare_molca + compare_molcopa
run_compare_molca()   { has_step compare || has_step compare_molca; }
run_compare_molcopa() { has_step compare || has_step compare_molcopa; }

python --version
# print the environment variables that are used by the scripts, for logging
echo "Steps: $STEPS | skip years: '${SKIP_YEARS}' | skip regions: '${SKIP_REGIONS}' | workers: $WORKERS x tile workers: $TILE_WORKERS (CPUs: ${SLURM_CPUS_PER_TASK:-?}) | SVG: $SAVE_SVG | MOLCOPA strategy: $MOLCOPA_STRATEGY"
echo "CCI: $CCI_PRODUCTS_DIR, layout $CCI_DIR_TEMPLATE"
if [ -n "$SLURM_CPUS_PER_TASK" ] && [ $((WORKERS * TILE_WORKERS)) -gt "$SLURM_CPUS_PER_TASK" ]; then
    echo ">> [WARNING] WORKERS x TILE_WORKERS = $((WORKERS * TILE_WORKERS)) processes > $SLURM_CPUS_PER_TASK CPUs"
fi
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
if [ $missing -ne 0 ] && { run_compare_molca || run_compare_molcopa; }; then
    echo ">> [ERROR] missing inputs, see above."
    exit 1
fi
if ! head -1 "$LEGEND_CSV" | tr -d '\r' | tr ',' '\n' | grep -qx "Color"; then
    echo ">> [ERROR] $LEGEND_CSV has no 'Color' column (needed by comparator.py); use config/MOLCA_legend_color.csv"; exit 1
fi
if { has_step maps || has_step gpkg; } && ! python -c "import folium, mgrs, geopandas" 2>/dev/null; then
    echo ">> [ERROR] the maps / gpkg steps need folium, mgrs and geopandas: pip install folium mgrs (in $CONDA_DEFAULT_ENV)"; exit 1
fi

cd "$MOLCX_SCRIPT_HOME/validators/scripts"

# Run the steps
# -> compare steps: comparator.py per tile, next to the products
#    $SKIP_REGIONS / $SKIP_YEARS unquoted on purpose: empty -> the flag without values (= skip nothing)
if run_compare_molca; then
    echo ""
    echo ">> [compare_molca] MOLCA vs CCI HRLC at " `date`
    python -u comparator/batch_compare_molca_ph2_esa_cci_benchmarking.py \
        --skip-regions $SKIP_REGIONS --skip-years $SKIP_YEARS $TILE_FLAG
    echo ""
    echo ">> [compare_molca] finished at " `date`
fi
if run_compare_molcopa; then
    echo ""
    echo ">> [compare_molcopa] MOLCOPA $MOLCOPA_STRATEGY vs CCI HRLC at "  `date`
    python -u comparator/batch_compare_molcopa_ph2_esa_cci_benchmarking.py \
        --skip-regions $SKIP_REGIONS --skip-years $SKIP_YEARS --strategies "$MOLCOPA_STRATEGY" $TILE_FLAG
    echo ""
    echo ">> [compare_molcopa] finished at " `date`
fi

# -> before any aggregation: no partial tile in $COMPARISON_SET (outputs without <TID>.done, e.g. after a timeout)
incomplete_tiles() {
    for base in "${BASE_DIRS[@]}"; do
        [ -d "$base" ] && find "$base" -type f -name "*.csv" -path "*_UTM/Comparison/$COMPARISON_SET/compare_*/*"
    done | while read -r f; do
        tid=$(basename "$f" | grep -oE '_[0-9]{2}[A-Z]{3}_' | head -1 | tr -d _)
        [ -n "$tid" ] && [ ! -e "$(dirname "$f")/$tid.done" ] && echo "$(dirname "$f")  $tid"
    done | sort -u
}
if [ "$CHECK_COMPLETE" = "1" ] && { has_step molca || has_step molcopa || has_step combined || has_step maps || has_step gpkg; }; then
    partial=$(incomplete_tiles)
    if [ -n "$partial" ]; then
        echo ""
        echo ">> [ERROR] tiles with outputs but no <TID>.done in '$COMPARISON_SET' (interrupted or failed); resubmit the"
        echo "   compare step(s) to finish them, or set CHECK_COMPLETE=0 to aggregate anyway:"
        echo "$partial" | sed 's/^/     /'
        exit 1
    fi
    echo ">> [check] every compared tile in '$COMPARISON_SET' is complete"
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

# -> maps step: folium map per region/year and product, and one dashboard with MOLCA and MOLCOPA
if has_step maps; then
    echo ""
    echo ">> [maps] folium maps of MOLCA and MOLCOPA -> $SUMMARY_DIR/super_dashboard.html at " `date`
    PYTHON=python PROCESSING_ROOT=$DATA_ROOT PRODUCTS="MOLCA MOLCOPA" \
        OUTPUT_DASHBOARD=$SUMMARY_DIR/super_dashboard.html bash comparator/batch_generate_maps.sh
    echo ">> [maps] finished at " `date`
fi

# -> gpkg step: GeoPackage per region/year and product, and one with MOLCA and MOLCOPA side by side
if has_step gpkg; then
    echo ""
    echo ">> [gpkg] GeoPackages of MOLCA and MOLCOPA -> $SUMMARY_DIR/benchmark_results.gpkg at " `date`
    PYTHON=python PROCESSING_ROOT=$DATA_ROOT PRODUCTS="MOLCA MOLCOPA" \
        COMBINED_GPKG=$SUMMARY_DIR/benchmark_results.gpkg bash comparator/batch_export_gpkg.sh \
        || echo ">> [ERROR] GPKG export failed for some folders, see above"
    echo ">> [gpkg] finished at " `date`
fi

echo ""
echo ">> Finished at " `date`
