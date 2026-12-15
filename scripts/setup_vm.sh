#!/usr/bin/env bash
# Installation complète d'une VM OpenStack Ubuntu 24.04 pour le TP.
# Usage (depuis la racine du dépôt) :  bash scripts/setup_vm.sh
set -euo pipefail
cd "$(dirname "$0")/.."

echo "=== 1/5 Paquets système ==="
sudo apt-get update -q
sudo apt-get install -y -q ca-certificates curl git python3-venv python3-pip

echo "=== 2/5 Docker Engine (dépôt officiel Docker) ==="
if ! command -v docker >/dev/null 2>&1; then
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update -q
  sudo apt-get install -y -q docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
sudo usermod -aG docker "$USER"

echo "=== 3/5 Noms des nœuds du replica set (mongo1, mongo2, mongo3 -> 127.0.0.1) ==="
grep -q "mongo1 mongo2 mongo3" /etc/hosts || echo "127.0.0.1 mongo1 mongo2 mongo3" | sudo tee -a /etc/hosts

echo "=== 4/5 Téléchargement des images Docker (en arrière-plan) ==="
sudo docker compose pull -q > /tmp/docker_pull.log 2>&1 &
PULL_PID=$!

echo "=== 5/5 Environnement Python (.venv) ==="
python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
# torch version CPU : évite plusieurs Go de bibliothèques GPU inutiles
.venv/bin/pip install -q torch --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -q -r requirements.txt
# Pré-téléchargement du modèle d'embeddings (~470 Mo)
.venv/bin/python -c "from sentence_transformers import SentenceTransformer; \
SentenceTransformer('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'); print('Modèle OK')"

echo "Attente de la fin du téléchargement des images..."
wait $PULL_PID && echo "Images OK"

echo
echo "Installation terminée."
echo ">>> Déconnectez-vous puis reconnectez-vous en SSH (pour utiliser docker sans sudo),"
echo ">>> puis lancez :  bash scripts/start.sh"
