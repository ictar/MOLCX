: reduce workers 
set MOLCAP_MAX_WORKERS=1
: Download FNF for Siberia
python .\downloader.py -f "C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\Processing_and_data_descriptions\CCI_HRLC_data_collection\FNF\FNF_Siberia_download_links.csv" -o "D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products" -k "C:\Users\XU\Downloads\cci-hrlc-ph2-benchmarking-f54c633a7075.json"
: Download FNF for Amazon Extension
python .\downloader.py -f "C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\Processing_and_data_descriptions\CCI_HRLC_data_collection\FNF\FNF_Amazon_Extension_download_links.csv" -o "D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products" -k "C:\Users\XU\Downloads\cci-hrlc-ph2-benchmarking-f54c633a7075.json"
: Download FNF for Africa
python .\downloader.py -f "C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\Processing_and_data_descriptions\CCI_HRLC_data_collection\FNF\FNF_Africa_download_links.csv" -o "D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products" -k "C:\Users\XU\Downloads\cci-hrlc-ph2-benchmarking-f54c633a7075.json"

: Download DW for Siberia
python .\downloader.py -f "C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\Processing_and_data_descriptions\CCI_HRLC_data_collection\Dynamic World\DynamicWorld_Siberia_download_links.csv" -o "D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products" -k "C:\Users\XU\Downloads\cci-hrlc-ph2-benchmarking-f54c633a7075.json"
: Download DW for Amazon Extension
python .\downloader.py -f "C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\Processing_and_data_descriptions\CCI_HRLC_data_collection\Dynamic World\DynamicWorld_Amazon_Extension_download_links.csv" -o "D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products" -k "C:\Users\XU\Downloads\cci-hrlc-ph2-benchmarking-f54c633a7075.json"

: Download DW for Africa
python .\downloader.py -f "C:\Users\XU\OneDrive - Politecnico di Milano\CCI HRLC\Phase2\Processing_and_data_descriptions\CCI_HRLC_data_collection\Dynamic World\DynamicWorld_Africa_download_links.csv" -o "D:\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products" -k "C:\Users\XU\Downloads\cci-hrlc-ph2-benchmarking-f54c633a7075.json"