"""Encargo V-R (14-dic-2026), Actividad 1.1: la traduccion en Python
(`sonda/consenso/arnes.py`, `construye`) en la configuracion LITERAL de
`Documentos/copy/JoinFinal.m`, para compararla con MATLAB en el caso de seis
agentes publicado.

Configuracion literal: peso del jugador virtual = su precio
(JoinFinal.m:211), competencia `matlab` (l. 189), oferta a partes iguales
(l. 75-99), sin exploracion entropica (mu = 0) y sin aceleracion (k = 1), con
los pesos 0,08 y 10 (l. 160-161) y velWi = 0,1 (l. 173). Los filtros de lambda y
beta arrancan en 1, como en JoinFinal.m:111 (el arnes los arranca en 0). Se
integra con BDF y rtol = atol = 1e-6, como ode15s en JoinFinal.m:136.

La variante «fig10» usa velWi = 1 y peso 0,1 en el bloque de los
compradores, la configuracion que reproduce la Fig. 10 del articulo.

    python -u arnes_literal.py HORA T_FIN VELWI ESCALA_C > salida.json
SIN DATOS REALES: solo literales publicados.
"""
import json
import sys
import time
from pathlib import Path

from scipy.integrate import solve_ivp

RAIZ = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "reformateo" / "documento" / "scripts" / "sonda" / "consenso"))
import arnes  # noqa: E402


def main():
    hora, tfin, velwi, esc = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
    arnes.VEL_WI = velwi          # la constante que construye lee al evaluar
    e = arnes.caso_chacon(hora)
    rhs, X0, ix = arnes.construye(e, peso="precio", comp="matlab", arranque="iguales",
                                  mu_ent=0.0, escala_c=esc, escala_v=10.0, k_lento=1.0)
    I, J = ix["I"], ix["J"]
    X0 = X0.copy()
    X0[ix["n_base"] - (I + J):ix["n_base"]] = 1.0
    ts = sorted(set([t for t in [0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2] if t <= tfin] + [tfin]))
    t0 = time.perf_counter()
    sol = solve_ivp(rhs, (0, tfin), X0, method="BDF", rtol=1e-6, atol=1e-6, t_eval=ts)
    out = dict(hora=hora, velWi=velwi, escala_c=esc, ok=bool(sol.success), msg=sol.message,
               t_alcanzado=float(sol.t[-1]) if len(sol.t) else 0.0,
               seg=round(time.perf_counter() - t0, 1), nfev=int(sol.nfev), filas=[])
    for k, t in enumerate(sol.t):
        X = sol.y[:, k]
        p = X[ix["pi"]]
        P = X[ix["P"]].reshape(J, I)
        out["filas"].append(dict(t=float(t), precios=[round(float(v), 3) for v in p[:I]],
                                 virtual=round(float(p[I]), 2),
                                 q=[round(float(v), 4) for v in P.sum(0)]))
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
