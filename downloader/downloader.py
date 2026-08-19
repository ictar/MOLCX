import os,sys, json
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
import pandas as pd
import ast
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor, wait
from utils.path import make_sure_dir_exist
from basic_downloader import *
from customer_downloader import *

# get from environment variables or default
MAX_WORKERS = int(os.environ.get("MOLCAP_MAX_WORKERS", 5))
# download type
DTYPE_URL = 'URL'
DTYPE_URL_UNARCHIVE = 'URL_UNARCHIVE'
DTYPE_GEE = 'GEE'
DTYPE_GLC_FCS30D = 'GLC_FCS30D'
DTYPE_COPERNICUSCDSE_ODATA = 'CDSE-ODATA'
DTYPE_COPERNICUSCDSE_S3 = 'CDSE-S3'
    
class DatasetFactory:
    def __init__(self, gee_serice_account_key_path):
        self.gee_serice_account_key_path = gee_serice_account_key_path

    def create_downloader(self, info: dict) -> DatasetDownloader:
        """choose the downloading method according to the given info

        Args:
            info (dict): the configuration of this downloader

        Returns:
            DatasetDownloader: _description_
        """
        url, dtype = info['url'], info['type'].upper()
        dtype = dtype.strip()
        if dtype == DTYPE_GEE:
            return GEEDownloader(self.gee_serice_account_key_path)
        elif dtype == DTYPE_URL_UNARCHIVE:
            return URLUnArchiveDownloader()
        elif dtype == DTYPE_URL:
            if url.startswith("ftp://"):
                return FTPDownloader()
            elif url.startswith("http://") or url.startswith("https://"):
                return URLDownloader()
            else:
                raise ValueError(f"Unsupported URL scheme: {url}")
        elif dtype == DTYPE_GLC_FCS30D:
            return GLCFCS30DDownloader()
        elif dtype == DTYPE_COPERNICUSCDSE_ODATA:
            return CopernicusCDSEDownloader()
        elif dtype == DTYPE_COPERNICUSCDSE_S3:
            access_key, secret_key = os.environ.get(info['access_key_env'], ''), os.environ.get(info['secret_key_env'], '')
            return CopernicusCDSES3Downloader(access_key, secret_key)
        else:
            raise ValueError(f"Unsupported downloader type: {dtype}")
    
class BatchDownloader:
    def __init__(self, factory: DatasetFactory):
        self.factory = factory
        
    def load_dataset_from_csv(self, csv_file):
        df = pd.read_csv(csv_file)
        for _, row in df.iterrows():
            data = dict(row)
            data.update({
                "type": row['type'].upper(),
                'aoi': ast.literal_eval(row['aoi']) if 'aoi' in row and not pd.isna(row['aoi']) else None,
                'gee_collection_extract_method': row['gee_collection_extract_method'] if 'gee_collection_extract_method' in row else '',
                'scale': row['scale'] if 'scale' in row else 0,
            })
            if 'bands' in data and data['bands']:
                data['bands'] = ast.literal_eval(data['bands'])
            yield data
            
    def download_by_csv(self, csv_file: str, base_dest_dir: str, dest_dir_generator) -> None:
        make_sure_dir_exist(base_dest_dir)
        # url -> (row, save_path), populated once the FIRST download for that url completes
        duplicate_download_urls = {}
        # url -> Lock. Rows sharing a url serialize on this lock so a second (or third...)
        # row for the same url waits for the in-flight download instead of racing to start
        # its own — the previous dict-only check raced under ThreadPoolExecutor concurrency
        # (e.g. GLC_FCS30D's 8 years all sharing 6 band-zips): by the time a later row checked
        # the dict, the first download was often still in-flight, so the dict looked empty
        # and every row re-downloaded independently.
        url_locks = {}
        url_locks_guard = threading.Lock()  # protects creation of per-url locks above
        fail_downloaded = set()

        def get_url_lock(url):
            with url_locks_guard:
                if url not in url_locks:
                    url_locks[url] = threading.Lock()
                return url_locks[url]

        def process_row(row, dest_dir):
            row_type = row['type'].upper()
            dedup_eligible = row_type in (DTYPE_URL, DTYPE_GLC_FCS30D)
            url = row['url']
            lock = get_url_lock(url) if dedup_eligible else None

            if lock:
                lock.acquire()
            try:
                if dedup_eligible and url in duplicate_download_urls:
                    source_path = duplicate_download_urls[url][-1]
                    print(f"We have {url} which already downloaded and saved to {source_path}. Copy to {dest_dir} avoid duplicating downloading.")
                    dest_path = os.path.join(dest_dir, os.path.basename(source_path))
                    shutil.copyfile(source_path, dest_path)
                    if row_type == DTYPE_GLC_FCS30D:
                        # the zip is copied in, but extract/year-filter/AOI-filter still need to
                        # run for this row's own dest_dir since that part is per-year
                        row = dict(row)
                        row['_prefetched_zip'] = dest_path
                        downloader = self.factory.create_downloader(row)
                        downloader.download(row, dest_dir)
                    return

                downloader = self.factory.create_downloader(row)
                try:
                    save_path = downloader.download(row, dest_dir)
                except Exception as e:
                    print(f"Download task raised for {url}: {e}")
                    fail_downloaded.add(url)
                    return

                if save_path is None:
                    # URL_UNARCHIVE returns None on success, so only plain URL rows
                    # can treat a missing path as a failure
                    if row_type == DTYPE_URL:
                        fail_downloaded.add(url)
                    return

                if dedup_eligible:
                    duplicate_download_urls[url] = (row, save_path)
            finally:
                if lock:
                    lock.release()

        all_task = []
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            for row in self.load_dataset_from_csv(csv_file):
                dest_dir = dest_dir_generator(base_dest_dir, row)
                # copy the csv file to the dest_dir if this file does not exist
                if not os.path.exists(os.path.join(dest_dir, os.path.basename(csv_file))):
                    shutil.copyfile(csv_file, os.path.join(dest_dir, os.path.basename(csv_file)))
                future = executor.submit(process_row, row, dest_dir)
                all_task.append(future)

            # wait all thread to be done
            wait(all_task)
        
        if fail_downloaded: print(f"Fail downloaded urls based on csv file {csv_file}\n", "\n".join(fail_downloaded))
        return {csv_file: list(fail_downloaded)}
 
    def is_exist_by_csv(self, csv_file: str) -> None:
        res = {}
        for row in self.load_dataset_from_csv(csv_file):
            # schedule the download task
            res[ str(row)] = downloader = self.factory.create_downloader(row)
            downloader.is_exist(row)
        return res
        
