# Buf Integration and Schema Fetching Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Integrate buf for proto linting/generation and add automated Redfish schema fetching

**Architecture:** Add schema downloader script, configure buf for proto management (lint, breaking change detection, multi-language codegen), simplify Python converter by removing language-specific generation logic

**Tech Stack:** Python 3, buf 1.57.2, Jinja2, requests library

---

## Task 1: Add Schema Fetching Script

**Files:**
- Create: `src/fetch_schemas.py`
- Modify: `requirements.txt`
- Modify: `.gitignore`

**Step 1: Add requests dependency**

Modify `requirements.txt`:
```
jinja2
requests
```

**Step 2: Create schema fetcher script**

Create `src/fetch_schemas.py`:
```python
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

    # Cleanup
    print("Cleaning up...")
    shutil.rmtree(download_path)
    print("Schema fetch complete!")

if __name__ == "__main__":
    force = "--force" in sys.argv or "-f" in sys.argv
    fetch_schemas(force=force)
```

**Step 3: Update .gitignore for downloads**

Add to `.gitignore`:
```
# Schema downloads
downloads/
schema/*.json
schema/*.zip
```

**Step 4: Test schema fetcher**

Run:
```bash
python src/fetch_schemas.py
```

Expected: Downloads ZIP, extracts ~200+ JSON files to schema/, prints progress

**Step 5: Verify schemas downloaded**

Run:
```bash
ls -1 schema/*.json | wc -l
```

Expected: Shows count of JSON files (should be 200+)

**Step 6: Commit**

```bash
git add src/fetch_schemas.py requirements.txt .gitignore
git commit -m "feat: add automated Redfish schema fetching

- Downloads latest DSP8010 schema bundle from DMTF
- Extracts json-schema files to schema/ directory
- Supports --force flag to re-download
- Shows download progress"
```

---

## Task 2: Configure Buf for Proto Management

**Files:**
- Create: `buf.yaml`
- Create: `buf.gen.yaml`
- Create: `buf.work.yaml`

**Step 1: Create buf workspace configuration**

Create `buf.work.yaml`:
```yaml
version: v2
directories:
  - output
```

**Step 2: Create buf module configuration**

Create `buf.yaml`:
```yaml
version: v2
modules:
  - path: output
lint:
  use:
    - STANDARD
  except:
    - PACKAGE_VERSION_SUFFIX
    - FIELD_LOWER_SNAKE_CASE
    - ENUM_VALUE_UPPER_SNAKE_CASE
breaking:
  use:
    - FILE
```

**Step 3: Create buf code generation configuration**

Create `buf.gen.yaml`:
```yaml
version: v2
managed:
  enabled: true
  override:
    - file_option: go_package_prefix
      value: github.com/DMTF/Redfish-Protobuf-Converter/gen
plugins:
  - remote: buf.build/protocolbuffers/go
    out: gen/go
    opt:
      - paths=source_relative
  - remote: buf.build/grpc/go
    out: gen/go
    opt:
      - paths=source_relative
  - remote: buf.build/protocolbuffers/python
    out: gen/python
    opt:
      - pyi_out=gen/python
  - remote: buf.build/grpc/python
    out: gen/python
```

**Step 4: Test buf configuration**

Run:
```bash
buf lint output/
```

Expected: Shows lint warnings/errors for existing proto files (or success if none)

**Step 5: Commit**

```bash
git add buf.yaml buf.gen.yaml buf.work.yaml
git commit -m "feat: add buf configuration

- Configure buf workspace for output/ directory
- Enable standard linting with Redfish-specific exceptions
- Configure breaking change detection
- Set up code generation for Go and Python with grpc"
```

---

## Task 3: Simplify Python Converter

