import os,sys, json
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from abc import ABC, abstractmethod
import ast
import requests
import json
import ee
from pyproj import CRS
import shutil
import time
from pathlib import Path
from urllib.parse import urlparse

import io

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload
from google.oauth2 import service_account

from utils.unarchive import extract_archive
from matcher.aoi_dataset_matcher import check_intersection
from config import consts

GEE_CLEAN_AFTER_DOWNLOAD = bool(os.environ.get('MOLCAP_GEE_CLEAN_AFTER_DOWNLOAD', True))
GEE_POLL_INTERVAL = int(os.environ.get('GEE_POLL_INTERVAL', 60))
CHUNK_SIZE = int(os.environ.get("MOLCAP_DOWNLOAD_CHUNK_SIZE", 8192))
DOWNLOAD_MAX_RETRIES = int(os.environ.get("MOLCAP_DOWNLOAD_MAX_RETRIES", 8))
DOWNLOAD_TIMEOUT = int(os.environ.get("MOLCAP_DOWNLOAD_TIMEOUT", 60))
GEE_TILE_SIZE = int(os.environ.get('GEE_TILE_SIZE', 5))

class DatasetDownloader(ABC):
    @abstractmethod
    def download(self, info: dict, dest_dir: str) -> str:
        pass
    
    @abstractmethod
    def is_exist(self, info: dict) -> bool:
        pass
    
class URLDownloader(DatasetDownloader):
    def _get_headers(self, info):
        # SET Headers IF PROVIDES
        headers = {}
        if info.get('request_headers'):
            #print(f"[DEBUG] env {info['request_headers']}: {os.environ.get(info['request_headers'])}")
            headers = json.loads(os.environ.get(info['request_headers']))
            
        #print(f"[DEBUG] Request Header: {headers}")
        return headers
        
    def get_filename_from_resp(self, url, info):
        # Extract filename from the Content-Disposition header if available
        headers = self._get_headers(info)
        response = requests.head(url, headers=headers)
        response.raise_for_status()
        content_disposition = response.headers.get('Content-Disposition')
        #print(f"[DEBUG] get filename using headers: {headers} result: {response.status_code} | {response.headers}")
        if content_disposition:
            # Split the header to find the part containing 'filename='
            if 'filename=' in content_disposition:
                filename = content_disposition.split('filename=')[-1].strip('";')
                return filename
        
        # Fallback: if no filename in headers, extract from the URL itself
        return os.path.basename(urlparse(url).path)

    def download(self, info:dict, dest_dir: str) -> str:
        """download data based on the given information

        Args:
            info (dict): it should contain an item with key "url"
            dest_dir (str): dir that holds the file
        """
        save_path = ""
        url = info.get('url', '')
        try:
            # extract the file name from the URL and set the local save path
            file_name = self.get_filename_from_resp(url, info)
            save_path = os.path.join(dest_dir, file_name)
            # check if the file already exists
            if os.path.exists(save_path):
                print(f"File {file_name} already exists. Skipping download.")
                return save_path

            part_path = save_path + ".part"
            print(f"Downloading {file_name} to {save_path}...")
            for i in range(DOWNLOAD_MAX_RETRIES):
                headers = self._get_headers(info)
                # resume from whatever a previous attempt managed to write
                offset = os.path.getsize(part_path) if os.path.exists(part_path) else 0
                if offset:
                    headers['Range'] = f'bytes={offset}-'
                try:
                    response = requests.get(url, headers=headers, stream=True, timeout=DOWNLOAD_TIMEOUT)
                    if response.status_code == 404:
                        print(f"Data does not exist: {url}")
                        return
                    if offset and response.status_code == 200:
                        # server ignored Range and restarted the body: drop the stale bytes
                        offset = 0
                    elif response.status_code not in (200, 206):
                        if i == DOWNLOAD_MAX_RETRIES - 1:
                            response.raise_for_status()
                        print(f"#{i} Get {response.status_code}, retry")
                        time.sleep(2 ** i)
                        continue

                    total = response.headers.get('Content-Length')
                    total = int(total) + offset if total else None
                    with open(part_path, 'ab' if offset else 'wb') as f:
                        for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                            f.write(chunk)

                    got = os.path.getsize(part_path)
                    if total and got < total:
                        raise IOError(f"incomplete: {got} of {total} bytes")

                    os.replace(part_path, save_path)
                    print(f"Download complete: {file_name}")
                    return save_path
                except (requests.exceptions.RequestException, IOError) as e:
                    # connection dropped mid-stream; .part is kept so the next try resumes
                    done = os.path.getsize(part_path) if os.path.exists(part_path) else 0
                    if i == DOWNLOAD_MAX_RETRIES - 1:
                        raise
                    print(f"#{i} {type(e).__name__}: {e}. Resuming from {done} bytes...")
                    time.sleep(2 ** i)
        except Exception as e:
            print(f"Failed to download {url}. Error: {e}")
            # keep the .part file: a later run resumes instead of starting over
            if save_path and os.path.exists(save_path):
                os.remove(save_path)
                print(f"Partial file removed: {save_path}")
 
    def is_exist(self, info: dict) -> bool:
        url = info['url']
        headers = self._get_headers(info)
        response = requests.head(url, headers=headers)
        if response.status_code != 200: return False
        return True
        
