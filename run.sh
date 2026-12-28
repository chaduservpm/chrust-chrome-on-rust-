#!/bin/sh
set -eu
cd "$(dirname "$0")"
. ./environment.sh
case "${1:-}" in
  private) export CHRUST_PRIVATE=1 ;;
  test) exec cargo test --locked ;;
  --version) sed -n 's/^version = "\(.*\)"/chrust \1/p' Cargo.toml; exit ;;
  "") ;;
  *) echo "Usage: ./run.sh [private|test|--version]" >&2; exit 2 ;;
esac
exec cargo run --release --locked
