"""CORRECTION de app/recherche.py : le moteur de la barre de recherche.

Pour lancer le front avec cette version :  python app/serveur.py --correction
Pour la vérifier                         :  python app/verifier.py --correction
"""
from base import CHAMPS, listings, vecteur_requete


# ---------------------------------------------------------------- 2.1 Les filtres
def construire_filtre(criteres):
    """Traduit les critères du formulaire en filtre MongoDB."""
    filtre = {}
    if criteres.get("prix_max") is not None:
        filtre["price"] = {"$lte": criteres["prix_max"]}
    if criteres.get("quartier"):
        filtre["neighbourhood_cleansed"] = criteres["quartier"]
    if criteres.get("type"):
        filtre["room_type"] = criteres["type"]
    if criteres.get("voyageurs_min"):
        filtre["accommodates"] = {"$gte": criteres["voyageurs_min"]}
    if criteres.get("equipements"):
        # $and de conditions d'égalité plutôt que $all : $vectorSearch (2.4) ne connaît pas $all
        filtre["$and"] = [{"amenities": e} for e in criteres["equipements"]]
    return filtre


def rechercher_filtres(criteres, k=20):
    """Les k annonces qui respectent les critères, les mieux notées d'abord (un curseur)."""
    return (listings.find(construire_filtre(criteres), CHAMPS)
            .sort([("review_scores_rating", -1), ("number_of_reviews", -1)])
            .limit(k))


# ---------------------------------------------------------------- 2.2 Autour d'un lieu
def rechercher_autour(point, rayon_m, criteres, k=20):
    """Les k annonces les plus proches de point ([lon, lat]), à moins de rayon_m mètres."""
    return list(listings.aggregate([
        {"$geoNear": {"near": {"type": "Point", "coordinates": point},
                      "distanceField": "distance", "maxDistance": rayon_m,
                      "query": construire_filtre(criteres)}},
        {"$limit": k},
        {"$project": {**CHAMPS, "distance": 1}},
    ]))


# ---------------------------------------------------------------- 2.3 Mots-clés
def rechercher_texte(q, criteres, k=20):
    """Recherche par mots-clés (index texte), les plus pertinentes d'abord (un curseur)."""
    return (listings.find({"$text": {"$search": q}, **construire_filtre(criteres)},
                          {**CHAMPS, "score": {"$meta": "textScore"}})
            .sort([("score", {"$meta": "textScore"})])
            .limit(k))


# ---------------------------------------------------------------- 2.4 Le sens
def rechercher_sens(q, criteres, k=20, num_candidates=None, exact=False):
    """Recherche par le sens ($vectorSearch), avec les critères en pré-filtrage."""
    etape = {"index": "vector_index", "path": "embedding",
             "queryVector": vecteur_requete(q), "limit": k}
    if exact:
        etape["exact"] = True
    else:
        etape["numCandidates"] = num_candidates or 20 * k
    filtre = construire_filtre(criteres)
    if filtre:
        etape["filter"] = filtre
    return list(listings.aggregate([
        {"$vectorSearch": etape},
        {"$project": {**CHAMPS, "score": {"$meta": "vectorSearchScore"}}},
    ]))


def similaires(listing_id, k=6):
    """Les k annonces dont la description a le sens le plus proche de celle de listing_id."""
    doc = listings.find_one({"_id": listing_id}, {"embedding": 1})
    if doc is None or "embedding" not in doc:
        return []
    return list(listings.aggregate([
        {"$vectorSearch": {"index": "vector_index", "path": "embedding",
                           "queryVector": doc["embedding"], "numCandidates": 20 * (k + 1),
                           "limit": k + 1}},
        {"$match": {"_id": {"$ne": listing_id}}},      # l'annonce elle-même est la plus proche
        {"$limit": k},
        {"$project": {**CHAMPS, "score": {"$meta": "vectorSearchScore"}}},
    ]))


# ---------------------------------------------------------------- 2.5 Les statistiques
def facettes(criteres):
    """Statistiques sur TOUTES les annonces qui respectent les critères, en un seul pipeline."""
    return listings.aggregate([
        {"$match": construire_filtre(criteres)},
        {"$facet": {
            "total": [{"$count": "n"}],
            "par_type": [{"$group": {"_id": "$room_type", "n": {"$sum": 1}}},
                         {"$sort": {"n": -1}}],
            "par_quartier": [{"$group": {"_id": "$neighbourhood_cleansed", "n": {"$sum": 1},
                                         "prix_median": {"$median": {"input": "$price",
                                                                     "method": "approximate"}}}},
                             {"$sort": {"n": -1}}, {"$limit": 8}],
            "par_prix": [{"$match": {"price": {"$exists": True}}},
                         {"$bucket": {"groupBy": "$price",
                                      "boundaries": [0, 50, 100, 150, 200, 300, 500, 1000, 100000],
                                      "output": {"n": {"$sum": 1}}}}],
        }},
    ]).next()
