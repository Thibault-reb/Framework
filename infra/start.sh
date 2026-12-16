#!/usr/bin/env bash
# Démarre les 4 conteneurs, attend qu'ils soient prêts et initialise le replica set.
# Usage :  bash infra/start.sh      (relançable sans risque)
set -euo pipefail
cd "$(dirname "$0")/.."

docker compose -f infra/docker-compose.yml up -d

echo "Attente du conteneur atlas (MongoDB + moteur de recherche), jusqu'à 3 min..."
timeout 180 bash -c 'until [ "$(docker inspect -f "{{.State.Health.Status}}" atlas)" = "healthy" ]; do sleep 3; done'
echo "  atlas : healthy"

echo "Attente de mongo1..."
until docker exec mongo1 mongosh --port 27021 --quiet --eval "db.runCommand({ping:1}).ok" >/dev/null 2>&1; do sleep 1; done

echo "Initialisation du replica set rs0 (si besoin)..."
docker exec mongo1 mongosh --port 27021 --quiet --eval '
try {
  rs.status();
  print("  replica set déjà initialisé");
} catch (e) {
  rs.initiate({
    _id: "rs0",
    members: [
      { _id: 0, host: "mongo1:27021", priority: 2 },
      { _id: 1, host: "mongo2:27022", priority: 1 },
      { _id: 2, host: "mongo3:27023", priority: 1 }
    ]
  });
  print("  replica set initialisé");
}'

echo "Attente que mongo1 (priorité la plus haute) soit PRIMARY, jusqu'à 90 s..."
timeout 90 bash -c 'until docker exec mongo1 mongosh --port 27021 --quiet --eval "db.hello().isWritablePrimary" 2>/dev/null | grep -q true; do sleep 1; done'
echo
docker exec mongo1 mongosh --port 27021 --quiet --eval 'rs.status().members.forEach(m => print("  " + m.name + "  " + m.stateStr))'
echo
echo "Tout est prêt."
