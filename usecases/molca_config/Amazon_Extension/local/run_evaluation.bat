@echo off
setlocal enabledelayedexpansion

:: ================= Configuration Area =================
:: List all the years you want to run here, separated by spaces.
set "MOLCX_REGION=Amazon_Extension"
set "MOLCX_YEARS=2019 1990 1995 2000 2005 2010 2015 2024"

:: Windows paths config - modify these paths to match your local Windows directory setup
set "MOLCX_SCRIPT_HOME=C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\MOLCX"
set "MOLCX_VALSAMPLES_DIR=C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\validation\samples"
set "MOLCA_LEGEND_PATH=%MOLCX_SCRIPT_HOME%\config\MOLCA_legend.csv"
set "MOLCX_OUT_DIR=D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\MOLCX_processing"
:: ======================================================

echo 🚀 Start batch submitting jobs...
for %%Y in (%MOLCX_YEARS%) do (
    set "MOLCX_YEAR=%%Y"
    if "!MOLCX_YEAR!"=="2019" (
        set "MOLCX_RESULT_DIR=%MOLCX_OUT_DIR%\Static_products_processing\MOLCA\%MOLCX_REGION%_!MOLCX_YEAR!_UTM"
        set "SAMPLE_GPKG_PATH=%MOLCX_VALSAMPLES_DIR%\amazonia_static_area_!MOLCX_YEAR!_photointerpreted_UniTN_merged.gpkg"
        set "SAMPLE_GPKG_LAYER=amazonia_static_area_!MOLCX_YEAR!_photointerpreted_UniTN_merged"
    ) else (
        set "MOLCX_RESULT_DIR=%MOLCX_OUT_DIR%\Historic_products_processing\MOLCA\%MOLCX_REGION%_!MOLCX_YEAR!_UTM"
        set "SAMPLE_GPKG_PATH=%MOLCX_VALSAMPLES_DIR%\amazonia_historic_area_!MOLCX_YEAR!_photointerpreted_UniTN.gpkg"
        set "SAMPLE_GPKG_LAYER=amazonia_historic_area_!MOLCX_YEAR!_photointerpreted_UniTN"
    )

    echo ⏳ Evaluating MOLCA for Year: !MOLCX_YEAR!...
    echo    - Result Dir:  !MOLCX_RESULT_DIR!
    echo    - Sample GPKG: !SAMPLE_GPKG_PATH!
    echo    - Layer:       !SAMPLE_GPKG_LAYER!

    :: overall evaluate
    echo    - Overall Evaluation using stats.py...
    python "%MOLCX_SCRIPT_HOME%\validators\stats.py" --map_type molca --map_dir "!MOLCX_RESULT_DIR!\Tiffs" --map_pattern "MOLCA_*.tif" --out "!MOLCX_RESULT_DIR!\Stats\overall" --run_landscape_metrics

    :: evaluate based on sample points (uncomment if you want to run error_matrix comparison)
    :: python "%MOLCX_SCRIPT_HOME%\validators\error_matrix.py" --region %MOLCX_REGION% --legend "%MOLCA_LEGEND_PATH%" --phase 2 --raster_dir "!MOLCX_RESULT_DIR!\Tiffs" --sample_gpkg_path "!SAMPLE_GPKG_PATH!" --sample_gpkg_layer "!SAMPLE_GPKG_LAYER!" --out "!MOLCX_RESULT_DIR!\Validation"
)

echo ✅ All jobs submitted.
pause
