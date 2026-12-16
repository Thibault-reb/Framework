"""Expérience : recherche approchée (ANN) contre recherche exacte (ENN) (fourni, partie 3.1).

  python app/experience_ann.py

Utilise VOTRE fonction rechercher_sens (app/recherche.py, paramètres num_candidates et exact).
Pour chaque valeur de numCandidates : le rappel@10 (combien des 10 vrais plus proches voisins
sont retrouvés) et le temps moyen d'une recherche.
"""
import sys
import time
from pathlib import Path

if "--correction" in sys.argv:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "correction"))
from recherche import rechercher_sens  # noqa: E402

REQUETES = [
    "appartement silencieux", "quiet flat near a park", "idéal pour télétravailler",
    "logement pour une famille avec enfants", "studio lumineux sous les toits",
    "loft industriel pour un groupe d'amis", "chambre chez l'habitant pas chère",
    "vue sur la tour Eiffel", "cozy flat near the Marais", "appartement de luxe avec terrasse",
]
K, REPETITIONS = 10, 3
SANS_CRITERE = {}


def mesure(**params):
    """Renvoie (temps moyen en ms, {requête: ensemble des _id trouvés})."""
    resultats, temps = {}, []
    for q in REQUETES:
        for _ in range(REPETITIONS):
            t0 = time.perf_counter()
            res = rechercher_sens(q, SANS_CRITERE, k=K, **params)
            temps.append((time.perf_counter() - t0) * 1000)
        resultats[q] = {d["_id"] for d in res}
    return sum(temps) / len(temps), resultats


mesure(exact=True)                        # échauffement (caches)
t_exact, verite = mesure(exact=True)      # la « vérité » : les 10 vrais plus proches voisins

print(f"{'numCandidates':>14} | {'rappel@10':>9} | {'temps moyen':>11}")
print("-" * 42)
for nc in [10, 20, 50, 100, 200, 500, 1000]:
    t, res = mesure(num_candidates=nc)
    rappel = sum(len(res[q] & verite[q]) for q in REQUETES) / (K * len(REQUETES))
    print(f"{nc:>14} | {rappel:>9.2f} | {t:>8.1f} ms")
print(f"{'exact':>14} | {1:>9.2f} | {t_exact:>8.1f} ms")
