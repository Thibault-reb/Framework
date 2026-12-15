"""CORRECTION partie 3 : créer l'index vectoriel."""
import time

import recherche  # noqa: F401  (ajoute src/ au chemin)
from pymongo.operations import SearchIndexModel

from lab import listings

total = listings.count_documents({})
avec = listings.count_documents({"embedding": {"$exists": True}})
print(f"{avec}/{total} annonces ont un embedding")

# Combien pèse un vecteur dans un document ?
tailles = listings.aggregate([
    {"$match": {"embedding": {"$exists": True}}},
    {"$group": {"_id": None,
                "document": {"$avg": {"$bsonSize": "$$ROOT"}},
                "vecteur": {"$avg": {"$bsonSize": {"v": "$embedding"}}}}},
]).next()
print(f"Taille moyenne d'un document : {tailles['document'] / 1024:.1f} Ko "
      f"dont vecteur : {tailles['vecteur'] / 1024:.1f} Ko")

definition = {
    "fields": [
        {"type": "vector", "path": "embedding", "numDimensions": 384, "similarity": "cosine"},
        {"type": "filter", "path": "price"},
        {"type": "filter", "path": "room_type"},
        {"type": "filter", "path": "neighbourhood_cleansed"},
    ]
}
if "vector_index" not in [i["name"] for i in listings.list_search_indexes()]:
    listings.create_search_index(
        SearchIndexModel(definition=definition, name="vector_index", type="vectorSearch"))
    print("Index vector_index demandé")

t0 = time.time()
while True:
    idx = listings.list_search_indexes("vector_index").next()
    print(f"  t+{time.time() - t0:4.0f} s  status={idx.get('status')}  queryable={idx.get('queryable')}")
    if idx.get("queryable"):
        break
    time.sleep(3)
print("Index prêt.")
