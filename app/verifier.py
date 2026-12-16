"""Vérifie vos fonctions de app/recherche.py (fourni).

  python app/verifier.py                 toutes les vérifications
  python app/verifier.py 2.1 2.4         seulement certaines parties
  python app/verifier.py --correction    vérifie la version de l'enseignant

Un ✅ veut dire que votre fonction donne les résultats attendus sur les données du TP.
Un ❌ donne un indice. Un ⏳ veut dire que la fonction n'est pas encore écrite.
"""
import sys
import traceback
from pathlib import Path

from pymongo.cursor import Cursor

sys.stdout.reconfigure(encoding="utf-8")       # emojis lisibles même dans une console Windows

ICI = Path(__file__).resolve().parent
if "--correction" in sys.argv:
    sys.path.insert(0, str(ICI.parent / "correction"))
import recherche as r  # noqa: E402
from base import listings  # noqa: E402

CLIENT = {"prix_max": 150, "type": "Entire home/apt", "voyageurs_min": 4, "equipements": ["Washer"]}
VIDE = {"prix_max": None, "quartier": None, "type": None, "voyageurs_min": None, "equipements": []}
EIFFEL = [2.2945, 48.8584]
bilan = {"ok": 0, "ko": 0, "todo": 0}


def verifier(nom, condition, indice=""):
    bilan["ok" if condition else "ko"] += 1
    print(f"  {'✅' if condition else '❌'} {nom}" + ("" if condition else f"\n       → {indice}"))


def partie(numero, titre, prerequis=None):
    def decorateur(f):
        def lancer():
            if len(sys.argv) > 1 and not any(a == numero for a in sys.argv[1:] if not a.startswith("--")) \
                    and any(not a.startswith("--") for a in sys.argv[1:]):
                return
            print(f"\n{numero} {titre}")
            if prerequis and not prerequis():
                print("  ⚠️  prérequis manquant : relisez le début de la partie dans le sujet")
                bilan["ko"] += 1
                return
            try:
                f()
            except NotImplementedError as e:
                bilan["todo"] += 1
                print(f"  ⏳ pas encore écrite ({e})")
            except Exception:  # noqa: BLE001
                bilan["ko"] += 1
                print("  ❌ erreur pendant l'exécution :")
                print("     " + traceback.format_exc().strip().replace("\n", "\n     "))
        return lancer
    return decorateur


def index_present(cle):
    return any(cle in i["key"].values() for i in listings.list_indexes())


def index_vectoriel_pret():
    try:
        return any(i.get("queryable") for i in listings.list_search_indexes("vector_index"))
    except Exception:  # noqa: BLE001
        return False


@partie("2.1", "Les filtres")
def p21():
    verifier("aucun critère -> filtre vide", r.construire_filtre(VIDE) == {},
             "si aucun critère n'est renseigné, le filtre doit être {}")
    n = listings.count_documents(r.construire_filtre(CLIENT))
    verifier(f"requête du client : 348 annonces (vous : {n})", n == 348,
             "prix <= 150 (et pas < 150), logement entier, au moins 4 voyageurs, avec Washer")
    n = listings.count_documents(r.construire_filtre({**CLIENT, "quartier": "Popincourt",
                                                      "equipements": ["Washer", "Wifi"]}))
    verifier(f"+ Popincourt, Wifi ET Washer : 34 annonces (vous : {n})", n == 34,
             "les équipements doivent TOUS être présents (un $and d'égalités)")
    cur = r.rechercher_filtres(CLIENT, 5)
    verifier("rechercher_filtres renvoie un curseur", isinstance(cur, Cursor),
             "renvoyez listings.find(...)...limit(k), sans list()")
    docs = list(cur.clone()) if isinstance(cur, Cursor) else list(cur)
    verifier(f"5 résultats (vous : {len(docs)})", len(docs) == 5, "pensez à .limit(k)")
    verifier("pas de champ embedding dans les résultats", all("embedding" not in d for d in docs),
             "utilisez la projection CHAMPS")
    notes = [(d.get("review_scores_rating", 0), d.get("number_of_reviews", 0)) for d in docs]
    verifier("triés par note puis par nombre d'avis, décroissants", notes == sorted(notes, reverse=True),
             'sort([("review_scores_rating", -1), ("number_of_reviews", -1)])')
    verifier("1er résultat : « Very nice apt near Latin Quarter… »",
             bool(docs) and docs[0]["name"].startswith("Very nice apt near Latin"), "vérifiez le tri")


