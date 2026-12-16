"""Comprendre les embeddings : à quel point des phrases sont-elles « proches » ? (fourni, partie 2.4)

  python src/similarite.py

Les vecteurs de ces phrases ont été calculés par le modèle d'IA qui a produit ceux des
annonces (paraphrase-multilingual-MiniLM-L12-v2). Ils sont lus dans data/requetes.json.
"""
import json
from pathlib import Path

import numpy as np

VECTEURS = json.loads((Path(__file__).resolve().parent.parent / "data" / "requetes.json")
                      .read_text(encoding="utf-8"))["requetes"]
PHRASES = [
    "appartement au calme, loin du bruit",            # 0
    "logement silencieux",                            # 1
    "quiet flat",                                     # 2
    "studio en plein cœur de Pigalle, très animé",    # 3
    "recette de la tarte aux pommes",                 # 4
]

v = np.array([VECTEURS[p] for p in PHRASES])
print("Forme :", v.shape, "  début du vecteur 0 :", v[0][:6].round(3))
print("Longueur de chaque vecteur :", np.linalg.norm(v, axis=1).round(3))

sim = v @ v.T      # vecteurs de longueur 1 : le produit scalaire EST la similarité cosinus
print("\nSimilarité cosinus (1 = même sens, 0 = sans rapport)")
print("      " + "".join(f"{j:>7}" for j in range(len(PHRASES))))
for i, p in enumerate(PHRASES):
    print(f"{i:>4}  " + "".join(f"{sim[i][j]:7.2f}" for j in range(len(PHRASES))) + f"   {p}")
