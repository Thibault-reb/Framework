"""Serveur web de la barre de recherche (fourni, à ne pas modifier).

Il sert la page app/static/index.html et une petite API JSON. Chaque route appelle
une fonction de app/recherche.py, celle que VOUS écrivez : tant qu'elle n'est pas
écrite, le front affiche « À implémenter ».

  python app/serveur.py                -> http://localhost:8000 (votre version)
  python app/serveur.py --correction   -> la version de l'enseignant (correction/)

Depuis votre PC :  ssh -i key.pem -L 8000:localhost:8000 ubuntu@<IP_FLOTTANTE>, puis ouvrez
http://localhost:8000 dans votre navigateur.
"""
import sys
import time
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from pymongo.errors import PyMongoError

ICI = Path(__file__).resolve().parent
if "--correction" in sys.argv:
    sys.path.insert(0, str(ICI.parent / "correction"))
import recherche  # noqa: E402  (app/recherche.py, ou correction/recherche.py avec --correction)
from base import listings, requetes_disponibles  # noqa: E402

LIEUX = {
    "Tour Eiffel": [2.2945, 48.8584],
    "Louvre": [2.3376, 48.8606],
    "Notre-Dame": [2.3499, 48.8530],
    "Sacré-Cœur": [2.3431, 48.8867],
    "Gare de Lyon": [2.3733, 48.8443],
    "Gare du Nord": [2.3553, 48.8809],
}
EQUIPEMENTS = ["Wifi", "Kitchen", "Washer", "Elevator", "Air conditioning", "Pets allowed"]

app = Flask(__name__, static_folder=str(ICI / "static"))


def criteres_de_la_requete():
    a = request.args
    return {
        "prix_max": float(a["prix_max"]) if a.get("prix_max") else None,
        "quartier": a.get("quartier") or None,
        "type": a.get("type") or None,
        "voyageurs_min": int(a["voyageurs_min"]) if a.get("voyageurs_min") else None,
        "equipements": [e for e in a.get("equipements", "").split(",") if e],
    }


def en_json(doc):
    """Un document MongoDB -> un objet JSON pour le navigateur."""
    d = dict(doc)
    d["_id"] = str(d["_id"])      # les identifiants Airbnb dépassent la précision des nombres JavaScript
    d["description"] = d.get("description", "")[:280]
    d.pop("embedding", None)
    return d


def resume_plan(explication):
    """Extrait l'essentiel d'un explain() : les étapes, l'index utilisé, ce qui a été lu."""
    plan = explication["queryPlanner"]["winningPlan"]
    plan = plan.get("queryPlan", plan)
    etapes, index = [], None
    while plan:
        etapes.append(plan["stage"])
        index = plan.get("indexName", index)
        plan = plan.get("inputStage")
    stats = explication["executionStats"]
    return {"etapes": " ← ".join(etapes), "index": index, "renvoyes": stats["nReturned"],
            "docs_lus": stats["totalDocsExamined"], "cles_lues": stats["totalKeysExamined"],
            "ms": stats["executionTimeMillis"]}


def executer(fonction):
    """Appelle une fonction de recherche.py et transforme les erreurs en messages pour le front."""
    try:
        return fonction()
    except NotImplementedError as e:
        return jsonify({"todo": str(e) or "fonction à implémenter dans app/recherche.py"})
    except KeyError as e:
        return jsonify({"erreur": str(e.args[0]) if e.args else str(e)})
    except PyMongoError as e:
        return jsonify({"erreur": f"MongoDB : {e}"})


@app.route("/")
def accueil():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/meta")
def meta():
    index = [i["name"] for i in listings.list_indexes()]
    try:
        index_recherche = {i["name"]: i.get("status") for i in listings.list_search_indexes()}
    except PyMongoError:
        index_recherche = {}
    return jsonify({
        "quartiers": sorted(listings.distinct("neighbourhood_cleansed")),
        "types": sorted(listings.distinct("room_type")),
        "lieux": list(LIEUX), "equipements": EQUIPEMENTS,
        "requetes_sens": list(requetes_disponibles()),
        "annonces": listings.estimated_document_count(),
        "index": index, "index_recherche": index_recherche,
        "version": "correction" if "--correction" in sys.argv else "étudiant",
    })


@app.route("/api/recherche")
def api_recherche():
    def calcul():
        mode, q = request.args.get("mode", "filtres"), request.args.get("q", "").strip()
        k = int(request.args.get("k", 20))
        criteres, plan = criteres_de_la_requete(), None
        t0 = time.perf_counter()
        if mode in ("filtres", "texte"):
            if mode == "texte" and not q:
                return jsonify({"erreur": "Tapez des mots-clés."})
            curseur = (recherche.rechercher_filtres(criteres, k) if mode == "filtres"
                       else recherche.rechercher_texte(q, criteres, k))
            docs = list(curseur.clone())
            ms = (time.perf_counter() - t0) * 1000
            plan = resume_plan(curseur.explain())
        elif mode == "autour":
            lieu = request.args.get("lieu", "Tour Eiffel")
            docs = recherche.rechercher_autour(LIEUX[lieu], float(request.args.get("rayon", 500)),
                                               criteres, k)
            ms = (time.perf_counter() - t0) * 1000
        elif mode == "sens":
            docs = recherche.rechercher_sens(q, criteres, k)
            ms = (time.perf_counter() - t0) * 1000
        else:
            return jsonify({"erreur": f"mode inconnu : {mode}"})
        return jsonify({"resultats": [en_json(d) for d in docs], "ms": round(ms, 1), "plan": plan,
                        "lieu": LIEUX.get(request.args.get("lieu")) if mode == "autour" else None})
    return executer(calcul)


@app.route("/api/facettes")
def api_facettes():
    def calcul():
        t0 = time.perf_counter()
        f = recherche.facettes(criteres_de_la_requete())
        f["ms"] = round((time.perf_counter() - t0) * 1000, 1)
        return jsonify(f)
    return executer(calcul)


@app.route("/api/similaires/<listing_id>")
def api_similaires(listing_id):
    def calcul():
        cle = int(listing_id) if listing_id.isdigit() else listing_id
        return jsonify({"resultats": [en_json(d) for d in recherche.similaires(cle)]})
    return executer(calcul)


if __name__ == "__main__":
    print(f"Version : {'CORRECTION' if '--correction' in sys.argv else 'étudiant (app/recherche.py)'}")
    print("Ouvrez http://localhost:8000 (depuis votre PC : ssh -i key.pem -L 8000:localhost:8000 ubuntu@<IP_FLOTTANTE>)")
    # use_reloader : le serveur redémarre tout seul quand vous enregistrez recherche.py
    app.run(host="0.0.0.0", port=8000, debug=False, use_reloader=True)
