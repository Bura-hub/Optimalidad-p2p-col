#!/usr/bin/env bash
# 18-dic-2026: verificaciones de la forma cerrada, una despues de otra, en el
# servidor compartido (nucleos 16-31, nice 19, ionice ociosa, 16 GB, dentro de
# tmux). Pedido del autor: «Lista cada una para ejecutar uno despues del otro
# en el servidor desde ya».
#   1. arranque con el reparto movido (misma suma)   -> chacon_2026-12/arranque_reparto
#   2. sin recortar agentes                         -> chacon_2026-12/sin_recorte
#   3. ciclo denso de las tres horas de topados      -> chacon_2026-12/ciclo_topados
# (18-dic, 11:25: los arranques al 90 y al 10 % de la banda se quitaron antes de
# correr, porque la dinamica casi conserva la suma de los precios y con otra
# suma no puede llegar a la forma cerrada; decision del autor «Cambiar 1 y 2».)
# Guardia: si estado_servidor.sh da MAL, detiene la etapa en curso y no sigue.
# Uso: tmux new -s tesis; bash reformateo/documento/scripts/chacon_2026-12/lanza_verificaciones.sh
cd ~/bslopez/sistemabl || exit 2
EST=~/bslopez/mercado-p2p/scripts/estado_servidor.sh
S=reformateo/documento/scripts/chacon_2026-12
OUT=SALIDAS_SERVIDOR/chacon_2026-12
M_A3=$OUT/horizonte/m_a3_2026-12-15_032545.json
TOPE_HORA=21600
TOPE_ETAPA=43200
log(){ echo "[$(date "+%F %T")] $*"; }
mal(){ env -u OMP_NUM_THREADS -u OMP_THREAD_LIMIT $EST 2>/dev/null | grep -q "^MAL"; }
ENV="env PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 MEMORIA_POR_PROCESO_GB=1.0 MTE_ROOT=$HOME/bslopez/sistemabl/MedicionesMTE_v3"
ENCIERRO="systemd-run --user --scope -p MemoryMax=16G -p MemorySwapMax=0 taskset -c 16-31 nice -n 19 ionice -c 3"

vigila(){  # $1 = pid, $2 = patron para detener
  while kill -0 "$1" 2>/dev/null; do
    sleep 300
    if mal; then log "plataforma MAL, detengo"; pkill -TERM -f "$2"; fi
  done
  wait "$1"; return $?
}

etapa(){  # $1 = nombre, $2 = lista, $3 = salida, resto = opciones
  local nombre=$1 lista=$2 salida=$3; shift 3
  if mal; then log "plataforma MAL, no se lanza $nombre"; return 9; fi
  log "lanzo $nombre; HEAD $(git log -1 --format=%h)"
  $ENCIERRO timeout --kill-after=300 $(( TOPE_ETAPA + TOPE_HORA + 900 )) \
    $ENV .venv/bin/python -u $S/medicion_un_comprador_piso.py --m-a3 $M_A3 \
      --lista $S/$lista --salida $OUT/$salida --procesos 16 \
      --tope-hora $TOPE_HORA --tope-total $TOPE_ETAPA "$@" &
  vigila $! "$S/medicion_un_comprador_piso.py"; local rc=$?
  log "termino $nombre (codigo $rc)"; return $rc
}

etapa "arranque reparto" horas_verificacion.json arranque_reparto --nivel reparto --medicion M-A3-PISO-ARRANQUE-REPARTO || { echo verificaciones_salio_1; exit 1; }
etapa "sin recorte" horas_sin_recorte.json sin_recorte --sin-recorte --medicion M-A3-PISO-SIN-RECORTE || { echo verificaciones_salio_2; exit 2; }

if mal; then log "plataforma MAL, no se lanza el ciclo"; echo verificaciones_salio_9; exit 9; fi
log "lanzo el ciclo denso de los topados"
$ENCIERRO timeout --kill-after=300 30000 bash -c "
  $ENV .venv/bin/python -u $S/ciclo_denso.py P2 '2025-07-25 15:00' --salida $OUT/ciclo_topados > $OUT/ciclo_topados_P2a.txt 2>&1 &
  $ENV .venv/bin/python -u $S/ciclo_denso.py P2 '2025-10-05 08:00' --salida $OUT/ciclo_topados > $OUT/ciclo_topados_P2b.txt 2>&1 &
  $ENV .venv/bin/python -u $S/ciclo_denso.py I1 '2025-10-23 10:00' --salida $OUT/ciclo_topados > $OUT/ciclo_topados_I1.txt 2>&1 &
  wait" &
vigila $! "$S/ciclo_denso.py"; RC=$?
log "termino el ciclo (codigo $RC)"; echo "verificaciones_salio_$RC"
