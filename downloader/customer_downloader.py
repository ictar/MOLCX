import os, shutil
import requests
import netrc
from typing import Tuple
from basic_downloader import URLUnArchiveDownloader, DatasetDownloader

# Downloader for GLC_FCS30D
class GLCFCS30DDownloader(URLUnArchiveDownloader):
    def download(self, info: dict, dest_dir: str) -> str:
        # a prior row already downloaded (and this row's caller already copied in) the
        # same band-zip; skip the network fetch and just extract/filter this row's copy
        save_path = info.get('_prefetched_zip') or self._download_from_url(info, dest_dir)
        if save_path is None:
            print(f"No downloaded for {info}!!!")
            return None
        # unarhive
        unarchive_dir = self._unarchive(save_path)
        if unarchive_dir is None: return None
        # filter correct year
        prefix = "GLC_FCS30_19852000_5yearsMap" if info['map_year'] in (1985,1990,1995) else "GLC_FCS30D_20002022"
        for root, dirs, files in os.walk(unarchive_dir):
            for file in files:
                if not file.startswith(prefix):
                    os.remove(os.path.join(root, file))
        # filter those useful
        dest_dir = os.path.dirname(save_path)
        self._filter(unarchive_dir, dest_dir, info['aoi'])
        # clean
        shutil.rmtree(unarchive_dir)
        #os.remove(save_path) #command to debug
        return save_path
    
    
# TOTEST CopernicusCDSE OData downloader
class CopernicusCDSEDownloader(DatasetDownloader):
    """
    A client for Copernicus Data Space Ecosystem (CDSE).
    Uses credentials from ~/.netrc (Linux/macOS) or ~/_netrc (Windows).
    """

    def __init__(self, client_id: str = "cdse-public", machine: str = "identity.dataspace.copernicus.eu"):
        self.client_id = client_id
        self.token_url = f"https://{machine}/auth/realms/CDSE/protocol/openid-connect/token"
        self.machine = machine
        self.access_token = None
        self.refresh_token = None

        # load netrc
        auth_file = os.path.expanduser("~/_netrc") if os.name == "nt" else os.path.expanduser("~/.netrc")
        try:
            auths = netrc.netrc(auth_file).authenticators(machine)
            if not auths:
                raise FileNotFoundError(f"No entry for {machine} in {auth_file}")
            self.username, _, self.password = auths
        except FileNotFoundError:
            raise FileNotFoundError(f"❌ Could not find {auth_file}. Please create it with login/password.")
        except Exception as e:
            raise RuntimeError(f"❌ Failed to read netrc file: {e}")

    def login(self) -> Tuple[str, str]:
        """Obtain access and refresh tokens using username and password."""
        data = {
            "client_id": self.client_id,
            "username": self.username,
            "password": self.password,
            "grant_type": "password"
        }
        response = requests.post(self.token_url, data=data)
        response.raise_for_status()
        tokens = response.json()
        print("Tokens received:", tokens)
        self.access_token = tokens["access_token"]
        self.refresh_token = tokens["refresh_token"]
        return self.access_token, self.refresh_token

    def refresh(self) -> str:
        """Refresh the access token using the refresh token."""
        if not self.refresh_token:
            raise ValueError("No refresh token available. Please login first.")
        data = {
            "grant_type": "refresh_token",
            "refresh_token": self.refresh_token,
            "client_id": self.client_id
        }
        response = requests.post(self.token_url, data=data)
        if response.status_code != 200:
            # fail to refresh -> relogin
            return self.login()[0]
        tokens = response.json()
        self.access_token = tokens["access_token"]
        self.refresh_token = tokens["refresh_token"]
        return self.access_token

    def _download_with_token(self, product_id: str, output_dir: str) -> bool:
        """Try downloading once with the current token, return success/failure."""
        if not self.access_token:
            self.login()

        url = f"https://download.dataspace.copernicus.eu/odata/v1/Products({product_id})/$value"
        headers = {"Authorization": f"Bearer {self.access_token}"}

        # Create a session and update headers
        session = requests.Session()
        session.headers.update(headers)
        # Perform the GET request
        response = session.get(url, stream=True)
        #print(response.status_code, response.text)
        # Check if the request was successful
        if response.status_code == 401:
            return False, None  # token expired or invalid
        response.raise_for_status()
        #print(response.headers)
        os.makedirs(output_dir, exist_ok=True)
        # get filename from headers
        filename = product_id + ".zip"
        if 'Content-Disposition' in response.headers:
            filename = response.headers['Content-Disposition'].split('filename=')[-1].strip('"')
        output_path = os.path.join(output_dir, filename)
        with open(output_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
        return True, output_path

    def download(self, info: dict, dest_dir: str) -> str:
        """
        Download a product by its ID to the specified file path.
        Will auto-handle login/refresh if token is expired.
        """
        product_id = info['url']
        # First attempt
        success, save_path = self._download_with_token(product_id, dest_dir)
        if not success:
            print("⚠️ Access token expired. Refreshing...")
            self.refresh()
            success, save_path = self._download_with_token(product_id, dest_dir)

        if not success:
            print("⚠️ Refresh failed. Re-login...")
            self.login()
            success, save_path = self._download_with_token(product_id, dest_dir)

        if success:
            print(f"✅ Product {product_id} downloaded to {dest_dir}")
            return save_path
        
    def is_exist(self, info: dict) -> bool:
        return False
    
    
import boto3
class CopernicusCDSES3Downloader(DatasetDownloader):
    def __init__(self, access_key: str, secret_key: str):
        self.session = boto3.session.Session()
        self.s3 = boto3.resource(
            's3',
            endpoint_url='https://eodata.dataspace.copernicus.eu',
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name='default'
        )  # generated secrets
        self.bucket = self.s3.Bucket("eodata")
            
    def _clean_s3_path(self, url: str) -> str:
        target = url
        if target.startswith("s3://"): target = target[len("s3://"):]
        if target.startswith("EODATA"): target = target[len("EODATA"):]
        if target.startswith("/"): target = target[1:]
        return target
    
    def download(self, info: dict, dest_dir: str) -> str:
        os.makedirs(dest_dir, exist_ok=True)
        target = self._clean_s3_path(info['url'])
        files = self.bucket.objects.filter(Prefix=target)
        if not list(files):
            raise FileNotFoundError(f"Could not find any files for {target} in S3 bucket.")
        
        for file in files:
            if not os.path.isdir(file.key):
                file_name = os.path.basename(file.key)
                self.bucket.download_file(file.key, os.path.join(dest_dir, file_name))
        return None
    
    def is_exist(self, info: dict) -> bool:
        return False