@partie("2.2", "Autour d'un lieu", lambda: index_present("2dsphere"))
def p22():
    docs = r.rechercher_autour(EIFFEL, 500, VIDE, 200)
    verifier(f"79 annonces à moins de 500 m de la tour Eiffel (vous : {len(docs)})", len(docs) == 79,
             "maxDistance est en mètres ; coordonnées [longitude, latitude]")
    d = [x.get("distance", -1) for x in docs]
    verifier("chaque résultat a une distance, croissante et <= 500 m",
             bool(d) and d == sorted(d) and 0 <= d[0] and d[-1] <= 500, 'distanceField: "distance"')
    n = len(r.rechercher_autour(EIFFEL, 500, {**VIDE, "prix_max": 150}, 200))
    verifier(f"dont 3 à 150 € maximum (vous : {n})", n == 3, "passez le filtre dans l'option query de $geoNear")


@partie("2.3", "Mots-clés", lambda: index_present("text"))
def p23():
    cur = r.rechercher_texte("calme", VIDE, 5)
    verifier("rechercher_texte renvoie un curseur", isinstance(cur, Cursor), "sans list()")
    n = len(list(r.rechercher_texte("calme", VIDE, 5000)))
    verifier(f"« calme » : 1791 annonces (vous : {n})", n == 1791, "opérateur $text / $search")
    n = len(list(r.rechercher_texte("calme", {**VIDE, "quartier": "Popincourt"}, 5000)))
    verifier(f"« calme » dans Popincourt : 212 annonces (vous : {n})", n == 212,
             "combinez $text et le filtre des critères dans le même find")
    docs = list(r.rechercher_texte("calme", VIDE, 10))
    s = [x.get("score", 0) for x in docs]
    verifier("triés par score textScore décroissant", bool(s) and s == sorted(s, reverse=True),
             'projetez et triez sur {"$meta": "textScore"}')


@partie("2.4", "Le sens", index_vectoriel_pret)
def p24():
    docs = r.rechercher_sens("appartement silencieux", VIDE, 5)
    verifier(f"5 résultats (vous : {len(docs)})", len(docs) == 5, "limit: k")
    s = [x.get("score", 0) for x in docs]
    verifier("scores entre 0 et 1, décroissants", bool(s) and s == sorted(s, reverse=True) and 0 < s[-1] <= 1,
             'projetez {"$meta": "vectorSearchScore"}')
    exacts = r.rechercher_sens("appartement silencieux", VIDE, 5, exact=True)
    verifier("exact=True fonctionne et retrouve les mêmes 5 annonces",
             {x["_id"] for x in exacts} == {x["_id"] for x in docs},
             '"exact": True, sans numCandidates')
    docs = r.rechercher_sens("appartement silencieux", {**CLIENT, "quartier": "Popincourt"}, 10)
    ok = all(x["neighbourhood_cleansed"] == "Popincourt" and x["price"] <= 150 for x in docs)
    verifier(f"pré-filtrage : 10 résultats, tous dans Popincourt à <= 150 € (vous : {len(docs)})",
             ok and len(docs) == 10, "passez construire_filtre(criteres) dans l'option filter de $vectorSearch")
    voisins = r.similaires(11235220, 6)
    verifier(f"similaires : 6 annonces, sans l'annonce elle-même (vous : {len(voisins)})",
             len(voisins) == 6 and all(x["_id"] != 11235220 for x in voisins),
             "demandez k + 1 voisins et écartez l'annonce de départ")


@partie("2.5", "Les statistiques")
def p25():
    f = r.facettes(VIDE)
    verifier("total : 20000", f["total"] == [{"n": 20000}], '"total": [{"$count": "n"}]')
    verifier("par_type : Entire home/apt en tête avec 17800",
             f["par_type"][0] == {"_id": "Entire home/apt", "n": 17800}, "$group puis $sort décroissant")
    verifier("par_quartier : 8 quartiers, Buttes-Montmartre en tête (2098)",
             len(f["par_quartier"]) == 8 and f["par_quartier"][0]["_id"] == "Buttes-Montmartre"
             and f["par_quartier"][0]["n"] == 2098, "$group, $sort, $limit: 8")
    n = sum(x["n"] for x in f["par_prix"])
    verifier(f"par_prix : 8 tranches, 11312 annonces avec un prix (vous : {n})",
             len(f["par_prix"]) == 8 and n == 11312, "$match sur price existant, puis $bucket")
    n = r.facettes(CLIENT)["total"]
    verifier(f"avec les critères du client : total 348 (vous : {n})", n == [{"n": 348}],
             "commencez par $match: construire_filtre(criteres)")


if __name__ == "__main__":
    print(f"Vérification de {'correction/recherche.py' if '--correction' in sys.argv else 'app/recherche.py'}")
    for p in (p21, p22, p23, p24, p25):
        p()
    print(f"\nBilan : {bilan['ok']} ✅   {bilan['ko']} ❌   {bilan['todo']} fonction(s) à écrire ⏳")
