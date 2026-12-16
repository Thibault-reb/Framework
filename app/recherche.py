"""Le moteur de la barre de recherche : C'EST CE FICHIER QUE VOUS COMPLÉTEZ (partie 2).

Chaque fonction est appelée par le serveur web (app/serveur.py) quand vous utilisez le
front. Tant qu'une fonction lève NotImplementedError, le front affiche « À implémenter ».
Le serveur redémarre tout seul quand vous enregistrez ce fichier : rechargez la page.

Vérifiez vos fonctions à tout moment :  python app/verifier.py

Les critères du formulaire arrivent sous la forme d'un dictionnaire, par exemple :
    {"prix_max": 150.0, "quartier": "Popincourt", "type": "Entire home/apt",
     "voyageurs_min": 4, "equipements": ["Wifi", "Washer"]}
Chaque clé peut valoir None (ou une liste vide) : le critère n'est alors pas appliqué.

Documentation utile :
  find, opérateurs   https://www.mongodb.com/docs/manual/reference/operator/query/
  pymongo            https://pymongo.readthedocs.io/en/stable/tutorial.html
  $geoNear           https://www.mongodb.com/docs/manual/reference/operator/aggregation/geoNear/
  $text              https://www.mongodb.com/docs/manual/reference/operator/query/text/
  $vectorSearch      https://www.mongodb.com/docs/atlas/atlas-vector-search/vector-search-stage/
  $facet             https://www.mongodb.com/docs/manual/reference/operator/aggregation/facet/
"""
from base import CHAMPS, listings, vecteur_requete  # noqa: F401  (vous en aurez besoin)


# ---------------------------------------------------------------- 2.1 Les filtres
def construire_filtre(criteres):
    """Traduit les critères du formulaire en filtre MongoDB (un dictionnaire).

    - prix_max      -> prix inférieur OU ÉGAL (champ price)
    - quartier      -> égalité (champ neighbourhood_cleansed)
    - type          -> égalité (champ room_type)
    - voyageurs_min -> au moins ce nombre de voyageurs (champ accommodates)
    - equipements   -> l'annonce a TOUS ces équipements (champ amenities, un tableau).
                       Contrainte : ce filtre servira aussi à $vectorSearch (2.4), qui ne
                       connaît pas $all. Utilisez un $and de conditions d'égalité.
    Aucun critère -> filtre vide {} (toutes les annonces).

    Résultat attendu : listings.count_documents(construire_filtre(CLIENT)) == 348,
    avec CLIENT = {"prix_max": 150, "type": "Entire home/apt", "voyageurs_min": 4,
                   "equipements": ["Washer"]}
    """
    filtre = {}
    # TODO 2.1 : ajoutez une condition par critère renseigné
    raise NotImplementedError("2.1 construire_filtre")
    return filtre


def rechercher_filtres(criteres, k=20):
    """Les k annonces qui respectent les critères, triées par note décroissante
    (review_scores_rating), puis par nombre d'avis décroissant (number_of_reviews).

    Renvoyez le CURSEUR (le résultat de find(...)...), sans le transformer en liste :
    le serveur en a besoin pour afficher le plan d'exécution (explain).
    Projection : CHAMPS (surtout pas le vecteur de 4,8 Ko de chaque annonce).
    """
    # TODO 2.1 : listings.find(filtre, projection).sort(...).limit(...)
    raise NotImplementedError("2.1 rechercher_filtres")


# ---------------------------------------------------------------- 2.2 Autour d'un lieu
def rechercher_autour(point, rayon_m, criteres, k=20):
    """Les k annonces les plus proches de point ([longitude, latitude]), à moins de
    rayon_m mètres, qui respectent les critères, de la plus proche à la plus lointaine.

    Renvoyez une LISTE de documents, chacun avec un champ "distance" (en mètres).
    Indice : un pipeline d'agrégation qui commence par $geoNear (options near,
    distanceField, maxDistance, query), puis $limit et $project.
    Prérequis : l'index 2dsphere sur location (partie 2.2 du sujet).
    """
    # TODO 2.2
    raise NotImplementedError("2.2 rechercher_autour")


# ---------------------------------------------------------------- 2.3 Mots-clés
def rechercher_texte(q, criteres, k=20):
    """Recherche par mots-clés q (opérateur $text), combinée aux critères, les plus
    pertinentes d'abord (score {"$meta": "textScore"}, à projeter ET à trier).

    Renvoyez le CURSEUR (comme rechercher_filtres). Prérequis : l'index texte (2.3).
    """
    # TODO 2.3
    raise NotImplementedError("2.3 rechercher_texte")


# ---------------------------------------------------------------- 2.4 Le sens
def rechercher_sens(q, criteres, k=20, num_candidates=None, exact=False):
    """Recherche par le sens : les k annonces dont le vecteur est le plus proche de
    celui de la requête q (vecteur_requete(q)), avec les critères en PRÉ-filtrage.

    Pipeline : une étape $vectorSearch (index "vector_index", path "embedding",
    queryVector, limit, filter si des critères sont renseignés), puis un $project
    de CHAMPS et du score {"$meta": "vectorSearchScore"}.
    - exact=False : recherche approchée, avec numCandidates = num_candidates,
                    ou 20 * k si num_candidates vaut None ;
    - exact=True  : recherche exacte ("exact": True, et PAS de numCandidates).
    Renvoyez une LISTE.
    """
    # TODO 2.4
    raise NotImplementedError("2.4 rechercher_sens")


def similaires(listing_id, k=6):
    """Les k annonces dont la description a le sens le plus proche de celle de
    l'annonce listing_id, SANS l'annonce elle-même. Renvoyez une LISTE.

    Indice : le vecteur de requête est… le champ embedding de l'annonce. Elle sera
    forcément sa propre voisine la plus proche : demandez-en une de plus et écartez-la.
    """
    # TODO 2.4
    raise NotImplementedError("2.4 similaires")


# ---------------------------------------------------------------- 2.5 Les statistiques
def facettes(criteres):
    """Statistiques sur TOUTES les annonces qui respectent les critères, calculées par
    UN SEUL pipeline d'agrégation : $match, puis $facet avec quatre sous-pipelines.

    Renvoyez un dictionnaire (le seul document produit par le pipeline) :
      "total"        : [{"n": nombre d'annonces}]                       ($count)
      "par_type"     : [{"_id": room_type, "n": ...}], du plus fréquent au moins fréquent
      "par_quartier" : [{"_id": quartier, "n": ..., "prix_median": ...}], les 8 plus fréquents
                       (prix médian : {"$median": {"input": "$price", "method": "approximate"}})
      "par_prix"     : [{"_id": borne basse, "n": ...}] avec $bucket, bornes
                       [0, 50, 100, 150, 200, 300, 500, 1000, 100000], annonces avec un prix seulement
    """
    # TODO 2.5
    raise NotImplementedError("2.5 facettes")
