#!/usr/bin/env bash
set -euo pipefail

docker compose up -d

ready=false
for _ in {1..30}; do
  if docker exec mongo1 mongosh --quiet --eval "db.adminCommand('ping').ok" >/dev/null 2>&1; then
    ready=true
    break
  fi
  sleep 2
done

if [[ "$ready" != true ]]; then
  echo "MongoDB n'est pas pret apres 60 secondes." >&2
  exit 1
fi

docker exec mongo1 mongosh --quiet --eval "
const hello = db.adminCommand({hello: 1});
if (!hello.setName) {
  const result = rs.initiate({
    _id: 'rs0',
    members: [
      {_id: 0, host: 'mongo1:27017'},
      {_id: 1, host: 'mongo2:27017'},
      {_id: 2, host: 'mongo3:27017'}
    ]
  });
  if (!result.ok) quit(1);
}"

primary=false
for _ in {1..30}; do
  if docker exec mongo1 mongosh --quiet --eval "db.adminCommand({hello: 1}).isWritablePrimary" | grep -q true; then
    primary=true
    break
  fi
  sleep 2
done

if [[ "$primary" != true ]]; then
  echo "Le replica set MongoDB n'a pas elu de primaire apres 60 secondes." >&2
  exit 1
fi

python -m src.worker &
worker_pid=$!
uvicorn src.main:app --host 127.0.0.1 --port 8000 &
api_pid=$!
trap 'kill "$worker_pid" "$api_pid" 2>/dev/null || true' INT TERM EXIT
wait "$api_pid"