class URLUnArchiveDownloader(URLDownloader):
     def _bboxstr2coordrange(self, bboxstr):
         coords = None
         if isinstance(bboxstr, list):
             coords = bboxstr   
         else:
             coords = ast.literal_eval(bboxstr)
         # 将经纬度分开存储
         longitudes = [coord[0] for coord in coords]
         latitudes = [coord[1] for coord in coords]
        
         # 获取最小和最大经纬度
         min_lon = min(longitudes)
         max_lon = max(longitudes)
         min_lat = min(latitudes)
         max_lat = max(latitudes)
        
         return min_lon, min_lat, max_lon, max_lat
    
     def _unarchive(self, fpath):
         dest_dir = os.path.dirname(fpath)
         unarchive_dir = os.path.join(
            dest_dir,
            os.path.basename(fpath).split(".")[0]
         )
         if os.path.exists(unarchive_dir):
            print(f"{fpath} has already been extracted into {unarchive_dir}")
         else:
            print(f"Extract {fpath} into {unarchive_dir}...")
            if not extract_archive(fpath, unarchive_dir):
                print(f"Fail to extract {fpath} into {unarchive_dir}")
                return None
         return unarchive_dir
     
     def _filter(self, src_dir, dest_dir, bboxstr):
         ## from aoi to coord ranges
         coord_range = self._bboxstr2coordrange(bboxstr)
         region_crs = CRS.from_epsg(consts.DEFAULT_CRS_EPSG_CODE)
         intersecting_tifs, non_intersecting_tifs, total_coverage = check_intersection(src_dir, coord_range, region_crs)
         # mv used tifs to dest_dir
         for ele in intersecting_tifs:
            src_path = ele[0]
            # FIX in 20241009: to avoid the duplicated name in different folders, for example, the data in GHS_BU_S1
            tmp_parts = Path(src_path.replace(dest_dir, "")).parts
            if tmp_parts[0] in ('/', '\\'):
                tmp_parts = tmp_parts[2:]
            else:
                tmp_parts = tmp_parts[1:]
            new_name = "_".join(tmp_parts)
            dst_path = os.path.join(dest_dir, new_name)
            shutil.move(src_path, dst_path)
         print(f"Total {len(intersecting_tifs)} TIFs have been extracted to {dest_dir} with {total_coverage:.2f}% coverage")
         if len(intersecting_tifs) == 0:
             print(f"[WARNING] No intersecting tifs in {src_dir}!!!! Please check!!!!")
         return len(intersecting_tifs)
    
     def _download_from_url(self, info: dict, dest_dir: str) -> str:
         return super().download(info, dest_dir)
         
     def download(self, info: dict, dest_dir: str) -> str:
        save_path = super().download(info, dest_dir)
        if save_path is None:
            print(f"No archive downloaded for {info.get('url')}, nothing to extract.")
            return None
        # unarhive
        unarchive_dir = self._unarchive(save_path)
        if unarchive_dir is None: return None
        # filter those useful
        dest_dir = os.path.dirname(save_path)
        n_kept = self._filter(unarchive_dir, dest_dir, info['aoi'])
        # clean only when the filter actually salvaged tiles; otherwise keep the
        # extracted data so a 0-match (e.g. wrong AOI) is recoverable without re-download
        if n_kept:
            shutil.rmtree(unarchive_dir)
        else:
            print(f"[KEEP] 0 tiles matched AOI; leaving {unarchive_dir} in place for inspection. "
                  f"Check the AOI/tile grid before re-running.")
        #os.remove(save_path) #command to debug
        return None
        
