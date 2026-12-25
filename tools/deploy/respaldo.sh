#!/bin/bash
# Ejecutar como root. Guarda la base y conserva 14 días.
set -euo pipefail
umask 077
d=/root/respaldos/rinogest; mkdir -p "$d"
f="$d/rinogest_$(date +%F_%H%M).dump"
sudo -u postgres pg_dump -Fc rinogest > "$f.tmp" && mv "$f.tmp" "$f"
find "$d" -name '*.dump' -mtime +14 -delete
