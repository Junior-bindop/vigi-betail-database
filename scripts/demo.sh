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
