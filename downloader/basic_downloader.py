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

GEE_CLEAN_AFTER_DOWNLOAD = bool(os.environ.get('MOLCAP_GEE_CLEAN_AFTER_DOWNLOAD', False))
GEE_POLL_INTERVAL = int(os.environ.get('GEE_POLL_INTERVAL', 60))
CHUNK_SIZE = int(os.environ.get("MOLCAP_DOWNLOAD_CHUNK_SIZE", 8192))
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
        try:        
            url = info['url']
            # extract the file name from the URL and set the local save path
            file_name = self.get_filename_from_resp(url, info)
            save_path = os.path.join(dest_dir, file_name)
            # check if the file already exists
            if not os.path.exists(save_path):
                print(f"Downloading {file_name} to {save_path}...")
                for i in range(3):
                    headers = self._get_headers(info)
                    response = requests.get(url, headers=headers, stream=True)
                    if response.status_code == 200:
                        with open(save_path, 'wb') as f:
                            for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                                f.write(chunk)
                        print(f"Download complete: {file_name}")
                        break
                    elif response.status_code == 404:
                        print("Data does not exist: {url}")
                        return
                    elif i == 2: # last try
                        response.raise_for_status()
                    print(f"#{i} Get {response.status_code}, retry")
                    time.sleep(i**2)
            else:
                print(f"File {file_name} already exists. Skipping download.")
                
            return save_path
        except Exception as e:
            print(f"Failed to download {url}. Error: {e}")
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
    
     def _download_from_url(self, info: dict, dest_dir: str) -> str:
         return super().download(info, dest_dir)
         
     def download(self, info: dict, dest_dir: str) -> str:
        save_path = super().download(info, dest_dir)
        # unarhive
        unarchive_dir = self._unarchive(save_path)
        if unarchive_dir is None: return None
        # filter those useful
        dest_dir = os.path.dirname(save_path)
        self._filter(unarchive_dir, dest_dir, info['aoi'])
        # clean
        shutil.rmtree(unarchive_dir)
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
        self.g_key_path = key_path
        self.drive_service = None
        
        self.init_google_service()
        
    def init_google_service(self):
        """Authenticate and initialize the Google service like Earth Engine using service account credential"""
        # 服务账号密钥文件的路径（即之前下载的 .json 文件）

        # For google earth engine
        # 从 .json 文件中获取服务账号邮箱
        service_account_email = json.load(open(self.g_key_path))['client_email']
        # 使用服务账号凭证进行认证
        credentials = ee.ServiceAccountCredentials(service_account_email, self.g_key_path)
        # 使用服务账号凭证初始化 Earth Engine API
        ee.Initialize(credentials)
        print('GEE Initialized.')

        # For google drive
        SCOPES = ['https://www.googleapis.com/auth/drive']
        CREDENTIALS = service_account.Credentials.from_service_account_file(self.g_key_path, scopes=SCOPES)

        # 初始化 Google Drive API 客户端
        self.drive_service = build('drive', 'v3', credentials=CREDENTIALS)

    # 确保GOOGLE DRIVE文件夹存在
    def make_sure_gdf_exist(self, fpath, parent_folder_id='root'):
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
        
        # 执行查询
        results = self.drive_service.files().list(q=query, fields="files(id, name)").execute()
        items = results.get('files', [])
        if items:
            # 如果文件夹存在，则返回其ID
            return items[0]['id']
        else:
            # 如果文件夹不存在，创建一个新的文件夹
            folder_metadata = {
                'name': folder_name,
                'mimeType': 'application/vnd.google-apps.folder',
                'parents': [parent_folder_id] if parent_folder_id else []
            }
            folder = self.drive_service.files().create(body=folder_metadata, fields='id').execute()
            print(f"Created folder '{folder_name}' with ID: {folder['id']}")
            return folder['id']
        
    # 查询目录
    def search_folders(self, folder_name):
        # search folder id based on folder name
        query = f"name='{folder_name}' and mimeType = 'application/vnd.google-apps.folder'"
        results = self.drive_service.files().list(q=query, spaces='drive', fields="files(id, name)").execute()
        print(f"Find folder by name {folder_name} results:", results)
        folders = results.get("files", [])
        if len(folders) == 0:
            print(f"The folder {folder_name} cannot be found.")
        return folders
    
    # 查询文件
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
        
    def _export_tile(self, image, aoi, info, projection, scale, folder_name, dest_dir,tile_size=GEE_TILE_SIZE, check_interval=GEE_POLL_INTERVAL):
        """
        将大的 AOI 区域按 tile_size 度数分块，并依次导出每个 tile。

        Parameters:
            image (ee.Image): 要导出的影像
            aoi (ee.Geometry): 需要导出的总区域
            info (dict): 包含 map_name, region, map_year 信息的字典
            projection (dict): 包含 'crs' 和 'transform' 的字典
            scale (float): 分辨率（米）
            folder_name (str): Drive 导出文件夹
            tile_size (float): 每个 tile 的大小（经纬度单位，默认 1.0 度）
            check_interval (int): 检查任务状态的间隔时间（秒）
        """
        # 获取 bounding box 范围
        bounds = aoi.bounds().coordinates().get(0).getInfo()
        lons = [pt[0] for pt in bounds]
        lats = [pt[1] for pt in bounds]
        lon_min, lon_max = min(lons), max(lons)
        lat_min, lat_max = min(lats), max(lats)
        print(f"[DEBUG] Long range: {lon_min} - {lon_max}; lat range: {lat_min} - {lat_max}; tile size={tile_size}; tile number = {(lon_max-lon_min)*(lat_max-lat_min)//(tile_size**2)}")

        # 遍历所有 tile
        tasks = []
        tile_index = 0
        lat = lat_min
        print(f"Begin to export files to googld drive folder: {folder_name}")
        while lat < lat_max:
            lon = lon_min
            while lon < lon_max:
                tile_geom = ee.Geometry.Rectangle([lon, lat, min(lon+tile_size, lon_max), min(lat+tile_size, lat_max)])
                tile_geom = tile_geom.intersection(aoi, 1)  # 保证 tile 不超过 AOI

                fileNamePrefix = f'{info["map_name"]}_{info["region"]}_{info["map_year"]}_tile_{tile_index}'
                print(f"[DEBUG] Show {fileNamePrefix}. Info: {tile_geom.getInfo()}; Type: {tile_geom.type().getInfo()}")
                #self._show_hist(tile_geom, image.clip(tile_geom), "composition")

                task = ee.batch.Export.image.toDrive(
                    image=image.clip(tile_geom),
                    description=f'{info["map_name"]} image for region {info["region"]} in year {info["map_year"]} - tile {tile_index}',
                    fileNamePrefix=fileNamePrefix,
                    scale=scale,
                    region=tile_geom,
                    crs=projection['crs'],
                    maxPixels=1e13,
                    folder=folder_name
                )

                task.start()
                print(f"Started export task for tile {tile_index}: {fileNamePrefix}")
                tasks.append((fileNamePrefix, task))
                tile_index += 1
                lon += tile_size
            lat += tile_size
        
        print(f"\n⏳ {len(tasks)} tasks are started, begin to track the status...\n")
        # 追踪所有任务状态直到全部结束
        while True:
            completed, running, failed = 0, 0, 0
            for fileNamePrefix, task in tasks:
                task_status = task.status()
                if task_status.get('state') in ['READY', 'RUNNING']:
                    running += 1
                elif task_status.get('state') == 'COMPLETED':
                    completed += 1
                elif task_status.get('state') == 'FAILED':
                    failed += 1

            print(f"Processing: ✅ {completed} completed, ⌛ {running} running, ❌ {failed} failed")
            if running == 0:
                print("\n🎉 所有导出任务已完成！")
                break
            time.sleep(check_interval)
        # begin to fetch to local
        to_remove_fiels = []
        for fileNamePrefix, task in tasks:
            files = self.download_file_from_google_drive_folder(folder_name, dest_dir, fileNamePrefix)
            to_remove_fiels.extend(files)
        # clear
        if GEE_CLEAN_AFTER_DOWNLOAD:
            self._delete_files_from_google_drive_forever(to_remove_fiels)
            self._delete_folder_from_google_drive_forever(folder_name)
            
    def _show_hist(self, aoi, image, band_name):
        # 1. 使用 frequencyHistogram 统计每个类别的像元数
        hist_dict = image.select(band_name) \
            .reduceRegion(
                reducer=ee.Reducer.frequencyHistogram(),
                geometry=aoi,
                scale=10,
                maxPixels=1e13
            ) \
            .get(band_name) \
            .getInfo()

        # 2. 输出直方图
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
                # 查看图像 ID 和band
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
                # 检查结果
                print("Composition image bands:", compo_img.bandNames().getInfo())
                #self._show_hist(aoi, compo_img, "composition")

                projection = compo_img.projection().getInfo()
                    
                # create the folder if not exist
                folder_name = f"MOLCAP_Dataset/{int(time.time())}"
                #self.make_sure_gdf_exist(folder_name)
                # export image to Google Drive
                #print(f"AOI Projection: {aoi.projection().getInfo()}\nImage Projection: {projection}\nExported Image Projection: {ds.double().projection().getInfo()}")
                self._export_tile(
                    image = compo_img,
                    aoi = aoi,
                    info = info,
                    projection=projection,
                    scale=scale,  # 分辨率 (米)
                    folder_name=folder_name,
                    dest_dir=dest_dir
                )
            else:
                print(f"File {output_path} already exists. Skipping download.")
                
            return output_path
        except Exception as e:
            print(f"Failed to download {info}. Error: {e}")
        