#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
printf '%s\n' '53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73  models/houston/threshold.json' | sha256sum -c -
printf '%s\n' 'e85c59dd214201dc9a2f1305420120105a4b717e867534a67318b75e1fcddcd6  data/processed/cells_train.parquet' | sha256sum -c -
printf '%s\n' '01ac8f92a078d368a72d6c5b012cb5a2ab73842ea7207b25175652e0606600bc  data/processed/hospitals_houston.parquet' | sha256sum -c -
git diff --exit-code HEAD -- models/houston config/regions.json data/processed/cells_train.parquet data/processed/hospitals_houston.parquet
printf 'OK\n'
