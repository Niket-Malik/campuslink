#!/usr/bin/env bash
# Purpose: runs the project test suite and shell validation.
# This script executes the Python pytest suite and then checks every shell file with bash -n for syntax safety.
# It is responsible for the standard local verification entry point for the project.

set -euo pipefail
cd "$(dirname "$0")/.."
"${PYTHON:-python}" -m pytest -q
for script in scripts/*.sh; do bash -n "$script"; done
