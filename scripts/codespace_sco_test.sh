#!/usr/bin/env bash
# Pack First SCO wiring test, designed for a GitHub Codespace.
# Starts the official SCO Community Edition stack, then runs the
# five wiring checks against its REST API. Evidence goes to stdout.
set -u
cd "$(dirname "$0")/.."
echo "== resources"
nproc; free -h; df -h . | tail -1
docker --version; docker compose version

if [ ! -d /tmp/sco-ce-setup ]; then
  git clone --depth 1 https://github.com/intersystems-community/sco-community-setup-example.git /tmp/sco-ce-setup
fi
if [ ! -d /tmp/sc-contest ]; then
  git clone --depth 1 https://github.com/isc-chlangle/sc-developer-contest-setup.git /tmp/sc-contest
fi
echo "== dataset files"
ls /tmp/sc-contest/dataset | head -30

echo "== starting SCO stack (official compose)"
cd /tmp/sco-ce-setup
time docker compose up -d
docker ps
docker images --format '{{.Repository}}:{{.Tag}} {{.Size}}'

cd - >/dev/null
echo "== wiring checks"
python3 scripts/codespace_sco_test.py
echo "== container state"
docker ps
docker stats --no-stream 2>/dev/null || true
echo "== DONE"
