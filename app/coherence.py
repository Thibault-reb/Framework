"""Expérience : la base (mongod) et l'index (mongot) sont-ils toujours d'accord ? (fourni, partie 3.2)

  python app/coherence.py       (lancez-le 2 ou 3 fois)

On insère une annonce, puis on la cherche IMMÉDIATEMENT : par son _id (mongod), et par
le sens avec son propre vecteur (mongot). On mesure combien de temps les deux divergent.
"""
import time

from base import listings, vecteur_requete

texte = "Péniche insolite amarrée sur la Seine, réveil avec les canards"
v = vecteur_requete(texte)


def premier_resultat():
    return next(listings.aggregate([
        {"$vectorSearch": {"index": "vector_index", "path": "embedding",
                           "queryVector": v, "numCandidates": 50, "limit": 1}},
        {"$project": {"_id": 1}},
    ]), {}).get("_id")


premier_resultat()                                   # échauffement
doc_id = f"test-{int(time.time())}"
listings.insert_one({"_id": doc_id, "name": "Péniche test", "description": texte, "embedding": v})
t0 = time.perf_counter()
print(f"Insertion de {doc_id} confirmée par MongoDB.")
print(f"find_one immédiat     : {'TROUVÉ' if listings.find_one({'_id': doc_id}) else 'absent'}")
essais = 1
while premier_resultat() != doc_id:
    essais += 1
    time.sleep(0.05)
print(f"$vectorSearch le trouve après {(time.perf_counter() - t0) * 1000:.0f} ms ({essais} essais)")
listings.delete_one({"_id": doc_id})
