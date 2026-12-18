"""Mide el ciclo de una hora con un punto de equilibrio inestable (18-dic-2026).

Integra la hora como en la medicion con el costo igual al piso (M-A3-PISO,
k = 1000), con un punto de control cada 0,02 tiempos equivalentes entre
--desde y --desde + 60, y guarda la serie (teq, precio y energia de cada
comprador, y su distancia a la forma cerrada). Es la version del repositorio de
la medicion V3b del 17-dic (scratchpad), para correr en el servidor.

Uso, desde la raiz del repositorio:
  python -u reformateo/documento/scripts/chacon_2026-12/ciclo_denso.py P2 "2025-07-25 15:00" \
      --salida SALIDAS_SERVIDOR/chacon_2026-12/ciclo_topados [--desde 40] [--tope 28800]
"""
import argparse
import copy
import glob
import json
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
sys.path.insert(0, str(RAIZ / "reformateo" / "documento" / "scripts" / "sonda" / "consenso"))
sys.path.insert(0, str(RAIZ))
CH = RAIZ / "SALIDAS_SERVIDOR" / "chacon_2026-12"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("caso")
    ap.add_argument("fecha")
    ap.add_argument("--salida", required=True)
    ap.add_argument("--desde", type=float, default=40.0)
    ap.add_argument("--tope", type=float, default=28800.0)
    ap.add_argument("--ventana", type=float, default=60.0, help="teq medidos despues de --desde (60; menos solo para el humo)")
    a = ap.parse_args()
    spec = None
    for p in sorted(glob.glob(str(CH / "*_piso" / "m_a3_piso_*.json"))):
        for e in json.loads(Path(p).read_text(encoding="utf-8")):
            if (e["spec"]["caso"], e["spec"]["fecha"]) == (a.caso, a.fecha):
                spec = copy.deepcopy(e["spec"])
    if spec is None:
        print(f"hora no encontrada: {a.caso} {a.fecha}", flush=True)
        return 2
    k = float(spec["var"].get("k_lento", 1.0))
    t0 = a.desde / k
    paso = 0.02 / k
    cortes = [c for c in (0, 0.002, 0.005, 0.01, 0.02, 0.04) if c < t0 - 1e-12] + [t0]
    cortes += [round(t0 + paso * i, 10) for i in range(1, int(round(a.ventana / 0.02)) + 1)]
    spec["cortes"] = cortes
    spec["tope"] = a.tope
    spec["medicion"] = "CICLO-DENSO"
    import corre_mediciones as CM
    inicio = time.perf_counter()
    r = CM.trabajo(spec)
    filas = r.get("filas") or []
    serie = [dict(teq=f["teq"], p=[float(x) for x in f["p"]], q=[float(x) for x in f["q"]],
                  dq=f["dist"]["cerrada"]["dq"], dp=f["dist"]["cerrada"]["dp"]) for f in filas]
    salida = Path(a.salida).resolve()
    salida.mkdir(parents=True, exist_ok=True)
    out = salida / f"ciclo_{a.caso}_{a.fecha[:10]}.json"
    out.write_text(json.dumps(dict(msg=r.get("msg"), seg=time.perf_counter() - inicio,
                                   cerrada=CM.limpia(r.get("cerrada")), spec=spec, serie=serie)),
                   encoding="utf-8")
    fs = [s for s in serie if s["teq"] >= a.desde]
    for v in np.arange(a.desde, a.desde + a.ventana, 10):
        w = np.array([s["p"] for s in fs if v <= s["teq"] < v + 10])
        if len(w):
            print(f"teq {v:g}-{v + 10:g}: n {len(w)} amplitud {np.round(w.max(0) - w.min(0), 2).tolist()} "
                  f"media {np.round(w.mean(0), 2).tolist()}", flush=True)
    print(f"msg {r.get('msg')} seg {time.perf_counter() - inicio:.1f} ultimo teq "
          f"{serie[-1]['teq'] if serie else None} JSON {out}", flush=True)
    return 0 if r.get("msg") == "ok" else 4


if __name__ == "__main__":
    sys.exit(main())
