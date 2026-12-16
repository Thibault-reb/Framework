#!/usr/bin/env bash
# (Enseignant) Rejoue TOUT le TP avec la correction et enregistre les sorties dans correction/sorties/.
# Prérequis : conteneurs démarrés (bash infra/start.sh), .venv activé.
# Usage (depuis la racine du dépôt) :  bash correction/test_complet.sh
# Les parties 0 à 2 et 3.1 sont automatiques ; les expériences de pannes (3.3 à 3.5) se font à la main.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-python}
S=correction/sorties
mkdir -p "$S"
export PYTHONIOENCODING=utf-8
debut=$(date +%s)

echo "== 0.5 chargement";            $PY src/prepare_data.py                    | tee "$S/0_chargement.txt"
echo "== 2.1 index (expérience)";    $PY correction/experience_index.py         | tee "$S/2.1_experience_index.txt"
echo "== 2.2 / 2.3 index";           docker exec atlas mongosh airbnb --quiet --eval '
  db.listings.createIndex({location: "2dsphere"});
  db.listings.createIndex({name: "text", description: "text"}, {default_language: "french", name: "texte_fr"});'
echo "== 1 mongosh";                 docker exec atlas mongosh airbnb --quiet --eval "$(cat correction/partie1.js)" | tee "$S/1_partie1.txt"
echo "== 2.4 vecteurs";              $PY src/similarite.py                      | tee "$S/2.4_similarite.txt"
                                     $PY src/embed_listings.py                  | tee "$S/2.4_import.txt"
                                     $PY src/index_vectoriel.py                 | tee "$S/2.4_index_vectoriel.txt"
echo "== 2.1 à 2.5 vérification";    $PY app/verifier.py --correction           | tee "$S/2_verifier_correction.txt"
echo "== 2.4 duel et filtres";       $PY correction/duel.py                     | tee "$S/2.4_duel_filtres.txt"
echo "== bonus ANN";                 $PY app/experience_ann.py --correction     | tee "$S/bonus_ann.txt"
echo "== 3.1 cohérence";             $PY app/coherence.py                       | tee "$S/3.1_coherence.txt"
echo "== ressources";                docker stats --no-stream --format "{{.Name}} CPU {{.CPUPerc}} RAM {{.MemUsage}}" | tee "$S/ressources.txt"

echo "Test complet terminé en $(( $(date +%s) - debut )) s. Sorties dans $S/."
