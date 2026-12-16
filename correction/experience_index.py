"""CORRECTION partie 2.1 : l'expérience « quel index pour cette recherche ? », mesurée automatiquement.

  python correction/experience_index.py

Même recherche que dans le front (mode « Filtres seuls », Popincourt, prix max 150, 20 résultats
triés par note), avec un seul index composé présent à la fois. Laisse l'index ESR en place.
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE / "correction"), str(RACINE / "app")]
import recherche  # noqa: E402
from base import listings  # noqa: E402
from serveur import resume_plan  # noqa: E402

CRITERES = {"prix_max": 150, "quartier": "Popincourt"}
GARDES = {"_id_", "texte_fr", "location_2dsphere"}       # index des autres parties, sans effet ici
CONFIGS = {
    "1 aucun": None,
    "2 {price}": [("price", 1)],
    "3 {quartier, prix}": [("neighbourhood_cleansed", 1), ("price", 1)],
    "4 {quartier, note, avis, prix}": [("neighbourhood_cleansed", 1), ("review_scores_rating", -1),
                                       ("number_of_reviews", -1), ("price", 1)],
    "(C) {prix, quartier}": [("price", 1), ("neighbourhood_cleansed", 1)],
}

print(f"Annonces qui respectent le filtre : {listings.count_documents(recherche.construire_filtre(CRITERES))}")
print(f"{'index':32} {'étapes':48} {'clés':>6} {'docs':>6} {'ms':>4}")
for nom, cles in list(CONFIGS.items()) + [("(fin) 4 remis en place", CONFIGS["4 {quartier, note, avis, prix}"])]:
    for i in listings.list_indexes():
        if i["name"] not in GARDES:
            listings.drop_index(i["name"])
    if cles:
        listings.create_index(cles)
    curseur = recherche.rechercher_filtres(CRITERES, 20)
    curseur.clone().explain()                            # échauffement
    p = resume_plan(curseur.explain())
    print(f"{nom:32} {p['etapes']:48} {p['cles_lues']:>6} {p['docs_lus']:>6} {p['ms']:>4}")
