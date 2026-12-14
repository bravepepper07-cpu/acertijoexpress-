#!/usr/bin/env bash
# Produce los guiones de content/inbox de uno en uno. Tras cada video: subir en privado,
# abrir su Issue de revision, cifrar y hacer commit, para no perder nada si el trabajo se corta.
set -uo pipefail
git config user.name "ytf-bot"; git config user.email "ytf-bot@users.noreply.github.com"
INICIO=$(date +%s); LIMITE=$((300*60))   # deja margen antes del tope de la ejecucion
mkdir -p tts_cache && find tts_cache -type f -mtime +3 -delete

guardar() {
  mkdir -p review
  for d in output/*/; do [ -d "$d" ] || continue; id=$(basename "$d"); mkdir -p review/$id
    cp $d/*.jpg $d/*.json $d/*.srt review/$id/ 2>/dev/null || true; done
  python -m ytf.vault lock
  python scripts/muestra.py || true
  git add -A data content review; git add -A muestras 2>/dev/null || true
  git commit -qm "Produccion automatica: $1" || echo "sin cambios"
  # los archivos cifrados cambian de bytes en cada guardado: si otro trabajo guardo antes, gana lo nuestro
  for i in 1 2 3; do
    if git pull -q --rebase -X theirs; then git push -q && break; else git rebase --abort 2>/dev/null; fi
    sleep 5
  done || echo "no se pudo hacer push"
  python -m ytf.vault unlock
}

subir() {
  [ -f data/secrets/token.enc ] || return 0
  # se re-renderiza una sola vez por ejecucion (antes se repetia tras cada video y rehacia la fila entera)
  if [ ! -f /tmp/ytf_rebuild_hecho ]; then
    # primero las muestras pedidas (se guardan de inmediato), luego el resto de la fila del dia
    if [ -f muestras.txt ]; then python -m ytf.cli rebuild-missing --solo-muestras; guardar "muestras"; fi
    python -m ytf.cli rebuild-missing; touch /tmp/ytf_rebuild_hecho
  fi
  python -m ytf.cli upload-pending || echo "fallo la subida (se reintenta despues)"
}

# videos que hay que rehacer (por ejemplo, tras corregir la voz): se vuelven a producir y subir
if [ -f rehacer.txt ]; then python -m ytf.cli rehacer $(cat rehacer.txt) && git rm -q rehacer.txt; fi
subir; python scripts/review_issues.py; guardar "pendientes"
while ls content/inbox/*.json >/dev/null 2>&1; do
  if [ $(( $(date +%s) - INICIO )) -gt $LIMITE ]; then echo "tiempo agotado; sigue en la proxima ejecucion"; break; fi
  python -m ytf.cli produce-inbox --limit 1
  if [ $? -eq 3 ]; then echo "la fuente de clips no responde: se reintenta en la proxima ejecucion"; break; fi
  subir
  python scripts/review_issues.py
  guardar "un video"
  rm -f output/*/*.mp4.part 2>/dev/null; true
done
