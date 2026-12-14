#!/usr/bin/env bash
# correr_chacon.sh — corridas de Chacon (A y B) y K-5 en bunnygirl.
# Diseno: Documentos/Tesis_entrega/revision_2026-12-14/tratamientos/s2_chacon_diseno.md
# Registro y ordenes: .../tratamientos/s3_guiones.md
#
# Uso, desde cualquier sitio (se situa en la raiz del repositorio), DENTRO DE tmux:
#   bash reformateo/documento/scripts/chacon_2026-12/correr_chacon.sh <tramo> [casos...]
# Tramos:
#   comprueba   plataforma, versiones, HEAD, disco y datos (no corre nada pesado)
#   k5          K-5: primero --solo-tabla, despues la via A en los 13 casos (minutos, de dia)
#   k5_via_b    K-5 via B (S0 y S1, 30 a 39 corridas de ~1 min; de dia)
#   plan_a      la muestra estratificada de M-A3 (minutos; de dia)
#   a           Corrida A, una noche; la misma orden cada noche retoma sola
#   b [casos]   Corrida B, el acoplado completo por caso (defecto: los 13); de noche
#   b_iguales   Corrida B de E0 con --arranque-acoplado iguales (el de JoinFinal.m); de noche
#   lectura     lectura de A, veredicto, comparacion de B con el reposo e informe de fallos
# Variables:
#   SECO=1      imprime cada orden y NO escribe nada (ni carpetas, ni registros)
#   PROCS=16    procesos (como mucho 16; se recorta)
#   DIA_OK=1    permite a, b y b_iguales de dia (solo con el responsable de la plataforma avisado)
#   HASTA_A=03:30  hora en que A deja de someter corridas (la ultima termina con su tope de 3 h)
#   HASTA_B=05:00  hora despues de la cual B no empieza otro caso (un caso dura ~1,5 h)
#   MATRIZ=SALIDAS_SERVIDOR/matriz_reposo   la matriz del canon
#   TE_BASE=SALIDAS_SERVIDOR/tarifa_extrema_2026-10-06/base/punto_base.csv
# Contencion (CLAUDE.md): systemd-run --user --scope -p MemoryMax=16G -p MemorySwapMax=0
#   taskset -c 16-31 nice -n 19 ionice -c 3; la plataforma se comprueba antes de cada tramo y
#   de cada caso, con env -u OMP_NUM_THREADS -u OMP_THREAD_LIMIT (C-395).
set -uo pipefail
cd "$(dirname "$0")/../../../.." || exit 2          # raiz del repositorio
RAIZ=$(pwd)
TRAMO="${1:-}"; shift || true
SECO="${SECO:-0}"
PY=.venv/bin/python
CONS=reformateo/documento/scripts/sonda/consenso
SONDA=reformateo/documento/scripts/sonda
AQUI=reformateo/documento/scripts/chacon_2026-12
BASE=SALIDAS_SERVIDOR/chacon_2026-12
OUTA=$BASE/horizonte
OUTB=$BASE/completo
OUTBI=$BASE/completo_iguales
OUTK=$BASE/k5
LOG=modelo_base/logs
MATRIZ="${MATRIZ:-SALIDAS_SERVIDOR/matriz_reposo}"
TE_BASE="${TE_BASE:-SALIDAS_SERVIDOR/tarifa_extrema_2026-10-06/base/punto_base.csv}"
export MTE_ROOT="${MTE_ROOT:-$RAIZ/MedicionesMTE_v3}"
SELLO=$(date +%F_%H%M)
PROCS="${PROCS:-16}"
if (( PROCS > 16 )); then echo "  PROCS=$PROCS se recorta a 16 (CLAUDE.md)"; PROCS=16; fi
PRE=(systemd-run --user --scope -p MemoryMax=16G -p MemorySwapMax=0 taskset -c 16-31 nice -n 19 ionice -c 3)
ENT=(env PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 MEMORIA_POR_PROCESO_GB=1.0 MTE_ROOT="$MTE_ROOT")
VERSIONES_OK="3.13.7 2.4.4 1.17.1 3.0.2"
RES="$BASE/RESUMEN.txt"
TIEMPO=(); [[ -x /usr/bin/time ]] && TIEMPO=(/usr/bin/time -v)   # memoria maxima, si GNU time esta

