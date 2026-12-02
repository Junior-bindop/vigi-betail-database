import time
import os
from pymongo import MongoClient
from neo4j import GraphDatabase

# 1. Connexions aux deux bases
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/?directConnection=true")
mongo_client = MongoClient(MONGO_URI)
mongo_db = mongo_client["vigibetail_db"]
outbox_col = mongo_db["outbox"]

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
neo4j_driver = GraphDatabase.driver(NEO4J_URI, auth=("neo4j", "password"))

def synchroniser_evenement(session, evt):
    """
    Traite un événement de l'Outbox et le synchronise dans Neo4j.
    Utilise MERGE pour garantir l'idempotence (Exigence E5).
    """
    payload = evt.get("payload", {})
    animal_id = payload.get("animal_id")
    marche_id = payload.get("marche_id")
    date_mvt = payload.get("date")
    cle_idempotence = evt.get("cle_idempotence")

    query = """
    MERGE (a:Animal {id: $a_id})
    MERGE (m:Marche {id: $m_id})
    MERGE (a)-[r:PASSE_PAR {key: $key}]->(m)
    ON CREATE SET r.date = $date
    RETURN a.id AS animal, m.id AS marche
    """
    session.run(query, a_id=animal_id, m_id=marche_id, key=cle_idempotence, date=date_mvt)

def run_worker():
    print("=" * 60)
    print(" [WORKER OUTBOX] Démarré et en écoute...")
    print(" Surveillance de la collection 'outbox' dans MongoDB...")
    print("=" * 60)

    while True:
        try:
            # 1. Récupérer jusqu'à 50 événements en attente
            evenements = list(outbox_col.find({"statut": "PENDING"}).limit(50))

            if not evenements:
                time.sleep(2)  # Pause pour ne pas saturer le processeur
                continue

            print(f"\n-> {len(evenements)} nouvel(s) événement(s) détecté(s) dans l'Outbox !")

            with neo4j_driver.session() as session:
                for evt in evenements:
                    cle = evt.get("cle_idempotence", str(evt["_id"]))
                    try:
                        # Synchronisation vers Neo4j
                        synchroniser_evenement(session, evt)

                        # Mise à jour du statut dans MongoDB
                        outbox_col.update_one(
                            {"_id": evt["_id"]},
                            {
                                "$set": {
                                    "statut": "PROCESSED",
                                    "traite_a": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                                }
                            }
                        )
                        print(f"    Mouvement synchronisé avec succès : {cle}")

                    except Exception as err:
                        print(f"   [ERREUR] Échec sur l'événement {cle} : {err}")
                        outbox_col.update_one(
                            {"_id": evt["_id"]},
                            {"$set": {"statut": "FAILED", "erreur": str(err)}}
                        )

        except Exception as e:
            print(f"[ERREUR GLOBALE WORKER] : {e}")
            time.sleep(5)

if __name__ == "__main__":
    run_worker()