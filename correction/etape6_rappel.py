"""CORRECTION partie 6 : recherche approchée (ANN) contre exacte (ENN)."""
from recherche import recherche_vecteur
from lab import Chrono, embed

REQUETES = [
    "appartement calme avec balcon", "studio lumineux sous les toits",
    "loft industriel pour un groupe d'amis", "chambre chez l'habitant pas chère",
    "vue sur la tour Eiffel", "proche des gares pour un séjour d'affaires",
    "maison avec jardin pour une famille", "cozy flat near the Marais",
    "logement accessible en fauteuil roulant", "appartement de luxe avec terrasse",
]
VECTEURS = {q: embed(q) for q in REQUETES}       # on encode une fois pour toutes
K = 10
REPETITIONS = 3


def mesure(**params):
    """Renvoie (temps moyen en ms, liste des résultats par requête)."""
    resultats, temps = {}, []
    for q in REQUETES:
        for _ in range(REPETITIONS):
            with Chrono() as c:
                res = recherche_vecteur(vecteur=VECTEURS[q], k=K, **params)
            temps.append(c.ms)
        resultats[q] = {d["_id"] for d in res}
    return sum(temps) / len(temps), resultats


mesure(exact=True)                       # échauffement (caches)
t_exact, verite = mesure(exact=True)     # la « vérité » : les 10 vrais plus proches voisins

print(f"{'numCandidates':>14} | {'rappel@10':>9} | {'temps moyen':>11}")
print("-" * 42)
for nc in [10, 20, 50, 100, 200, 500, 1000]:
    t, res = mesure(num_candidates=nc)
    rappel = sum(len(res[q] & verite[q]) for q in REQUETES) / (K * len(REQUETES))
    print(f"{nc:>14} | {rappel:>9.2f} | {t:>8.1f} ms")
print(f"{'exact':>14} | {1:>9.2f} | {t_exact:>8.1f} ms")