# Toda escritura pasa por aqui: en SECO solo se imprime.
anota() {
  local linea="[$(date '+%F %T')] $*"
  if [[ "$SECO" == "1" ]]; then echo "  [SECO] anotaria: $linea"; return 0; fi
  mkdir -p "$BASE" && echo "$linea" | tee -a "$RES"
}
crea() { if [[ "$SECO" == "1" ]]; then echo "  [SECO] mkdir -p $*"; else mkdir -p "$@"; fi; }
# corre <registro> <orden...>: la orden con la salida al registro; devuelve su codigo.
corre() {
  local reg="$1"; shift
  if [[ "$SECO" == "1" ]]; then
    printf '  [SECO] %q' "$1"; shift; printf ' %q' "$@"; printf ' > %s 2>&1\n' "$reg"
    return 0
  fi
  mkdir -p "$(dirname "$reg")"
  { echo "# $(date '+%F %T') HEAD $(git rev-parse HEAD 2>/dev/null)"; printf '# orden:'; printf ' %q' "$@"; echo; } > "$reg"
  "$@" >> "$reg" 2>&1
}

# significado <tramo> <codigo>: lo que quiere decir el codigo que se obtuvo. La
# anotacion dice solo eso, no la lista de los codigos posibles, que se leia
# como un resultado (encargo P6, 2026-12-14). En SECO no se corrio nada.
significado() {
  local t="$1" c="$2"
  if [[ "$SECO" == "1" ]]; then echo "SECO, no se corrio nada"; return 0; fi
  case "$t:$c" in
    *:124) echo "TIMEOUT: el tope de tiempo corto la orden" ;;
    *:137) echo "MATADA (SIGKILL): el tope de tiempo o el de memoria" ;;
    k5_tabla:0) echo "bien: tabla sin simular escrita, CONTROL 1 al bit" ;;
    k5_tabla:1|k5:1|k5_via_b:1) echo "EN ROJO: un control fallo o Python murio; ninguna cifra vale (ver el registro)" ;;
    k5:0|k5_via_b:0) echo "bien: ninguna evaluacion fallida y los controles al peso" ;;
    k5:3|k5_via_b:3) echo "CON EVALUACIONES FALLIDAS: ver k5_fallos.txt" ;;
    plan_a:0) echo "bien: plan escrito" ;;
    plan_a:1) echo "FALLO: falta un almacen, demasiadas horas descartadas o Python murio (ver el registro)" ;;
    plan_a:2) echo "NO SE CORRIO: ya habia un plan" ;;
    a:0) echo "PLAN COMPLETO" ;;
    a:4) echo "MEDICION INCOMPLETA: quedan corridas; se retoma con la misma orden" ;;
    a:1) echo "DETENIDA: el pool murio 3 veces o Python murio; se retoma con la misma orden (ver el registro)" ;;
    a:2) echo "NO SE CORRIO: falta el plan o no coincide con los horas_<caso>.json" ;;
    b:0|b_iguales:0) echo "bien" ;;
    b:3|b_iguales:3) echo "D38: horas con excepcion o retiro del reposo, o vencidas y sin exito por encima del 1 %; es un resultado" ;;
    b:1|b_iguales:1) echo "FALLO: Python murio (ver el registro)" ;;
    *) echo "CODIGO NO PREVISTO: ver el registro" ;;
  esac
}

plataforma_respira() {
  local guion="${ESTADO_SERVIDOR:-$HOME/bslopez/mercado-p2p/scripts/estado_servidor.sh}"
  if [[ "$SECO" == "1" ]]; then echo "  [SECO] comprobaria la plataforma con env -u OMP_NUM_THREADS -u OMP_THREAD_LIMIT $guion"; return 0; fi
  if [[ ! -x "$guion" ]]; then anota "ABORTA: no esta $guion; no se corre sin comprobar la plataforma"; return 1; fi
  local s c=0
  s="$(env -u OMP_NUM_THREADS -u OMP_THREAD_LIMIT "$guion" 2>&1)" || c=$?
  printf '%s\n' "$s" | tail -n 8
  if [[ $c -ne 0 ]] || printf '%s\n' "$s" | grep -qE '^[[:space:]]*MAL'; then
    anota "ABORTA: la plataforma MTE no respira (codigo $c o alguna linea MAL)"; return 1
  fi
  anota "plataforma: respira"
}

