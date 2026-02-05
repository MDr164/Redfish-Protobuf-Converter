#!/usr/bin/env python3
# Copyright Notice:
# Copyright 2025 DMTF. All rights reserved.
# License: BSD 3-Clause License. For full text see link: https://github.com/DMTF/Redfish-Protobuf-Converter/blob/main/LICENSE.md

import os
import sys
import zipfile
import shutil
import requests
from pathlib import Path
from datetime import datetime

SCHEMA_URL = "https://www.dmtf.org/sites/default/files/standards/documents/DSP8010_2025.4.zip"
SCHEMA_DIR = "schema"
DOWNLOAD_DIR = "downloads"

def fetch_schemas(url=SCHEMA_URL, force=False):
    """
    Download and extract the latest Redfish schema bundle.

    Args:
        url: URL to schema bundle ZIP file
        force: If True, re-download even if schemas exist
    """
    schema_path = Path(SCHEMA_DIR)
    download_path = Path(DOWNLOAD_DIR)

    # Check if schemas already exist
    if not force and schema_path.exists() and list(schema_path.glob("*.json")):
        print(f"Schemas already exist in {SCHEMA_DIR}/")
        print("Use --force to re-download")
        return

    # Create directories
    download_path.mkdir(exist_ok=True)
    schema_path.mkdir(exist_ok=True)

    # Download schema bundle
    zip_file = download_path / "schema_bundle.zip"
    print(f"Downloading schema bundle from {url}...")

    try:
        response = requests.get(url, stream=True, timeout=30)
        response.raise_for_status()

        total_size = int(response.headers.get('content-length', 0))
        downloaded = 0

        with open(zip_file, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
                downloaded += len(chunk)
                if total_size:
                    percent = (downloaded / total_size) * 100
                    print(f"\rProgress: {percent:.1f}%", end='')

        print(f"\nDownloaded {zip_file} ({downloaded / 1024 / 1024:.1f} MB)")

    except requests.RequestException as e:
        print(f"Error downloading schema bundle: {e}", file=sys.stderr)
        sys.exit(1)

    # Extract json-schema directory
    print(f"Extracting schemas to {SCHEMA_DIR}/...")

    try:
        with zipfile.ZipFile(zip_file, 'r') as zip_ref:
            # Find json-schema directory in ZIP
            json_schema_files = [f for f in zip_ref.namelist() if 'json-schema/' in f and f.endswith('.json')]

            if not json_schema_files:
                print("Error: No json-schema directory found in bundle", file=sys.stderr)
                sys.exit(1)

            # Extract only JSON schema files
            for file in json_schema_files:
                # Get filename without json-schema/ prefix
                filename = os.path.basename(file)
                if filename:  # Skip directory entries
                    zip_ref.extract(file, download_path)
                    src = download_path / file
                    dst = schema_path / filename
                    shutil.move(str(src), str(dst))

            print(f"Extracted {len([f for f in json_schema_files if os.path.basename(f)])} schema files")

    except zipfile.BadZipFile as e:
        print(f"Error extracting schema bundle: {e}", file=sys.stderr)
        sys.exit(1)

    # Write version info
    version_file = schema_path / "VERSION"
    version_info = f"""DMTF Redfish Schema Bundle
Version: {os.path.basename(url).replace('.zip', '')}
Downloaded: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
URL: {url}
File count: {len([f for f in json_schema_files if os.path.basename(f)])}
"""
    version_file.write_text(version_info)
    print(f"Version info written to {version_file}")

    # Cleanup
    print("Cleaning up...")
    shutil.rmtree(download_path)
    print("Schema fetch complete!")

if __name__ == "__main__":
    force = "--force" in sys.argv or "-f" in sys.argv
    fetch_schemas(force=force)
