$ErrorActionPreference = "Stop"

Write-Host "Arret d'un noud MongoDB secondaire pour tester E4..."
$secondary = docker exec mongo1 mongosh --quiet --eval "const s=db.getSiblingDB('admin').runCommand({replSetGetStatus:1}); for (const m of s.members) if (m.stateStr === 'SECONDARY') print(m.name)" |
    Select-Object -First 1

if (-not $secondary) {
    throw "Aucun noud secondaire n'est disponible."
}

$container = ($secondary -replace '^([^:]+):.*$', '$1')
Write-Host "Noud secondaire selectionne : $container"

docker stop $container
Write-Host "Etat du replica set pendant la panne :"
docker exec mongo1 mongosh --quiet --eval "rs.status().members"

docker start $container
Write-Host "Etat du replica set apres redemarrage :"
docker exec mongo1 mongosh --quiet --eval "rs.status().members"
