"""CORRECTION partie 2 : qu'est-ce qu'un embedding ?"""
import recherche  # noqa: F401  (ajoute src/ au chemin)
from sentence_transformers import util

from lab import Chrono, get_model, listings

model = get_model()
phrases = [
    "appartement au calme, loin du bruit",            # 0
    "logement silencieux",                            # 1
    "quiet flat",                                     # 2
    "studio en plein cœur de Pigalle, très animé",    # 3
    "recette de la tarte aux pommes",                 # 4
]
vecteurs = model.encode(phrases, normalize_embeddings=True)
print("Forme :", vecteurs.shape)
print("Début du vecteur 0 :", vecteurs[0][:6].round(3))

sim = util.cos_sim(vecteurs, vecteurs)
print("\nSimilarité cosinus (1 = même sens, 0 = sans rapport)")
print("      " + "".join(f"{j:>7}" for j in range(len(phrases))))
for i in range(len(phrases)):
    print(f"{i:>4}  " + "".join(f"{sim[i][j]:7.2f}" for j in range(len(phrases))))

# Combien de temps pour encoder des annonces ?
docs = list(listings.find({}, {"name": 1, "description": 1}).limit(500))
textes = [f"{d['name']}. {d['description']}" for d in docs]
with Chrono() as c:
    model.encode(textes, normalize_embeddings=True)
debit = len(textes) / (c.ms / 1000)
print(f"\n{len(textes)} annonces encodées en {c.ms / 1000:.1f} s -> {debit:.0f} annonces/s")
for n in [20_000, 80_000, 10_000_000]:
    print(f"  {n:>10,} annonces -> {n / debit / 60:8.1f} min")
