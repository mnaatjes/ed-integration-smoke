#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_PATH="${REPO_ROOT}/.local/otel-collector.yaml"

if [[ ! -f "${CONFIG_PATH}" ]]; then
  echo "Missing ${CONFIG_PATH}" >&2
  exit 1
fi

exec docker run --rm -p 4317:4317 -p 4318:4318 \
  -v "${CONFIG_PATH}:/etc/otelcol/config.yaml:ro" \
  otel/opentelemetry-collector:latest