**Files:**
- Modify: `src/main.py:573-689` (remove render_proto_file method's Go-specific logic)

**Step 1: Remove Go package option from proto header**

Modify `src/main.py` function `common_header` at line 584:

Replace:
```python
        def common_header(type):
            return (
                'syntax = "proto3";\n'
                f'package Redfish.{schema_name};\n'
                f'option go_package="Redfish/{schema_name}/{type}";\n\n'
                'import "odata.proto";\n'
                'import "Resource.proto";\n'
            )
```

With:
```python
        def common_header():
            return (
                'syntax = "proto3";\n'
                f'package Redfish.{schema_name};\n\n'
                'import "odata.proto";\n'
                'import "Resource.proto";\n'
            )
```

**Step 2: Update common_header calls**

In `render_proto_file` method, update all `common_header(...)` calls to `common_header()`:

Line 598: Change `svc.write(common_header(f"{schema_name}RPC"))` to `svc.write(common_header())`

Line 618: Change `ef.write(common_header(enum[0]))` to `ef.write(common_header())`

Line 666: Change `mf.write(common_header(message[0]))` to `mf.write(common_header())`

**Step 3: Test converter still works**

Run:
```bash
python src/main.py ServiceRoot
```

Expected: Creates ServiceRoot proto files without go_package option

**Step 4: Verify generated proto**

Run:
```bash
head -10 output/ServiceRoot/messages/ServiceRoot.proto
```

Expected: Shows proto3 syntax, package declaration, imports (no go_package line)

**Step 5: Commit**

```bash
git add src/main.py
git commit -m "refactor: remove Go-specific options from proto generation

Buf will manage language-specific options via buf.gen.yaml"
```

---

## Task 4: Add Buf Generation Support

**Files:**
- Create: `Makefile`
- Modify: `.gitignore`

**Step 1: Create Makefile for common tasks**

Create `Makefile`:
```makefile
.PHONY: help fetch-schemas clean-protos generate-protos lint-protos generate-code clean all

help:
	@echo "Available targets:"
	@echo "  fetch-schemas   - Download latest Redfish schema bundle"
	@echo "  clean-protos    - Remove generated proto files"
	@echo "  generate-protos - Convert JSON schemas to proto files"
	@echo "  lint-protos     - Lint proto files with buf"
	@echo "  generate-code   - Generate Go/Python code from protos"
	@echo "  clean           - Remove all generated files"
	@echo "  all             - Full pipeline: fetch, generate protos, lint, generate code"

fetch-schemas:
	python src/fetch_schemas.py

clean-protos:
	find ./output/ -name "*.proto" ! -name "odata.proto" ! -name "Resource.proto" -delete
	find ./output/ -type d -empty -delete

generate-protos: clean-protos
	python src/main.py

lint-protos:
	buf lint output/

generate-code:
	buf generate

clean:
	rm -rf gen/ go-output/ downloads/
	find ./output/ -name "*.proto" ! -name "odata.proto" ! -name "Resource.proto" -delete

all: fetch-schemas generate-protos lint-protos generate-code
	@echo "Build complete!"
```

**Step 2: Update .gitignore for generated code**

Add to `.gitignore`:
```
# Generated code
gen/
go-output/
```

**Step 3: Test Makefile targets**

Run:
```bash
make clean-protos
make generate-protos
```

Expected: Clears old protos, regenerates from schemas

**Step 4: Test buf code generation**

Run:
```bash
make generate-code
```

Expected: Creates gen/go/ and gen/python/ directories with generated code

**Step 5: Verify generated code**

Run:
```bash
ls -R gen/go/ | head -20
ls -R gen/python/ | head -20
```

Expected: Shows generated .pb.go and _pb2.py files

**Step 6: Commit**

```bash
git add Makefile .gitignore
git commit -m "feat: add Makefile for build automation

- Add targets for schema fetching, proto generation, linting
- Add buf-based code generation target
- Add clean targets for generated files"
```

---

## Task 5: Update Documentation

**Files:**
- Modify: `CLAUDE.md`
- Modify: `README.md` (if exists)

**Step 1: Update CLAUDE.md build commands**

Modify `CLAUDE.md` build commands section:

Replace:
```markdown
## Build Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Convert all schemas (clears previous output first)
find ./output/ -name "*.proto" ! -name "odata.proto" ! -name "Resource.proto" -delete
python src/main.py

# Convert a single schema
python src/main.py SchemaName

# Generate Go code from proto files (requires protoc and Go plugins)
protoc --go-grpc_out=go-output/ --proto_path=output/ --go_out=go-output/ $(find ./output/ -name "*.proto")
```
```

With:
```markdown
## Build Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Fetch latest Redfish schemas from DMTF
make fetch-schemas
# or: python src/fetch_schemas.py

# Generate proto files from schemas
make generate-protos
# or: python src/main.py  # all schemas
# or: python src/main.py SchemaName  # single schema

# Lint proto files with buf
make lint-protos
# or: buf lint output/

# Generate Go/Python code from protos
make generate-code
# or: buf generate

# Complete pipeline (fetch + generate + lint + codegen)
make all
```
```

**Step 2: Add buf configuration section**

Add to `CLAUDE.md` after Build Commands:

```markdown
## Buf Configuration

**`buf.yaml`** - Module configuration with linting rules
- Uses STANDARD lint rules with Redfish-specific exceptions
- FIELD_LOWER_SNAKE_CASE disabled (Redfish uses varied naming)
- Breaking change detection enabled

**`buf.gen.yaml`** - Code generation configuration
- Generates Go code with gRPC support to `gen/go/`
- Generates Python code with type stubs to `gen/python/`
- Uses remote plugins from buf.build registry

**`buf.work.yaml`** - Workspace configuration
- Defines `output/` as the buf module directory
```

**Step 3: Update Architecture section**

In CLAUDE.md, add after "Manual Proto Files" section:

```markdown
### Code Generation

Buf handles all language-specific code generation via `buf.gen.yaml`:
- Go: Uses protocolbuffers/go and grpc/go plugins
- Python: Uses protocolbuffers/python and grpc/python plugins
- Output: `gen/{language}/` directories

The Python converter no longer includes language-specific options (like `go_package`) in generated proto files - buf manages these through its configuration.
```

**Step 4: Test documentation accuracy**

Run each command from updated CLAUDE.md:
```bash
make fetch-schemas
make generate-protos
make lint-protos
make generate-code
```

Expected: All commands work as documented

**Step 5: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: update CLAUDE.md for buf integration

- Update build commands to use Makefile and buf
- Add buf configuration documentation
- Document new code generation workflow
- Add schema fetching instructions"
```

---

## Task 6: Add Schema Version Tracking

**Files:**
- Create: `schema/VERSION`
- Modify: `src/fetch_schemas.py:11-15,60-65`

**Step 1: Create VERSION file template**

Create `schema/VERSION`:
```
DMTF Redfish Schema Bundle
Version: DSP8010_2025.4
Downloaded: (will be auto-populated)
URL: https://www.dmtf.org/sites/default/files/standards/documents/DSP8010_2025.4.zip
```

**Step 2: Update fetch_schemas.py to write VERSION**

Modify `src/fetch_schemas.py`, add after line 11:
```python
from datetime import datetime
```

Modify the fetch_schemas function, add before "Cleanup" section (around line 60):
```python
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
```

**Step 3: Test version tracking**

Run:
```bash
python src/fetch_schemas.py --force
cat schema/VERSION
```

Expected: VERSION file shows bundle version, download timestamp, URL, file count

**Step 4: Commit**

```bash
git add schema/VERSION src/fetch_schemas.py
git commit -m "feat: add schema version tracking

- Create VERSION file with bundle metadata
- Track download timestamp and file count
- Helps identify which schema version is in use"
```

---

## Task 7: Add Integration Test

**Files:**
- Create: `tests/test_integration.py`
- Create: `tests/__init__.py`

**Step 1: Create test directory**

```bash
mkdir -p tests
```

**Step 2: Create integration test**

Create `tests/__init__.py`:
```python
# Test package
```

Create `tests/test_integration.py`:
```python
#!/usr/bin/env python3
# Copyright Notice:
# Copyright 2025 DMTF. All rights reserved.
# License: BSD 3-Clause License.

import os
import subprocess
import sys
from pathlib import Path

def test_proto_generation():
    """Test that proto generation works end-to-end."""
    # Clean protos
    print("Cleaning protos...")
    subprocess.run(["make", "clean-protos"], check=True)

    # Generate ServiceRoot schema
    print("Generating ServiceRoot proto...")
    result = subprocess.run(
        ["python", "src/main.py", "ServiceRoot"],
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        print(f"FAIL: Proto generation failed: {result.stderr}")
        sys.exit(1)

    # Check output exists
    output_dir = Path("output/ServiceRoot")
    if not output_dir.exists():
        print("FAIL: Output directory not created")
        sys.exit(1)

    # Check for service file
    service_file = output_dir / "services" / "ServiceRoot_service.proto"
    if not service_file.exists():
        print(f"FAIL: Service file not found: {service_file}")
        sys.exit(1)

    # Verify proto syntax
    content = service_file.read_text()
    if 'syntax = "proto3"' not in content:
        print("FAIL: Proto file missing syntax declaration")
        sys.exit(1)

    if "package Redfish.ServiceRoot" not in content:
        print("FAIL: Proto file missing package declaration")
        sys.exit(1)

    # Check buf lint passes
    print("Linting protos...")
    result = subprocess.run(
        ["buf", "lint", "output/"],
        capture_output=True,
        text=True
    )

    # Note: Lint may have warnings, just check it doesn't crash
    if result.returncode > 1:
        print(f"FAIL: Buf lint crashed: {result.stderr}")
        sys.exit(1)

    print("PASS: Integration test successful")

if __name__ == "__main__":
    test_proto_generation()
```

**Step 3: Make test executable**

```bash
chmod +x tests/test_integration.py
```

**Step 4: Run integration test**

```bash
python tests/test_integration.py
```

Expected: Prints "PASS: Integration test successful"

**Step 5: Commit**

```bash
git add tests/
git commit -m "test: add integration test for proto generation

- Tests end-to-end proto generation workflow
- Verifies output file structure
- Checks proto syntax and package declarations
- Validates buf lint doesn't crash"
```

---

## Task 8: Final Cleanup and Verification

**Files:**
- Modify: `schema/README.md`

**Step 1: Update schema README**

Modify `schema/README.md`:
```markdown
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
```

**Step 2: Run full pipeline test**

```bash
make clean
make all
```

Expected: Fetches schemas, generates protos, lints, generates code - all succeed

**Step 3: Verify generated outputs**

```bash
ls -la gen/go/ | head -10
ls -la gen/python/ | head -10
ls output/*/services/*.proto | head -5
```

Expected: Shows generated code in multiple languages and proto service files

**Step 4: Run integration test**

```bash
python tests/test_integration.py
```

Expected: PASS

**Step 5: Final commit**

```bash
git add schema/README.md
git commit -m "docs: update schema README with fetch instructions

- Document automated schema fetching
- Add instructions for version checking
- Include manual download fallback"
```

**Step 6: Create summary commit**

```bash
git log --oneline -8
```

Expected: Shows 8 commits for this feature

---

## Verification Checklist

After completing all tasks, verify:

- [ ] `make fetch-schemas` downloads latest schema bundle
- [ ] `make generate-protos` creates proto files without go_package options
- [ ] `make lint-protos` runs buf lint successfully
- [ ] `make generate-code` creates Go and Python code
- [ ] `make all` runs complete pipeline without errors
- [ ] `python tests/test_integration.py` passes
- [ ] `schema/VERSION` file exists and shows current bundle info
- [ ] CLAUDE.md accurately documents new workflow
- [ ] All commits have descriptive messages and DCO sign-off

## Notes for Implementation

- Each step should take 2-5 minutes
- Run commands exactly as written to verify output
- Commit after each task for atomic changes
- If buf lint shows warnings, that's expected - Redfish protos may violate some standard conventions
- The --force flag on fetch_schemas.py allows testing re-downloads
