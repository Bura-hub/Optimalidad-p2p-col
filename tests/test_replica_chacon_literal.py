"""Encargo V-R (14-dic-2026), Actividad 1.1: la traduccion en Python del codigo
original de Chacon et al. reproduce su ejecucion en MATLAB en el caso de seis
agentes publicado (SEGAN 45 (2026) 102114, Tabla 4, 22:00).

Fija dos hechos medidos en MATLAB R2026b con `JoinFinal.m` sin cambios de
logica (`reformateo/documento/scripts/replica_chacon_2026-12/`, salidas en
`SALIDAS_LOCAL/replica_chacon_2026-12-14/runs/`):

1. Con la configuracion que el codigo trae (pesos 0,08 y 10, velWi = 0,1,
   ode15s con RelTol = AbsTol = 1e-6), en t = 0,01 los precios son
   [934,905; 934,910; 934,909; 942,951; 952,843] (variante A22_original).
2. Con el bloque de precios 12,5 veces mas rapido (velWi = 1 y peso 0,1), en
   t = 0,02 el comprador 1 queda en 379,6 con 0,577 kWh y los demas en el piso
   (variante C22_velWi1_WI01_t002), que es la Fig. 10 del articulo.

Si la traduccion se desvia del codigo original, falla. Sin datos reales.
"""
import sys
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "reformateo" / "documento" / "scripts" / "sonda" / "consenso"))
import arnes  # noqa: E402


def _integra(velwi, esc, tfin, monkeypatch):
    monkeypatch.setattr(arnes, "VEL_WI", velwi)
    e = arnes.caso_chacon("22")
    rhs, X0, ix = arnes.construye(e, peso="precio", comp="matlab", arranque="iguales",
                                  mu_ent=0.0, escala_c=esc, escala_v=10.0, k_lento=1.0)
    I, J = ix["I"], ix["J"]
    X0 = X0.copy()
    X0[ix["n_base"] - (I + J):ix["n_base"]] = 1.0   # filtros en 1, JoinFinal.m:111
    s = solve_ivp(rhs, (0, tfin), X0, method="BDF", rtol=1e-6, atol=1e-6)
    assert s.success, s.message
    X = s.y[:, -1]
    return X[ix["pi"]][:I], X[ix["P"]].reshape(J, I).sum(0)


def test_configuracion_del_codigo_igual_a_matlab(monkeypatch):
    p, _ = _integra(0.1, 0.08, 0.01, monkeypatch)
    matlab = np.array([934.905, 934.910, 934.909, 942.951, 952.843])
    assert np.max(np.abs(p - matlab)) < 0.02


def test_bloque_de_precios_rapido_da_la_fig_10(monkeypatch):
    p, q = _integra(1.0, 0.1, 0.02, monkeypatch)
    assert abs(p[0] - 379.6) < 0.1
    assert np.allclose(p[1:], 114.0, atol=0.01)
    assert abs(q[0] - 0.577) < 1e-3
    assert abs(q.sum() - 1.381) < 1e-6
