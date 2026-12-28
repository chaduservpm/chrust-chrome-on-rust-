#!/bin/sh
set -eu
cd "$(dirname "$0")"
. ./environment.sh
if [ "${1:-}" = test ]; then exec cargo test --release --locked; fi
exec cargo build --release --locked
