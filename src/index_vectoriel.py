"""Crée l'index vectoriel « vector_index » et attend qu'il soit prêt (fourni, partie 2.4).

  python src/index_vectoriel.py

L'index n'est pas construit par mongod (la base) mais par mongot, un second processus
du conteneur « atlas », basé sur Apache Lucene. Il range les 20 000 vecteurs dans un
graphe HNSW et indexe à côté les champs « filter », pour le pré-filtrage.
"""
import time

from pymongo import MongoClient
from pymongo.operations import SearchIndexModel

listings = MongoClient("mongodb://localhost:27017/?directConnection=true")["airbnb"]["listings"]

DEFINITION = {"fields": [
    # Le champ qui contient les vecteurs : 384 dimensions, comparées par similarité cosinus
    {"type": "vector", "path": "embedding", "numDimensions": 384, "similarity": "cosine"},
    # Les champs utilisables dans l'option "filter" de $vectorSearch (pré-filtrage)
    {"type": "filter", "path": "price"},
    {"type": "filter", "path": "neighbourhood_cleansed"},
    {"type": "filter", "path": "room_type"},
    {"type": "filter", "path": "accommodates"},
    {"type": "filter", "path": "amenities"},
]}

avec = listings.count_documents({"embedding": {"$exists": True}})
print(f"{avec} annonces ont un embedding")
if avec == 0:
    raise SystemExit("Importez d'abord les vecteurs : python src/embed_listings.py")

taille = listings.aggregate([{"$group": {"_id": None,
                                         "document": {"$avg": {"$bsonSize": "$$ROOT"}},
                                         "vecteur": {"$avg": {"$bsonSize": {"v": "$embedding"}}}}}]).next()
print(f"Document moyen : {taille['document'] / 1024:.1f} Ko, dont vecteur : {taille['vecteur'] / 1024:.1f} Ko")

if "vector_index" not in [i["name"] for i in listings.list_search_indexes()]:
    listings.create_search_index(SearchIndexModel(definition=DEFINITION, name="vector_index",
                                                  type="vectorSearch"))
    print("Index vector_index demandé à mongot")

t0 = time.time()
while not (idx := next(listings.list_search_indexes("vector_index"), {})).get("queryable"):
    print(f"  t+{time.time() - t0:3.0f} s  status={idx.get('status')}")
    if time.time() - t0 > 180:
        raise SystemExit("Toujours pas prêt après 3 min : docker restart atlas, puis relancez (annexe B).")
    time.sleep(3)
print(f"Index prêt en {time.time() - t0:.0f} s")
