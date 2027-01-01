#!/bin/bash
# Tests a running Tactical RMM the way browsers and agents reach it: through Traefik.
# Meant for the throwaway server of the CI. Usage: check.sh DOMAIN ADMIN_USER ADMIN_PASSWORD
set -uo pipefail
domain=$1 user=$2 password=$3
failed=0
ok() { echo "PASS  $1"; }
bad() { echo "FAIL  $1"; failed=1; }
is() { if [ "$2" = "$3" ]; then ok "$1"; else bad "$1: expected '$3', got '$2'"; fi; }

ask() { # host path [curl options]
    local host=$1.$domain path=$2
    shift 2
    curl -sk -m 15 --resolve "$host:443:127.0.0.1" "$@" "https://$host$path"
}
code() { ask "$@" -o /dev/null -w '%{http_code}'; }

for _ in $(seq 30); do [ "$(code api /)" = 200 ] && [ "$(code rmm /)" = 200 ] && [ "$(code mesh /)" = 200 ] && break; sleep 4; done
is "dashboard answers" "$(code rmm /)" 200
is "API answers" "$(code api /)" 200
is "MeshCentral answers" "$(code mesh /)" 200
case "$(ask rmm /env-config.js)" in *"https://api.$domain"*) ok "dashboard uses the right API address" ;; *) bad "dashboard has another API address" ;; esac
is "API sends its static files" "$(code api /static/rest_framework/css/default.css)" 200

upgrade=(--http1.1 -m 5 -H 'Connection: Upgrade' -H 'Upgrade: websocket' -H 'Sec-WebSocket-Version: 13' -H 'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==')
is "agent connection opens" "$(code api /natsws "${upgrade[@]}")" 101

body=$(python3 -c 'import json, sys; print(json.dumps({"username": sys.argv[1], "password": sys.argv[2]}))' "$user" "$password")
is "admin login is accepted" "$(code api /v2/checkcreds/ -H 'Content-Type: application/json' -d "$body")" 200
is "wrong password is refused" "$(code api /v2/checkcreds/ -H 'Content-Type: application/json' -d '{"username": "nobody", "password": "wrong"}')" 400

result=$(docker exec -i -w /opt/tactical/api tactical-rmm-backend python manage.py shell 2>&1 <<'PY'
import asyncio, nats
from core.utils import get_core_settings, get_mesh_ws_url, get_mesh_device_id
from tacticalrmm.helpers import setup_nats_options
from tacticalrmm.celery import app

async def nats_works():
    nc = await nats.connect(**setup_nats_options())
    await nc.close()
    return True

core = get_core_settings()
print("NATS", asyncio.run(nats_works()))
print("MESH", bool(asyncio.run(get_mesh_device_id(get_mesh_ws_url(), core.mesh_device_group))))
print("CELERY", bool(app.control.ping(timeout=10)))
PY
)
for part in NATS MESH CELERY; do
    if grep -q "$part True" <<< "$result"; then ok "Tactical RMM reaches $part"; else bad "Tactical RMM does not reach $part"; fi
done
[ "$(grep -c ' True$' <<< "$result")" = 3 ] || tail -15 <<< "$result"

# A failed login has to be logged with the address of the visitor, not with Traefik's
jar=$(mktemp)
ask mesh / -c "$jar" -o /dev/null
ask mesh / -b "$jar" -o /dev/null -d 'action=login&username=nobody&password=wrong'
rm -f "$jar"
sleep 2
traefik=$(docker inspect traefik --format '{{(index .NetworkSettings.Networks "saltbox").IPAddress}}')
event=$(docker exec tactical-rmm-mongodb sh -c 'mongosh --quiet "mongodb://$MONGO_INITDB_ROOT_USERNAME:$MONGO_INITDB_ROOT_PASSWORD@localhost:27017/meshcentral?authSource=admin" --eval "print(JSON.stringify(db.events.find({action: \"authfail\"}).sort({time: -1}).limit(1).toArray()))"')
case "$event" in
    *"from $traefik\""*) bad "MeshCentral logs Traefik's address for visitors" ;;
    *"login attempt from "*) ok "MeshCentral logs the address of visitors" ;;
    *) bad "MeshCentral did not log the failed login: $event" ;;
esac

mesh_log=$(docker logs tactical-rmm-mesh 2>&1)
if grep -q "Loaded web certificate from .*host: \"mesh.$domain\"" <<< "$mesh_log"; then ok "MeshCentral has the public certificate"; else bad "MeshCentral did not load the public certificate"; fi

for name in tactical-rmm tactical-rmm-{api,backend,websockets,celery,celerybeat,nats,mesh,postgres,redis,mongodb}; do
    is "$name runs without restarts" "$(docker inspect "$name" --format '{{.State.Status}} {{.RestartCount}}' 2>&1)" "running 0"
    [ -z "$(docker port "$name" 2>/dev/null)" ] || bad "$name opens a port on the server"
done
if docker inspect tactical-rmm-init > /dev/null 2>&1; then bad "the setup container is still there"; else ok "the setup container is gone"; fi
if docker exec tactical-rmm-mongodb mongosh --quiet --eval 'db.getSiblingDB("meshcentral").meshcentral.countDocuments()' > /dev/null 2>&1; then bad "MongoDB answers without a password"; else ok "MongoDB asks for a password"; fi
exit $failed
