"""CORRECTION partie 4 : duel recherche sémantique contre mots-clés."""
from recherche import recherche_texte, recherche_vecteur
from lab import show

REQUETES = [
    "appartement silencieux",
    "quiet flat near a park",
    "idéal pour télétravailler",
    "logement pour une famille avec enfants",
    "Montmartre",
]

for q in REQUETES:
    print("#" * 100)
    print(f"REQUÊTE : « {q} »")
    print("--- Mots-clés ($text)")
    show(recherche_texte(q, 5), n_chars=90)
    print("--- Sémantique ($vectorSearch)")
    show(recherche_vecteur(q, 5), n_chars=90)
