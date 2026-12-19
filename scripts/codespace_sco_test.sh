#!/usr/bin/env bash
# Pack First SCO wiring test, proven in a GitHub Codespace 19 Dec 2026.
# Starts official SCO CE, loads CrunchCo, verifies counts.
# Fixes baked in from that run:
# - named volume for /external, pre-created as irisowner 51773
# - SCO private webserver published on host 52774 (webgateway API
#   routing answered 500 Cannot identify application path)
# - UnExpireUserPasswords clears the change-password flag (REST 401)
# - direct Data API record creation, bulkupload contract undocumented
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

cd /tmp/sco-ce-setup
# named volume instead of bind mount, publish SCO webserver on 52774
sed -i 's#\./external:/external#sco_external:/external#' docker-compose.yml
grep -q '52774:52773' docker-compose.yml || \
  sed -i 's#- 1972:1972#- 1972:1972\n      - 52774:52773#' docker-compose.yml
grep -q '^volumes:' docker-compose.yml || printf '\nvolumes:\n  sco_external:\n' >> docker-compose.yml

echo "== starting SCO stack"
docker compose up -d
sleep 5
# pre-create durable dir owned by irisowner, then restart SCO
docker compose run --rm --no-deps --user 0 --entrypoint sh sco \
  -c 'mkdir -p /external/dur && chown -R 51773:51773 /external'
docker compose restart sco
docker ps

echo "== waiting for backend-version"
for i in $(seq 1 60); do
  code=$(curl -s -o /tmp/bv.txt -w '%{http_code}' -u superuser:SYS \
    http://localhost:52774/api/SC/scdata/v1/backend-version || true)
  echo "try $i http $code $(cat /tmp/bv.txt 2>/dev/null)"
  [ "$code" = "200" ] && break
  if [ "$code" = "401" ]; then
    docker compose exec -T sco sh -c \
      'printf "Do ##class(Security.Users).UnExpireUserPasswords(\"*\")\nHalt\n" | iris session IRIS -U %SYS' || true
  fi
  sleep 10
done

cd - >/dev/null
echo "== loading CrunchCo dataset into SCO"
SCO_BASE=http://localhost:52774 python3 scripts/sco_load.py
echo "== verifying wiring"
SCO_BASE=http://localhost:52774 python3 scripts/sco_verify.py
docker ps
echo "== DONE"
