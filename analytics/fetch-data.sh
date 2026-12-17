#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p data
commit=254520874b77d916d77ce64888e7889963b4efc6
for season in 2022-23 2023-24 2024-25 2025-26; do
  path="data/$season.json"
  curl --fail --silent --show-error --location --max-time 60 --retry 2 \
    "https://raw.githubusercontent.com/openfootball/football.json/$commit/$season/en.1.json" \
    -o "$path.tmp"
  mv "$path.tmp" "$path"
done
