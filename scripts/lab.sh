#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-help}" in
  start) docker compose up -d --wait ;;
  stop) docker compose down ;;
  status) docker compose ps ;;
  logs) docker compose logs --tail 50 -f "${2:-nginx}" ;;
  policy)
    case "${2:-}" in round-robin|weighted|least-connections) ;; *) echo 'Use: policy round-robin|weighted|least-connections' >&2; exit 2;; esac
    # Preserve existing settings, updating only the algorithm in .env.
    python3 - "$2" <<'PY'
import sys
from pathlib import Path
p = Path('.env')
lines = p.read_text().splitlines() if p.exists() else Path('.env.example').read_text().splitlines()
lines = [line for line in lines if not line.lstrip().startswith('LB_ALGORITHM=')]
lines.append('LB_ALGORITHM=' + sys.argv[1])
p.write_text('\n'.join(lines) + '\n')
PY
    LB_ALGORITHM="$2" docker compose up -d --force-recreate --wait nginx monitor ;;
  *) echo 'Usage: bash scripts/lab.sh {start|stop|status|logs [service]|policy <algorithm>}' ;;
esac
