#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PATH="$HOME/.cargo/bin:$PWD/.venv/bin:$PATH"
export PYO3_PYTHON="$PWD/.venv/bin/python"
export PYTHONPATH="$("$PYO3_PYTHON" -c 'import site; print(site.getsitepackages()[0])')"
export LD_LIBRARY_PATH="$("$PYO3_PYTHON" -c 'import sys; print(sys.base_prefix+"/lib")'):${LD_LIBRARY_PATH:-}"
export LIBRARY_PATH="$LD_LIBRARY_PATH"
if [ "${1:-}" = test ]; then exec cargo test --locked; fi
if [ "${1:-}" = private ]; then export CHRUST_PRIVATE=1; fi
exec cargo build --release --locked
