Copyright 2025 DMTF.  All rights reserved.

# Redfish JSON Schemas

This directory contains DMTF Redfish JSON Schema files used for proto generation.

## Fetching Schemas

Schemas are automatically downloaded from DMTF:

```bash
make fetch-schemas
# or
python src/fetch_schemas.py
```

To re-download the latest version:

```bash
python src/fetch_schemas.py --force
```

## Schema Version

Check `VERSION` file for current schema bundle version and download timestamp.

## Manual Download

Schema bundles can also be downloaded manually from:
https://www.dmtf.org/standards/redfish

Extract the `json-schema/` folder contents to this directory.