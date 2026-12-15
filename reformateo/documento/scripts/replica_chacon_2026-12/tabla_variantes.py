"""Encargo V-R (14-dic-2026), Actividad 1.1: resume las corridas de
`corre_lote.sh` en un CSV, una fila por variante y por instante.

Lee RUNS/<variante>/out.mat (x = tiempos, y = estados de JoinFinal.m) y saca,
con el orden de estados de JoinFinal.m:101-118 (precios I+1, gamma J, filtro
de gamma J; luego P J*I por columnas, lambda J, beta I y sus filtros), los
precios de los compradores, el del jugador virtual, lo que recibe cada
comprador y lo que entrega cada vendedor, en los t pedidos y en el ultimo.
Anade de cambios.txt las lineas cambiadas y de consola.txt el aviso de
ode15s si lo hubo.

    python tabla_variantes.py RUNS SALIDA.csv [t1 t2 ...]
"""
import csv
import re
import sys
from pathlib import Path

import numpy as np
import scipy.io as sio


def lee(d, ts):
    m = sio.loadmat(d / "out.mat")
    x = m["x"].ravel()
    y = m["y"]
    I = int(m["consumidores"].ravel()[0])
    J = int(m["generadores"].ravel()[0])
    C = (I + 1) + J + J
    cambios = (d / "cambios.txt").read_text(encoding="utf-8").splitlines()
    hora = cambios[0].split("=")[1]
    cam = " ; ".join(c for c in cambios[3:])
    con = (d / "consola.txt").read_text(encoding="utf-8", errors="replace")
    fallo = re.search(r"Failure at t=([0-9.e+-]+)", con)
    filas = []
    for t in [t for t in ts if t <= x[-1] + 1e-12] + [float(x[-1])]:
        k = int(np.argmin(abs(x - t)))
        p = y[k, :I + 1]
        P = y[k, C:C + J * I].reshape((J, I), order="F")
        filas.append(dict(variante=d.name, hora=hora, t=round(float(x[k]), 6),
                          t_fin_pedido=float(np.ravel(m["t_span"])[-1]),
                          completa=int(abs(x[-1] - np.ravel(m["t_span"])[-1]) < 1e-12),
                          fallo_ode15s=fallo.group(1) if fallo else "",
                          seg=round(float(m["timefin"].ravel()[0]), 2),
                          precios=" ".join(f"{v:.3f}" for v in p[:I]),
                          virtual=f"{p[I]:.2f}",
                          q=" ".join(f"{v:.4f}" for v in P.sum(0)),
                          entrega=" ".join(f"{v:.4f}" for v in P.sum(1)),
                          finito=int(np.isfinite(y).all()), cambios=cam))
    return filas


def main():
    runs = Path(sys.argv[1])
    salida = Path(sys.argv[2])
    ts = [float(t) for t in sys.argv[3:]]
    todas = []
    for d in sorted(p for p in runs.iterdir() if (p / "out.mat").exists()):
        todas += lee(d, ts)
    with open(salida, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(todas[0]))
        w.writeheader()
        w.writerows(todas)
    print(salida, len(todas), "filas")


if __name__ == "__main__":
    main()