versiones() {
  if [[ "$SECO" == "1" ]]; then echo "  [SECO] comprobaria versiones: $VERSIONES_OK"; return 0; fi
  local v
  v=$($PY -c "import sys, numpy, scipy, pandas; print(sys.version.split()[0], numpy.__version__, scipy.__version__, pandas.__version__)" 2>&1)
  anota "versiones: $v (deben ser $VERSIONES_OK)"
  [[ "$v" == "$VERSIONES_OK" ]] || { anota "ABORTA: versiones distintas de requirements-lock.txt (H-84)"; return 1; }
}

es_de_noche() {
  if [[ "$SECO" == "1" ]]; then echo "  [SECO] comprobaria que es de noche (19:00 a 07:00) o DIA_OK=1"; return 0; fi
  [[ "${DIA_OK:-0}" == "1" ]] && return 0
  local h; h=$((10#$(date +%H)))
  (( h >= 19 || h < 7 ))
}

pasada() {   # pasada HH:MM -> 0 si ya paso (en la madrugada)
  local h=$((10#${1/:/})) n=$((10#$(date +%H%M)))
  (( n >= h && n < 1900 ))
}

segundos_hasta() {   # segundos desde ahora hasta la proxima HH:MM
  local obj; obj=$(date -d "today $1" +%s)
  local now; now=$(date +%s)
  (( obj <= now )) && obj=$(date -d "tomorrow $1" +%s)
  echo $(( obj - now ))
}

cabecera() {
  anota "=== correr_chacon $TRAMO ($*) · HEAD $(git rev-parse --short HEAD 2>/dev/null) · PROCS $PROCS · SECO $SECO ==="
  if [[ "$SECO" != "1" ]]; then
    local cambios; cambios=$(git status --porcelain -- core data scenarios gsa_directo main_simulation.py reformateo/documento/scripts/sonda 2>/dev/null)
    [[ -n "$cambios" ]] && anota "cambios sin commit en el codigo: $(echo "$cambios" | tr '\n' ';')"
  fi
  versiones || exit 2
}

case "$TRAMO" in
  comprueba)
    cabecera
    plataforma_respira || exit 2
    if [[ "$SECO" == "1" ]]; then
      echo "  [SECO] git log -1; df -h .; find \$MTE_ROOT -name '*.csv' | wc -l (73); md5sum del XM; ls $MATRIZ; sha256sum $TE_BASE"
      echo "  [SECO] $PY -u $CONS/lectura_ampliada.py --comprueba-canon $MATRIZ"
      exit 0
    fi
    anota "HEAD $(git log --oneline -1)"
    anota "disco: $(df -h . | tail -n 1)"
    anota "MTE_ROOT $MTE_ROOT: $(find "$MTE_ROOT" -name '*.csv' | wc -l) CSV (deben ser 73)"
    anota "XM: $(md5sum data/XM_*.xlsx 2>&1 | head -n 1) (debe ser a700a88cae95b07696d421a83bc5b9ed)"
    anota "matriz: $(ls "$MATRIZ" 2>&1 | tr '\n' ' ')"
    anota "punto base de TE: $(sha256sum "$TE_BASE" 2>&1)"
    corre "$LOG/chacon_comprueba_canon_$SELLO.log" $PY -u "$CONS/lectura_ampliada.py" --comprueba-canon "$MATRIZ"
    anota "comprueba canon: salio $? — $(tail -n 2 "$LOG/chacon_comprueba_canon_$SELLO.log" | tr '\n' ' ')"
    ;;

  k5)
    cabecera
    plataforma_respira || exit 2
    crea "$OUTK"
    if [[ "$SECO" != "1" && -e "$OUTK/k5_tratamientos.csv" ]]; then anota "k5: ya hay resultados en $OUTK; no se pisa"; exit 2; fi
    corre "$LOG/chacon_k5_tabla_$SELLO.log" "${PRE[@]}" timeout 1h "${ENT[@]}" \
      $PY -u -W ignore $SONDA/k5_tratamientos.py --salida-dir "$OUTK" --procesos 8 \
      --referencia "$TE_BASE" --almacen-e0 "$MATRIZ/E0/almacen" --solo-tabla
    c=$?; anota "k5 solo tabla: salio $c, $(significado k5_tabla $c)"; (( c == 0 )) || exit $c
    plataforma_respira || exit 2
    corre "$LOG/chacon_k5_$SELLO.log" "${PRE[@]}" timeout 2h "${ENT[@]}" \
      $PY -u -W ignore $SONDA/k5_tratamientos.py --salida-dir "$OUTK" --procesos 8 \
      --referencia "$TE_BASE" --almacen-e0 "$MATRIZ/E0/almacen"
    c=$?; anota "k5 via A: salio $c, $(significado k5 $c)"
    exit $c
    ;;

  k5_via_b)
    cabecera
    plataforma_respira || exit 2
    D2="$BASE/k5_via_b"
    if [[ "$SECO" != "1" && -e "$D2" ]]; then anota "k5_via_b: ya existe $D2; no se pisa"; exit 2; fi
    corre "$LOG/chacon_k5_via_b_$SELLO.log" "${PRE[@]}" timeout 3h "${ENT[@]}" \
      $PY -u -W ignore $SONDA/k5_tratamientos.py --salida-dir "$D2" --procesos 8 \
      --referencia "$TE_BASE" --almacen-e0 "$MATRIZ/E0/almacen" --via-b
    c=$?; anota "k5 via B: salio $c, $(significado k5_via_b $c)"; exit $c
    ;;

  plan_a)
    cabecera
    plataforma_respira || exit 2
    if [[ "$SECO" != "1" && -e "$OUTA/plan_horizonte.json" ]]; then anota "plan_a: ya hay plan en $OUTA; no se pisa"; exit 2; fi
    corre "$LOG/chacon_horizonte_plan_$SELLO.log" "${PRE[@]}" timeout 2h "${ENT[@]}" \
      $PY -u -W ignore $CONS/medicion_horizonte.py planifica --matriz "$MATRIZ" \
      --salida-dir "$OUTA" --semilla 20261214 --presupuesto-h 260
    c=$?; anota "plan_a: salio $c, $(significado plan_a $c)"; exit $c
    ;;

  a)
    cabecera
    es_de_noche || { anota "a: es de dia; la Corrida A va de noche (o DIA_OK=1 con la plataforma avisada)"; exit 2; }
    plataforma_respira || exit 2
    if [[ "$SECO" != "1" && ! -e "$OUTA/plan_horizonte.json" ]]; then anota "a: falta el plan; corre antes el tramo plan_a"; exit 2; fi
    TOPE=$(segundos_hasta "${HASTA_A:-03:30}")
    anota "a: somete hasta las ${HASTA_A:-03:30} ($TOPE s); $PROCS procesos; tope por corrida 10 800 s"
    corre "$LOG/chacon_horizonte_m_a3_$SELLO.log" "${PRE[@]}" timeout --kill-after=300 $(( TOPE + 10800 + 900 )) "${ENT[@]}" \
      $PY -u -W ignore $CONS/medicion_horizonte.py corre --salida-dir "$OUTA" \
      --procesos "$PROCS" --tope-total "$TOPE"
    c=$?
    anota "a: salio $c, $(significado a $c)"
    [[ "$SECO" == "1" ]] || anota "a: $(grep -E 'estados:|MEDICION INCOMPLETA|PLAN COMPLETO' "$LOG/chacon_horizonte_m_a3_$SELLO.log" | tr '\n' ' ')"
    plataforma_respira || true
    exit $c
    ;;

  b|b_iguales)
    cabecera "$@"
    es_de_noche || { anota "$TRAMO: es de dia; la Corrida B va de noche (o DIA_OK=1 con la plataforma avisada)"; exit 2; }
    declare -A OPC=( [E0]="" [E1]="--factor-generacion 3" [E2]="--factor-generacion 4"
      [E3]="--factor-generacion 5.6" [E4]="--factor-generacion 7" [E5]="--factor-generacion 10"
      [P1]="--factor-demanda 1/7" [P2]="--factor-generacion 7 --factor-demanda 7"
      [K1]="--factor-demanda 2" [I1]="--escala-agente UCC:neto_cero" [N1]="--neto-cero"
      [CV2]="--factor-cv 2" [SINU]="--excluir-agente Udenar" )
    if [[ "$TRAMO" == "b_iguales" ]]; then DEST=$OUTBI; LISTA=(E0); EXTRA=(--arranque-acoplado iguales)
    else DEST=$OUTB; EXTRA=()
      if (( $# )); then LISTA=("$@"); else LISTA=(E0 E3 E4 I1 SINU E1 E2 E5 P1 P2 K1 N1 CV2); fi
    fi
    crea "$DEST"
    for CASO in "${LISTA[@]}"; do
      [[ -v "OPC[$CASO]" ]] || { anota "$TRAMO: caso desconocido $CASO"; exit 2; }
      if [[ "$SECO" != "1" && "${DIA_OK:-0}" != "1" ]] && pasada "${HASTA_B:-05:00}"; then
        anota "$TRAMO: son mas de las ${HASTA_B:-05:00}; no se empieza $CASO (sigue otra noche)"; break
      fi
      DIR="$DEST/$CASO"
      if [[ "$SECO" != "1" && -e "$DIR/almacen" ]]; then
        anota "$TRAMO $CASO: ya existe $DIR/almacen; no se pisa (si quedo a medias, muevelo a mano a ${DIR}_cortado_$SELLO y repite)"; continue
      fi
      plataforma_respira || exit 2
      crea "$DIR/almacen"
      REG="$LOG/chacon_completo_${TRAMO}_${CASO}_$SELLO.log"
      anota "$TRAMO $CASO: empieza (${OPC[$CASO]:-sin opcion} ${EXTRA[*]:-}); registro $REG"
      # shellcheck disable=SC2086
      corre "$REG" "${PRE[@]}" timeout --kill-after=300 4h "${ENT[@]}" \
        "${TIEMPO[@]}" $PY -u -W ignore main_simulation.py --data real --full --include-c5 --no-regulado \
        --metodo acoplado --analisis-ligero --plazo-hora 15 --procesos "$PROCS" \
        --almacen "$DIR/almacen" ${OPC[$CASO]} "${EXTRA[@]}" --out-dir "$DIR"
      c=$?
      if [[ "$SECO" != "1" ]]; then
        cp "$REG" "$DIR/" 2>/dev/null
        anota "$TRAMO $CASO salio con $c, $(significado "$TRAMO" $c) — $(grep -h '\[D38\]' "$REG" | tail -n 1)"
        anota "$TRAMO $CASO memoria: $(grep -h 'Maximum resident set size' "$REG" | tail -n 1) (del proceso principal; ver tambien el muestreo de los trabajadores)"
        echo "$CASO salio $c" >> "$DEST/RESUMEN_B.txt"
      fi
    done
    plataforma_respira || true
    ;;

  lectura)
    cabecera
    corre "$LOG/chacon_lectura_$SELLO.log" $PY -u $CONS/lectura_horizonte.py "$OUTA" \
      --salida "$OUTA/lectura_m_a3.txt" --csv "$OUTA/lectura_m_a3.csv"
    anota "lectura A: salio $?"
    if [[ "$SECO" == "1" ]]; then
      echo "  [SECO] $PY -u $CONS/veredicto.py $OUTA/m_a3_*.json --horas $OUTA --salida $OUTA/veredicto_m_a3.txt"
    else
      corre "$LOG/chacon_veredicto_$SELLO.log" $PY -u $CONS/veredicto.py "$OUTA"/m_a3_*.json --horas "$OUTA" --salida "$OUTA/veredicto_m_a3.txt"
      anota "veredicto A: salio $?"
    fi
    for D in "$OUTB" "$OUTBI"; do
      CAS=(); [[ "$D" == "$OUTBI" ]] && CAS=(--casos E0)
      corre "$LOG/chacon_compara_$(basename "$D")_$SELLO.log" $PY -u $SONDA/compara_matriz_reposo.py \
        --vieja "$D" --nueva "$MATRIZ" "${CAS[@]}" --cobertura m1 --por-hora --tol-kwh 1e-6 \
        --salida "$D/compara_chacon_reposo.csv"
      anota "compara $(basename "$D"): salio $?"
    done
    corre "$LOG/chacon_informe_fallos_$SELLO.log" $PY -u $AQUI/informe_fallos.py --horizonte "$OUTA" \
      --completo "$OUTB" --completo "$OUTBI" --reposo "$MATRIZ" --k5 "$OUTK" \
      --salida "$BASE/INFORME_FALLOS.md" --csv "$BASE/no_terminadas.csv"
    anota "informe de fallos: salio $?"
    ;;

  *)
    sed -n '2,30p' "$0"; exit 2 ;;
esac
