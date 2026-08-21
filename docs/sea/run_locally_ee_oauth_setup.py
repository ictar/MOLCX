"""
Run this ONCE on your local machine (laptop with a browser) to authorize
GEE + Drive access for the MOLCA downloader, then copy the resulting
credentials file to CINECA. See downloads/SEA/DATASET_DOWNLOAD_INSTRUCTIONS.md
(GEE section) for why this replaces the old service-account approach.

Setup:
    pip install earthengine-api

Usage (first/default Google account):
    python run_locally_ee_oauth_setup.py

Usage (a SECOND Google account, e.g. to work around GEE's per-account
concurrent-task limit -- confirmed 2026-07-26 that multiple GCP *projects*
under the same account do NOT add real capacity, since that limit is
per-account, not per-project; a genuinely different account does):
    python run_locally_ee_oauth_setup.py --label account2

Always forces a fresh browser login (see force=True below) -- if you've
already run this once for a different account, it will NOT silently reuse
that account's saved token. Make sure to actually log into (or switch to)
the account you want in the browser window that opens, since Google may
keep you signed into a previous session by default.

This opens a browser, asks you to log into a real Google account (one with
its own Drive storage) and grant Earth Engine + Drive access, then writes a
credentials file to:
    Linux/Mac: ~/.config/earthengine/credentials
    Windows:   %APPDATA%\\ee\\credentials

With --label, it ALSO copies that file to a sibling path
(credentials_<label>) right next to it, so a second run for a different
account doesn't overwrite the first -- copy BOTH files to the CINECA login
node's ~/.config/earthengine/ directory. Point the downloader at whichever
account you want per-run by setting MOLCAP_GEE_CREDENTIALS_FILE to that
sibling path (leave unset to use whichever account's plain `credentials`
file is currently in place). No other code changes are needed — the
downloader auto-detects OAuth mode when no -k / gee_key path is given.
"""

import argparse
import os
import shutil

import ee

parser = argparse.ArgumentParser()
parser.add_argument(
    "--label",
    default=None,
    help="Optional name for this account, e.g. 'account2'. Saves an extra "
         "copy of the credentials file as 'credentials_<label>' alongside "
         "the default one, so multiple accounts' tokens can coexist.",
)
args = parser.parse_args()

ee.Authenticate(
    scopes=[
        "https://www.googleapis.com/auth/earthengine",
        "https://www.googleapis.com/auth/drive",
    ],
    # force=True: without this, ee.Authenticate() sees the credentials file
    # already saved by a PREVIOUS run of this script (e.g. for account 1)
    # and treats it as "already authenticated" -- it silently skips the
    # browser login entirely and keeps reusing whatever account is already
    # on disk, even when you're trying to log into a different one. This
    # bit your first attempt at a second account: no browser prompt
    # appeared, so it just resaved the same old account's token.
    force=True,
)
print("Authenticated OK -- token saved.")

# Sanity check: confirm the Drive scope is usable with the saved token. Does
# NOT call ee.Initialize() here -- that requires a GCP project registered
# for Earth Engine (ee.Initialize(credentials='persistent') with no
# project= 403s with "Not signed up for Earth Engine or project is not
# registered" even for a properly authenticated account, since a bare
# persisted token isn't tied to any one project). Registering a project
# for THIS account is a separate step (console.cloud.google.com/earth-engine)
# done after this script, once you know which project you'll use -- so
# don't require it just to save/verify the token.
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
import ee.oauth as ee_oauth

creds_args = ee_oauth.get_credentials_arguments()
creds = Credentials(token=None, **creds_args)
drive_service = build("drive", "v3", credentials=creds)
about = drive_service.about().get(fields="storageQuota, user").execute()
print("Drive account:", about["user"]["emailAddress"])
print("Drive storageQuota:", about["storageQuota"])
print()
print("If storageQuota shows a nonzero 'limit', this account has real Drive")
print("storage and is ready to use. Copy the credentials file shown above")
print("to the CINECA login node now.")

if args.label:
    real_path = ee_oauth.get_credentials_path()
    labeled_path = os.path.join(os.path.dirname(real_path), f"credentials_{args.label}")
    shutil.copyfile(real_path, labeled_path)
    print()
    print(f"Also saved a labeled copy to: {labeled_path}")
    print(f"Copy BOTH this file and {real_path} to the CINECA login node's")
    print("~/.config/earthengine/ directory (same filenames). To use this")
    print("account for a run, set MOLCAP_GEE_CREDENTIALS_FILE to the labeled")
    print("path on CINECA before running the downloader.")
