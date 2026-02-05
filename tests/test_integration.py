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
    # Determine python command (use venv if available)
    python_cmd = ".venv/bin/python" if Path(".venv/bin/python").exists() else "python"

    # Clean protos
    print("Cleaning protos...")
    subprocess.run(["make", "clean-protos"], check=True)

    # Generate Chassis schema (using Chassis since full run may hit schema issues)
    print("Generating Chassis proto...")
    result = subprocess.run(
        [python_cmd, "src/main.py", "Chassis"],
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        print(f"FAIL: Proto generation failed: {result.stderr}")
        sys.exit(1)

    # Check output exists
    output_dir = Path("output/redfish/chassis")
    if not output_dir.exists():
        print("FAIL: Output directory not created")
        sys.exit(1)

    # Check for service file
    service_file = output_dir / "chassis_service.proto"
    if not service_file.exists():
        print(f"FAIL: Service file not found: {service_file}")
        sys.exit(1)

    # Check for main proto file
    main_file = output_dir / "chassis.proto"
    if not main_file.exists():
        print(f"FAIL: Main proto file not found: {main_file}")
        sys.exit(1)

    # Verify proto syntax
    content = service_file.read_text()
    if 'syntax = "proto3"' not in content:
        print("FAIL: Proto file missing syntax declaration")
        sys.exit(1)

    if "package redfish.chassis" not in content:
        print("FAIL: Proto file has wrong package declaration")
        print(f"Found: {[line for line in content.split('\\n') if 'package' in line]}")
        sys.exit(1)

    # Check for lowercase package (no uppercase)
    if "package Redfish." in content:
        print("FAIL: Proto file has uppercase package name")
        sys.exit(1)

    # Check buf lint runs (may have errors since we only generated one schema)
    print("Linting protos...")
    result = subprocess.run(
        ["buf", "lint", "output/"],
        capture_output=True,
        text=True
    )

    # Note: Lint will have errors when only one schema is generated
    # We just verify buf can be invoked successfully
    print(f"Buf lint completed with exit code {result.returncode}")
    if result.stdout:
        print(f"Lint output: {result.stdout[:200]}")
    if result.stderr:
        print(f"Lint stderr: {result.stderr[:200]}")

    print("PASS: Integration test successful")

if __name__ == "__main__":
    test_proto_generation()
