"""Encargo V-R (14-dic-2026), Actividad 1.1: arma las corridas de reposo de las
14:00 en MATLAB. Toma el estado final de RUNS/R14_base_t0p1 (codigo original
hasta t = 0,1), cambia SOLO el precio del comprador 3 (primer estado) a cada
valor y lo deja como ci.mat en RUNS/R14_p3_<valor>/, que JoinFinal.m carga en
lugar de su arranque (lote5_reposo14.txt: l. 118 y horizonte 0,05). Si el
precio no se mueve en 0,05, ese valor es un reposo del codigo.
    python prepara_reposo14.py RUNS v1 v2 ...
"""
import sys
from pathlib import Path
import scipy.io as sio
runs = Path(sys.argv[1])
m = sio.loadmat(runs / "R14_base_t0p1" / "out.mat")
y = m["y"][-1, :].copy()
for v in sys.argv[2:]:
    ci = y.copy(); ci[0] = float(v)
    d = runs / f"R14_p3_{v.replace('.', 'p')}"
    d.mkdir(parents=True, exist_ok=True)
    sio.savemat(d / "ci.mat", {"CI": ci.reshape(1, -1)})
    print(d, "precio de partida", ci[:5])
