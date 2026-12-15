"""CORRECTION : fonctions de recherche écrites par les étudiants (parties 1 et 4)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from lab import embed, listings  # noqa: E402

CHAMPS = {"name": 1, "description": 1, "price": 1, "neighbourhood_cleansed": 1, "room_type": 1}


# ---------- Partie 1 : recherche par mots-clés ----------
def recherche_texte(requete, k=5):
    return list(
        listings.find({"$text": {"$search": requete}},
                      {**CHAMPS, "score": {"$meta": "textScore"}})
        .sort([("score", {"$meta": "textScore"})])
        .limit(k)
    )


# ---------- Partie 4 : recherche sémantique ----------
def recherche_vecteur(requete=None, k=5, num_candidates=200, filtre=None,
                      exact=False, vecteur=None):
    """requete : texte à chercher (ou vecteur : un vecteur déjà calculé)."""
    etape = {
        "index": "vector_index",
        "path": "embedding",
        "queryVector": vecteur if vecteur is not None else embed(requete),
        "limit": k,
    }
    if exact:
        etape["exact"] = True             # recherche exhaustive (ENN)
    else:
        etape["numCandidates"] = num_candidates  # recherche approchée (ANN, HNSW)
    if filtre:
        etape["filter"] = filtre
    pipeline = [
        {"$vectorSearch": etape},
        {"$project": {**CHAMPS, "score": {"$meta": "vectorSearchScore"}}},
    ]
    return list(listings.aggregate(pipeline))