class FTPDownloader(DatasetDownloader):
    def _get_headers(self, info):
        # SET Headers IF PROVIDES
        headers = {}
        if info.get('request_headers'):
            headers = json.loads(os.environ.get(info['request_headers'], ""))
            
        #print(f"Request Header: {headers}")
        return headers
    
    def is_exist(self, info: dict) -> bool:
        url = info['url']
        headers = self._get_headers(info)
        response = requests.head(url, headers=headers)
        if response.status_code != 200: return False
        return True
    
    def download(self, info:dict, dest_dir: str) -> str:
        """download data in FTP

        Args:
            info (dict): it should contain an item with key "url"
            dest_dir (str): _description_
        """        
        import ftplib
        url = info['url']
        ftp = ftplib.FTP(url.split("://")[1])
        ftp.login()
        # extract the file name from the URL and set the local save path
        file_name = os.path.basename(urlparse(url).path)
        save_path = os.path.join(dest_dir, file_name)
        with open(save_path, 'wb') as f:
            ftp.retrbinary(f"RETR {url.split('/')[-1]}", f.write)
        ftp.quit()
        
        return save_path
    
class GEEDownloader(DatasetDownloader):
    def __init__(self, key_path):
        super().__init__()
        self.g_key_path = key_path # path of authentication file (json file)
        self.drive_service = None
        
        self.init_google_service()
        
    def init_google_service(self):
        """Authenticate and initialize the Google service like Earth Engine using service account credential"""

        # For google earth engine
        # obtain the email of service account from authentication file
        service_account_email = json.load(open(self.g_key_path))['client_email']
        # authenticate using the credentials
        credentials = ee.ServiceAccountCredentials(service_account_email, self.g_key_path)
        # initialize the Earth Engine API
        ee.Initialize(credentials)
        print('GEE Initialized.')

        # For google drive
        SCOPES = ['https://www.googleapis.com/auth/drive']
        CREDENTIALS = service_account.Credentials.from_service_account_file(self.g_key_path, scopes=SCOPES)

        # Initialize Google Drive API client
        self.drive_service = build('drive', 'v3', credentials=CREDENTIALS)

    def make_sure_gdf_exist(self, fpath, parent_folder_id='root'):
        """Make sure the folder in google driver specified by 'fpath' exists"""
        folder_names = [name.strip() for name in fpath.strip('/').split('/') if name.strip()]
        current_folder_id = parent_folder_id

        for folder_name in folder_names:
            current_folder_id = self.create_folder_if_not_exists(folder_name, current_folder_id)

        return current_folder_id
    
    def create_folder_if_not_exists(self, folder_name, parent_folder_id):
        # CHECK IF FOLDER EXIST
        query = f"name='{folder_name}' and mimeType='application/vnd.google-apps.folder'"
        if parent_folder_id:
            query += f" and '{parent_folder_id}' in parents"
        
        # Query the folder
        results = self.drive_service.files().list(q=query, fields="files(id, name)").execute()
        items = results.get('files', [])
        if items:
            # If the folder exists, return its id
            return items[0]['id']
        else:
            # If the folder does not exist, create a new folder
            folder_metadata = {
                'name': folder_name,
                'mimeType': 'application/vnd.google-apps.folder',
                'parents': [parent_folder_id] if parent_folder_id else []
            }
            folder = self.drive_service.files().create(body=folder_metadata, fields='id').execute()
            print(f"Created folder '{folder_name}' with ID: {folder['id']}")
            return folder['id']
        
    # Search folder based on folder name
    def search_folders(self, folder_name):
        # search folder id based on folder name
        query = f"name='{folder_name}' and mimeType = 'application/vnd.google-apps.folder'"
        results = self.drive_service.files().list(q=query, spaces='drive', fields="files(id, name)").execute()
        print(f"Find folder by name {folder_name} results:", results)
        folders = results.get("files", [])
        if len(folders) == 0:
            print(f"The folder {folder_name} cannot be found.")
        return folders
    
    # Search files in specific folder
    def search_files(self, folder_name):
        folders = self.search_folders(folder_name)
        if len(folders) == 0: return
        files = []
        for folder in folders:
            folder_id = folder["id"]
            
            # search files under folder
            query = f"'{folder_id}' in parents"
            results = self.drive_service.files().list(q=query, spaces='drive', fields="files(id, name)").execute()
            print(f"Search files in {folder_name} results: {results}")
            items = results.get('files', [])
            if not items:
                print(f'No files found in folder {folder_name} with id={folder_id}')
                continue
            else:
                files.extend(items)
        return files
    
    # Download files in specific folder of google driver 
    def download_file_from_google_drive_folder(self, folder_name, dest_dir, fileNamePrefix=""):
        files = []
        items = self.search_files(folder_name)
        if items:
            for item in items:
                if (fileNamePrefix and item['name'].startswith(fileNamePrefix)) or not fileNamePrefix:
                    self.download_file_from_google_drive(item['id'], item['name'], dest_dir)
                    files.append(item)
        return files
        
    def download_file_from_google_drive(self, file_id, file_name, dest_dir):
        request = self.drive_service.files().get_media(fileId=file_id)
        with open(os.path.join(dest_dir, file_name), 'wb') as fh:
            downloader = MediaIoBaseDownload(fh, request)
            done = False
            while not done:
                status, done = downloader.next_chunk()
                print(f"Download {file_name} {int(status.progress() * 100)}%.")

    def _delete_files_from_google_drive_forever(self, files):
        for file in files:
            self.drive_service.files().delete(fileId=file['id']).execute()
    
    def _delete_folder_from_google_drive_forever(self, folder_name):
        folders = self.search_folders(folder_name)
        for folder in folders:
             self.drive_service.files().delete(fileId=folder['id']).execute()
        
    def is_exist(self, info: dict) -> bool:
        try:
            #print(f"the information we get: {info}") # for debug
            dataset_name = info['url']
            year = info['map_year']
            aoi = ee.Geometry.Polygon(coords=info['aoi'], proj=ee.Projection(consts.DEFAULT_CRS))
            
            # get the dataset from GEE
            if not ee.data._credentials or self.drive_service is None:
                self.init_google_service()
            ds = ee.ImageCollection(dataset_name).filterBounds(aoi).filter(ee.Filter.calendarRange(year, year, 'year'))
            num_images = ds.size().getInfo()
            #print(f"Number of images:", num_images)
            if num_images != 0: return True
        except Exception as e:
            print(f"Failed to check existing status {info}. Error: {e}")
        return False
        
    def _show_hist(self, aoi, image, band_name):
        # 1. Use frequencyHistogram to calculate the pixel counts per class
        hist_dict = image.select(band_name) \
            .reduceRegion(
                reducer=ee.Reducer.frequencyHistogram(),
                geometry=aoi,
                scale=10,
                maxPixels=1e13
            ) \
            .get(band_name) \
            .getInfo()

        # 2. print the histogram
        print("Category histogram:", hist_dict)
        
    def download(self, info:dict, dest_dir: str) -> str:
        """download data in GEE

        Args:
            info (dict): it should contain an item with key "url"
            dest_dir (str): _description_
        """
        try:
            print(f"the information we get: {info}") # for debug
            dataset_name = info['url']
            year = info['map_year']
            aoi = ee.Geometry.Polygon(coords=info['aoi'], proj=ee.Projection(consts.DEFAULT_CRS))
            gee_collection_extract_method = info['gee_collection_extract_method'].upper()
            scale = info['scale']
            file_name = "_".join(dataset_name.split('/')) + f"_{year}.tif"
            output_path = os.path.join(dest_dir, file_name)
            
            # check if the file already exists
            if not os.path.exists(output_path):
                # get the dataset from GEE
                if not ee.data._credentials or self.drive_service is None:
                    self.init_google_service()
                ds = ee.ImageCollection(dataset_name).filterBounds(aoi).filter(ee.Filter.calendarRange(year, year, 'year'))
                print(f"Number of images:", ds.size().getInfo())
                
                if "bands" in info: # get selected bands
                    ds = ds.select(info['bands'])
                # Print to check image id and bands
                print("First image bands:", ds.first().bandNames().getInfo())
                    
                compo_img = None
                if gee_collection_extract_method == 'MODE':
                    compo_img = ds.reduce(ee.Reducer.mode())
                elif gee_collection_extract_method == 'MEDIAN':
                    compo_img = ds.reduce(ee.Reducer.median())
                elif gee_collection_extract_method == 'MEAN':
                    compo_img = ds.reduce(ee.Reducer.mean())
                else:
                    compo_img = ds.first()
                compo_img = compo_img.rename("composition").clip(aoi)
                # check composition result
                print("Composition image bands:", compo_img.bandNames().getInfo())
                #self._show_hist(aoi, compo_img, "composition")

                projection = compo_img.projection().getInfo()
                    
                # create the folder if not exist
                folder_name = f"MOLCAP_Dataset/{int(time.time())}"
                #self.make_sure_gdf_exist(folder_name)
                # export image to Google Drive
                fileNamePrefix = f'{info["map_name"]}_{info["region"]}_{info["map_year"]}'
                #print(f"AOI Projection: {aoi.projection().getInfo()}\nImage Projection: {projection}\nExported Image Projection: {ds.double().projection().getInfo()}")
                task = ee.batch.Export.image.toDrive(
                    image=compo_img,
                    description=f'{info["map_name"]} image for region {info["region"]} in year {info["map_year"]}',
                    fileNamePrefix=fileNamePrefix,
                    scale=scale,
                    region=aoi,
                    crs=projection['crs'],
                    maxPixels=1e13,
                    folder=folder_name
                )

                task.start()
                
                print(f"Download GEE datast {file_name} (CRS={projection['crs']}) to Google Drive with fileNamePrefix {fileNamePrefix}, task started...")
                while task.active():
                    print(f"Waiting for the export task (fileNamePrefix {fileNamePrefix}) to complete...")
                    time.sleep(GEE_POLL_INTERVAL)

                task_status = task.status()
                print(f"Download GEE datast {file_name} to Google Drive with fileNamePrefix {fileNamePrefix}, task completed (status={task_status}). Now begin to download to local")

                # Download to local
                if task_status.get('state') != 'COMPLETED':
                    print(f'We cannot download because the export task is {task_status.get("state")}')
                else:
                    files = self.download_file_from_google_drive_folder(folder_name, dest_dir, fileNamePrefix)
                    if GEE_CLEAN_AFTER_DOWNLOAD:
                        self._delete_files_from_google_drive_forever(files)
                        self._delete_folder_from_google_drive_forever(folder_name)
                
            else:
                print(f"File {output_path} already exists. Skipping download.")
                
            return output_path
        except Exception as e:
            print(f"Failed to download {info}. Error: {e}")
        