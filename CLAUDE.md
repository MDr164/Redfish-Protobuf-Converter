# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Python utility that converts DMTF Redfish JSON Schema files into Protocol Buffer (.proto) definitions. The converter handles complex schema references, merges versioned and unversioned schemas, and generates proto messages, enums, and gRPC service definitions.

## Build Commands

```bash
# Install dependencies
uv pip install -r requirements.txt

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

## Architecture

### Core Components

**`src/main.py`** - Single-file converter with three main components:
- `ProtoMessageTemplates` - Jinja2 templates for proto syntax (imports, services, messages, enums)
- `JSONtoProto` - Main converter class handling schema loading, conversion, and rendering
- Entry point that processes either all schemas or a single named schema

### Conversion Pipeline

1. **Schema Loading** (`build_latest_schemas`) - Walks `schema/` directory, finds unversioned schemas (e.g., `Chassis.json`), and merges them with their latest versioned counterparts (e.g., `Chassis.v1_15_0.json`)

2. **Proto Conversion** (`convert_to_proto`) - For each schema definition:
   - Enums become proto enums with an `UNSPECIFIED` option at index 0
   - Objects with `properties` become proto messages
   - `$ref` references are resolved via `parse_schema_ref` (local `#/definitions/X` or external URL-based)
   - Type mapping: `integer`→`int32`, `boolean`→`bool`, `number`→`float`

3. **File Rendering** (`render_proto_file`) - Outputs to `output/{SchemaName}/` with subdirectories:
   - `services/` - gRPC service definitions
   - `messages/` - Proto message definitions
   - `enums/` - Proto enum definitions

### Manual Proto Files

`output/odata.proto` and `output/Resource.proto` are manually maintained (not generated). They define base types like `idRef`, common enums like `Health`, and custom proto extensions for JSON name mapping.

### Proto File Structure

Generated proto files follow standard protobuf conventions for maximum lint compliance:

**Directory structure:**
```
output/
└── redfish/
    ├── odata/
    │   └── odata.proto (manual)
    ├── resource/
    │   └── resource.proto (manual)
    └── {schema}/
        ├── {schema}_enums.proto (if schema has enums)
        ├── {schema}.proto (main messages)
        └── {schema}_service.proto (gRPC service, if applicable)
```

**Naming conventions:**
- Package names: lowercase snake_case (`redfish.chassis`)
- Directory names: lowercase snake_case (`redfish/chassis/`)
- File names: lowercase snake_case (`chassis.proto`)
- Message names: PascalCase (`Chassis`)
- Enum names: PascalCase (`ChassisType`)

**Import optimization:**
- Conditional imports based on field type analysis
- Cross-schema references use full package paths: `redfish.{package}.{Type}`
- Enum files automatically imported when referencing enums
- No unused imports

**Lint compliance:**
- Zero filename/directory/package structure warnings
- Only Redfish-specific enum naming warnings remain (246)
- Total: 251 warnings (down from 5000+)

### Code Generation

Buf handles all language-specific code generation via `buf.gen.yaml`:
- Go: Uses protocolbuffers/go and grpc/go plugins
- Python: Uses protocolbuffers/python and grpc/python plugins
- Output: `gen/{language}/` directories

The Python converter no longer includes language-specific options (like `go_package`) in generated proto files - buf manages these through its configuration.

### Key Data Structures

- `self.schema_dict` - All loaded/merged JSON schemas keyed by schema name
- `self.proto_dict[schema_name]` - Conversion state per schema with `imports`, `enums`, `services`, `messages` lists

### Reference Resolution

`parse_schema_ref` handles two `$ref` patterns:
- Local: `#/definitions/X` → `[CurrentSchema, X]`
- External: `http://redfish.dmtf.org/schemas/v1/Name.v1_2_3.json#/definitions/X` → `[Name, X]`

External references to different schemas become `Redfish.{SchemaName}.{Type}` with appropriate imports; same-schema references or `Links` definitions become `Redfish.odata.id` (idRef).

## Contributing

All commits must be signed off (`git commit --signoff`) per the Developer Certificate of Origin.
