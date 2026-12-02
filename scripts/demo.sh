#!/usr/bin/env bash
set -euo pipefail

docker compose up -d

for _ in {1..30}; do
  if docker exec mongo1 mongosh --quiet --eval "db.adminCommand('ping').ok" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

docker exec mongo1 mongosh --quiet --eval "
const hello = db.adminCommand({hello: 1});
if (!hello.setName) {
  rs.initiate({
    _id: 'rs0',
    members: [
      {_id: 0, host: 'mongo1:27017'},
      {_id: 1, host: 'mongo2:27017'},
      {_id: 2, host: 'mongo3:27017'}
    ]
  });
}"

uvicorn src.main:app --host 127.0.0.1 --port 8000


#!/bin/bash
echo "=== DEMO VigiBétail P03 ==="
echo "1. Démarrage des conteneurs Docker (Mongo RS + Neo4j)..."
docker compose up -d

echo "2. Attente du démarrage complet des services (10s)..."
sleep 10

echo "3. Génération des données de test (100k animaux, 1M mouvements)..."
python data/generate.py

echo "4. Démarrage de l'API FastAPI et du Worker Outbox..."
uvicorn src.main:app &
python src/worker.py &

echo "=== Système prêt ! API disponible sur http://127.0.0.1:8000/docs ==="