import random
import datetime
from tqdm import tqdm
from pymongo import MongoClient
from neo4j import GraphDatabase
from faker import Faker

# 1. GRAINE ALÉATOIRE FIXE (Exigence E7 - Reproductibilité)
random.seed(42)
fake = Faker('fr_FR')
Faker.seed(42)

# Paramètres de volume
NB_MARCHES = 300
NB_ANIMAUX = 100_000
NB_MOUVEMENTS = 1_000_000
BATCH_SIZE = 5_000

# 2. Connexions
mongo_client = MongoClient("mongodb://localhost:27017/?directConnection=true")
mongo_db = mongo_client["vigibetail_db"]

neo4j_driver = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", "password"))

REGIONS = ["Adamaoua", "Nord", "Extrême-Nord", "Centre", "Ouest", "Est"]
ESPECES = ["Bovin", "Caprin", "Ovin", "Porcin"]

def init_bases():
    print("-> Initialisation des contraintes et index...")
    mongo_db.animaux.delete_many({})
    mongo_db.marches.delete_many({})
    mongo_db.mouvements.delete_many({})
    mongo_db.outbox.delete_many({})

    with neo4j_driver.session() as session:
        session.run("MATCH (n) DETACH DELETE n")
        session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (a:Animal) REQUIRE a.id IS UNIQUE")
        session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (m:Marche) REQUIRE m.id IS UNIQUE")
        session.run("CREATE INDEX IF NOT EXISTS FOR ()-[r:PASSE_PAR]-() ON (r.date)")

def generer_marches():
    print(f"-> Génération de {NB_MARCHES} marchés...")
    marches_mongo = []
    marches_neo = []
    for i in range(1, NB_MARCHES + 1):
        m_id = f"M{i:03d}"
        region = random.choice(REGIONS)
        nom = f"Marché de {fake.city()} ({region})"
        marches_mongo.append({"_id": m_id, "nom": nom, "region": region})
        marches_neo.append({"id": m_id, "nom": nom, "region": region})

    mongo_db.marches.insert_many(marches_mongo)
    with neo4j_driver.session() as session:
        session.run("""
            UNWIND $batch AS m
            CREATE (:Marche {id: m.id, nom: m.nom, region: m.region})
        """, batch=marches_neo)

def generer_animaux():
    print(f"-> Génération de {NB_ANIMAUX} animaux...")
    batch_mongo = []
    batch_neo = []
    
    for i in tqdm(range(1, NB_ANIMAUX + 1), desc="Animaux"):
        a_id = f"A{i:06d}"
        espece = random.choice(ESPECES)
        statut = "SAIN" if random.random() > 0.03 else "INFECTE"
        
        batch_mongo.append({
            "_id": a_id,
            "espece": espece,
            "statut_sanitaire": statut,
            "eleveur_id": f"E{random.randint(1, 5000):04d}",
            "date_naissance": (datetime.date(2026, 1, 1) - datetime.timedelta(days=random.randint(100, 1500))).isoformat()
        })
        batch_neo.append({"id": a_id, "espece": espece, "statut": statut})

        if len(batch_mongo) >= BATCH_SIZE:
            mongo_db.animaux.insert_many(batch_mongo)
            with neo4j_driver.session() as session:
                session.run("""
                    UNWIND $batch AS a
                    CREATE (:Animal {id: a.id, espece: a.espece, statut: a.statut})
                """, batch=batch_neo)
            batch_mongo.clear()
            batch_neo.clear()

def generer_mouvements():
    print(f"-> Génération de {NB_MOUVEMENTS} mouvements...")
    batch_mongo = []
    batch_neo = []
    date_base = datetime.date(2026, 1, 1)

    for i in tqdm(range(1, NB_MOUVEMENTS + 1), desc="Mouvements"):
        a_id = f"A{random.randint(1, NB_ANIMAUX):06d}"
        m_id = f"M{random.randint(1, NB_MARCHES):03d}"
        date_str = (date_base + datetime.timedelta(days=random.randint(0, 300))).isoformat()
        cle_idempotence = f"{a_id}{m_id}{date_str}_{i}"

        batch_mongo.append({
            "_id": f"MVT-{i:07d}",
            "cle_idempotence": cle_idempotence,
            "animal_id": a_id,
            "marche_id": m_id,
            "date": date_str
        })
        batch_neo.append({
            "a_id": a_id,
            "m_id": m_id,
            "date": date_str,
            "key": cle_idempotence
        })

        if len(batch_mongo) >= BATCH_SIZE:
            mongo_db.mouvements.insert_many(batch_mongo)
            with neo4j_driver.session() as session:
                session.run("""
                    UNWIND $batch AS row
                    MATCH (a:Animal {id: row.a_id})
                    MATCH (m:Marche {id: row.m_id})
                    CREATE (a)-[:PASSE_PAR {date: row.date, key: row.key}]->(m)
                """, batch=batch_neo)
            batch_mongo.clear()
            batch_neo.clear()

if __name__ == "__main__":
    init_bases()
    generer_marches()
    generer_animaux()
    generer_mouvements()
    print(" Données générées avec succès !")