#!/usr/bin/env bash
# Runs the F11 adapter against the LOCAL broker whatever the root .env says (F13). The cloud keys of the root .env are
# left out of a filtered copy under tmp/; its other settings (ADAPTER_*, KAFKA_TOPIC_SALES) still apply, and a variable
# set in the shell still wins.
set -euo pipefail

cd "$(dirname "$0")/.."
cloud_keys='KAFKA_BOOTSTRAP_SERVERS|KAFKA_API_KEY|KAFKA_API_SECRET|SCHEMA_REGISTRY_URL|SCHEMA_REGISTRY_API_KEY|SCHEMA_REGISTRY_API_SECRET'
mkdir -p tmp
filtered="$PWD/tmp/adapter-local.env"
(
  umask 077
  if [ -f .env ]; then
    grep -vE "^[[:space:]]*(${cloud_keys})([[:space:]=:]|\$)" .env > "$filtered" || [ $? -eq 1 ]
  else
    : > "$filtered"
  fi
)

unset KAFKA_API_KEY KAFKA_API_SECRET SCHEMA_REGISTRY_API_KEY SCHEMA_REGISTRY_API_SECRET
export KAFKA_BOOTSTRAP_SERVERS="127.0.0.1:${KAFKA_PORT:-9092}"
export SCHEMA_REGISTRY_URL="http://127.0.0.1:${SCHEMA_REGISTRY_PORT:-8081}"
export ADAPTER_ENV_FILE="$filtered"
exec ./gradlew :pos-adapter:bootRun "$@"
