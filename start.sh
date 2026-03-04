#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

export CAMPUS_DATA_DIR="${CAMPUS_DATA_DIR:-/workspace/data/021/seed}"
export CAMPUS_DATABASE_URL="${CAMPUS_DATABASE_URL:-sqlite:///$ROOT_DIR/campus.db}"

if [ ! -d "$ROOT_DIR/backend" ]; then
  echo "backend 目录不存在"
  exit 1
fi

pip install --break-system-packages -r "$ROOT_DIR/backend/requirements.txt"

exec uvicorn backend.app:app --host 0.0.0.0 --port 3000