def default_dest_dir_generator(dir, row):
    """create the directory structure based on a csv record"""
    region = row['region']
    year = row['year']
    map_name, map_year = row['map_name'], row['map_year']
    dir_path = os.path.join(dir, region, str(year), f'{map_name}_{map_year}')
    make_sure_dir_exist(dir_path)
    return dir_path
     
import getopt
def main(argv):
    csv_dir, csv_file = r"", r""
    dest_dir = r""
    gee_serice_account_key_path = r""
    
    # parse params
    USAGE = "downloader.py -d <input_dir> -o <output_dir> -k <gee_serice_account_key_path>"
    try:
        opts, args = getopt.getopt(argv, "hd:f:o:k:", ["input_dir=", "input_file=", "output_dir=", "gee_key="])
        #print(opts, '\n', args)
    except getopt.GetoptError:
        print(USAGE)
        sys.exit(2)
    for opt, arg in opts:
        if opt == '-h':
            print(USAGE)
            sys.exit()
        elif opt in ("-d", "--input_dir"):
            csv_dir = arg
        elif opt in ("-f", "--input_file"):
            csv_file = arg
        elif opt in ("-o", "--output_dir"):
            dest_dir = arg
        elif opt in ("-k", "--gee_key"):
            gee_serice_account_key_path = arg
    print(f"[Arguments] input_dir={csv_dir} | input_file={csv_file} | output_dir={dest_dir} | gee_key={gee_serice_account_key_path}")
    
    if not ((csv_dir == "") ^ (csv_file == "")):
        print("Args 'input_dir' and 'input_file' must provide one and only one")
        sys.exit(2)
    
    # let's work!
    print(f"[Downloader Configuration]\nCHUNK_SIZE = {CHUNK_SIZE}\nMAX_WORKERS = {MAX_WORKERS}")
    factory = DatasetFactory(gee_serice_account_key_path)
    downloader = BatchDownloader(factory)
    fail_results = {}
    if csv_dir:
        for f in os.listdir(csv_dir):
            print("Handle csv file:", f)
            fp = os.path.join(csv_dir, f)
            if os.path.isfile(fp) and fp.endswith(".csv"):
                print(f"Begin to handle {fp}....")
                csv_file = fp
                result = downloader.download_by_csv(csv_file, dest_dir, default_dest_dir_generator)
                fail_results.update(result)
    else:
        print(f"Begin to handle {csv_file}....")
        result = downloader.download_by_csv(csv_file, dest_dir, default_dest_dir_generator)
        fail_results.update(result)
    # save
    with open("fail_downloaded.json", "w") as f:
        json.dump(fail_results, f, indent=4)
        print(f"Fail downloaded results have been saved to fail_downloaded.json. Please check it.")
        
if __name__ == '__main__':
    main(sys.argv[1:])