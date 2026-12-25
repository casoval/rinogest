#!/bin/bash
# Ejecutar como root: respalda, descarga, compila, migra y reinicia. Si algo falla, no reinicia.
set -euo pipefail
A=/opt/rinogest/app
bash $A/tools/deploy/respaldo.sh
sudo -u rinogest -H bash -ec "cd $A && git pull --ff-only
cd backend && .venv/bin/pip install -q -r requirements.txt
set -a; . ./.env; set +a; .venv/bin/alembic upgrade head
cd ../frontend && npm ci --silent && npm run build"
systemctl restart rinogest
sleep 3; systemctl is-active rinogest
