"""CORRECTION partie 2.4 : le duel mots-clés / sens, pré- et post-filtrage, négation (sorties pour le corrigé)."""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE / "correction"), str(RACINE / "app")]
from recherche import construire_filtre, rechercher_sens, rechercher_texte  # noqa: E402
from base import listings, vecteur_requete  # noqa: E402


def court(docs):
    for i, d in enumerate(docs, 1):
        prix = f"{d['price']:.0f} €" if d.get("price") else "?"
        print(f"  {i}. [{d.get('score', 0):.3f}] {prix:>6} | {d['neighbourhood_cleansed'][:18]:<18} | {d['name'][:50]}")
        print(f"       {d['description'][:95]}")


for q in ["appartement silencieux", "quiet flat near a park", "idéal pour télétravailler", "Montmartre"]:
    print(f"\n### « {q} »\n--- mots-clés")
    court(list(rechercher_texte(q, {}, 5)))
    print("--- sens")
    court(rechercher_sens(q, {}, 5))

Q, C = "appartement calme avec balcon près d'un parc", {"prix_max": 150, "quartier": "Popincourt"}
pre = rechercher_sens(Q, C, 20)
post = list(listings.aggregate([
    {"$vectorSearch": {"index": "vector_index", "path": "embedding", "queryVector": vecteur_requete(Q),
                       "numCandidates": 400, "limit": 20}},
    {"$match": construire_filtre(C)}]))
print(f"\nPré-filtrage : {len(pre)} résultats / post-filtrage : {len(post)}")

for a, b in [("appartement avec ascenseur", "appartement sans ascenseur"),
             ("logement avec animaux acceptés", "logement où les animaux sont interdits")]:
    ra, rb = rechercher_sens(a, {}, 20), rechercher_sens(b, {}, 20)
    print(f"« {a} » / « {b} » : {len({d['_id'] for d in ra} & {d['_id'] for d in rb})}/20 en commun")
