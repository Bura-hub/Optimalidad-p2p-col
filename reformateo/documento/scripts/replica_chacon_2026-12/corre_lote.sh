#!/bin/bash
# Encargo V-R (14-dic-2026), Actividad 1.1: corre en MATLAB, en primer plano
# y con tope de reloj, cada variante de una lista sobre el codigo original de
# Chacon et al. (Documentos/copy/JoinFinal.m), y deja en RUNS/<variante>/ la
# copia del .m, el Excel del caso, cambios.txt, out.mat y consola.txt.
#
#   bash corre_lote.sh LISTA RUNS [TOPE_S]
#
# Cada linea de LISTA: nombre|hora|N=linea nueva|N=linea nueva...
# (lote0_original.txt: el codigo sin tocar). El tope (900 s por defecto) lo
# pone `timeout` por fuera: el original no tiene OutputFcn y no se le anade.
# Solo para la maquina de trabajo (Windows con MATLAB R2026b): son segundos
# por corrida y nada pesado.
set -u
AQUI="$(cd "$(dirname "$0")" && pwd)"
RAIZ="$(cd "$AQUI/../../../.." && pwd)"
LISTA="$1"; RUNS="$2"; TOPE="${3:-900}"
PY="$RAIZ/.venv/Scripts/python.exe"
MATLAB="${MATLAB:-/c/Program Files/MATLAB/R2026b/bin/matlab}"
mkdir -p "$RUNS"
while IFS= read -r linea; do
  [ -z "$linea" ] && continue
  IFS='|' read -ra c <<< "$linea"
  nombre="${c[0]}"; hora="${c[1]}"; reps=("${c[@]:2}")
  "$PY" "$AQUI/genera_variante.py" "$RUNS" "$nombre" "$hora" "${reps[@]}" > /dev/null
  d="$RUNS/$nombre"; dw=$(cygpath -w "$d")
  inicio=$(date +%s)
  timeout "$TOPE" "$MATLAB" -batch "cd('$dw'); JoinFinal; save('out.mat','x','y','timefin','CI','Di','Gj','consumidores','generadores','t_span','options','tau','tau3'); fprintf('VERSION=%s\n', version);" > "$d/consola.txt" 2>&1
  rc=$?
  echo "rc=$rc pared_s=$(( $(date +%s) - inicio )) tope_s=$TOPE" >> "$d/consola.txt"
  echo "== $nombre: $(tail -1 "$d/consola.txt") $(grep -m1 -o 'Failure at t=[0-9.e+-]*' "$d/consola.txt")"
done < "$LISTA"
