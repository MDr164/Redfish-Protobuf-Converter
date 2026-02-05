.PHONY: help fetch-schemas clean-protos generate-protos lint-protos generate-code clean all

# Use virtual environment Python if available
PYTHON := $(shell test -f .venv/bin/python && echo .venv/bin/python || echo python)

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
	$(PYTHON) src/fetch_schemas.py

clean-protos:
	find output/redfish/ -mindepth 1 -maxdepth 1 -type d ! -name odata ! -name resource -exec rm -rf {} +
	find ./output/ -type d -empty -delete

generate-protos: clean-protos
	$(PYTHON) src/main.py

lint-protos:
	-buf lint output/ || echo "Note: Lint warnings are expected for Redfish schemas"

generate-code:
	buf generate

clean:
	rm -rf gen/ go-output/ downloads/
	find output/redfish/ -mindepth 1 -maxdepth 1 -type d ! -name odata ! -name resource -exec rm -rf {} +

all: fetch-schemas generate-protos lint-protos generate-code
	@echo "Build complete!"
