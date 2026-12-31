#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
exec python -m scripts.hardware.compile_r34 "$@"
