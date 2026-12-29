#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Run against default lab ports and with the round-robin policy.
# Always try to restore backend2, even if the outage assertion fails.
trap 'docker compose start backend2 >/dev/null || true' EXIT
python3 scripts/smoke_test.py --scenario baseline
echo 'Stopping backend2 to demonstrate failover…'
docker compose stop backend2
python3 scripts/smoke_test.py --scenario outage
echo 'Restarting backend2 to demonstrate recovery…'
docker compose start backend2
python3 scripts/smoke_test.py --scenario recovery
trap - EXIT
