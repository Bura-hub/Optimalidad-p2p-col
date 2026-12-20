"""Pruebas del Sobol del Gini (GG) y del retiro desde 11 fronteras (encargo D
del escalado, 2026-12-20). Sin corridas del modelo: la muestra de Saltelli
entera frente a la del GSA, el analisis de los indices sobre un Gini
sintetico cuya entrada dominante se conoce, los rechazos de una muestra
incompleta y el caso del art. 20 con 10 y 11 fronteras. Ninguna escribe fuera
de `tmp_path`.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from gsa_directo import comun                     # noqa: E402
from gsa_directo import equidad_caja as EQ        # noqa: E402
from gsa_directo import gini_sobol as GS          # noqa: E402


def test_la_saltelli_completa_es_la_muestra_del_gsa_y_contiene_a_y_b():
    n = 4
    p = EQ.puntos_saltelli(n)
    X = comun.muestra(n)
    assert [i for i, *_ in p] == list(range(comun.B * n))
    for i, fila, b, x in p:
        assert b == i // comun.B
        assert np.array_equal(x, X[i])
        k = i % comun.B
        assert fila == ("A" if k == 0 else "B" if k == comun.B - 1 else f"AB{k}")
    ab = {i: (f, x) for i, f, _b, x in EQ.puntos_caja(n)}
    for i, f, _b, x in p:
        if i in ab:
            assert ab[i][0] == f and np.array_equal(ab[i][1], x)


def _puntos_sinteticos(caso: str, n: int) -> pd.DataFrame:
    """Un `equidad_puntos.csv` con la forma del real, cuyo reparto del mercado
    solo depende de f_bolsa (UCC crece con la bolsa) y el de C4 de f_cv."""
    X = comun.muestra(n)
    nombres = comun.nombres_caso(caso)
    filas = []
    for i, x in enumerate(X):
        f = dict(caso=caso, idx=i, fila="A", bloque=i // comun.B, motivo="")
        f.update(dict(zip(comun.NOMBRES, x)))
        for m in EQ.MECANISMOS:
            v = np.full(len(nombres), 10.0)
            if m == "P2P":
                v[nombres.index("UCC")] = 10.0 * x[1]          # f_bolsa
            elif m == "C4":
                v[nombres.index("UCC")] = 10.0 * x[0]          # f_cv
            elif m in ("P2Pcom", "C1"):
                v[0] = 10.0 + x[1] + 0.1 * x[2]
            for nm, val in zip(nombres, v):
                f[f"{m}__{nm}"] = val
            f[f"gini_{m}"] = EQ.gini(v)
        filas.append(f)
    return pd.DataFrame(filas)


def test_los_indices_del_gini_encuentran_la_entrada_que_lo_mueve():
    n = 32
    df = _puntos_sinteticos("E1", n)
    _X, Y = GS.matrices(df, "E1", n)
    filas, s2, conv = GS.analiza_caso("E1", n, Y, remuestreos=50)
    d = pd.DataFrame(filas)
    d = d[d.n == n]
    top = lambda s: d[d.salida == s].sort_values("ST").iloc[-1].entrada  # noqa: E731
    assert top("gini_P2P") == "f_bolsa"
    assert top("gini_C4") == "f_cv"
    assert set(d[d.salida == "dgini_P2P_C4"].sort_values("ST").entrada.iloc[-2:]) \
        == {"f_bolsa", "f_cv"}
    # mecanismos con reparto constante: varianza nula, sin indices
    assert d[d.salida == "gini_C5"]["varianza_nula"].all()
    assert len(s2) > 0 and len(conv) == len(GS.SALIDAS) * len(comun.NOMBRES)


def test_rechaza_una_muestra_incompleta_fallida_o_ajena():
    n = 16
    df = _puntos_sinteticos("E1", n)
    with pytest.raises(GS.MuestraError, match="filas"):
        GS.matrices(df.iloc[:-1], "E1", n)
    m = df.copy()
    m.loc[5, "motivo"] = "ValueError: algo"
    with pytest.raises(GS.MuestraError, match="fallidas"):
        GS.matrices(m, "E1", n)
    m = df.copy()
    m.loc[7, "f_bolsa"] += 1e-6
    with pytest.raises(GS.MuestraError, match="entradas"):
        GS.matrices(m, "E1", n)
    m = df.copy()
    m.loc[3, "gini_P2P"] += 1e-6
    with pytest.raises(GS.MuestraError, match="instituciones"):
        GS.matrices(m, "E1", n)
    m = df.copy()
    m.loc[3, "C4__UCC"] = np.nan
    with pytest.raises(GS.MuestraError, match="no finito"):
        GS.matrices(m, "E1", n)


def test_retiro_desde_11_fronteras_cae_al_caso_2_con_10_y_sigue_en_1_con_11():
    """La base de las dos lecturas del retiro (encargo D): con 10 fronteras
    iguales cada una tiene el 10 %, que no es «inferior al 10 %»: caso 2; con
    11 sigue en el caso 1 (capacidad de cuatro plantas de E5, por debajo de
    100 kW por usuario)."""
    from scenarios.scenario_c4_creg101072 import resolve_caso_art20
    cap = np.array([170.0, 177.5, 175.0, 180.0])     # kW, cuatro plantas
    assert resolve_caso_art20(np.full(10, 0.1), cap, n_fronteras=10) == 2
    assert resolve_caso_art20(np.full(11, 1 / 11), cap, n_fronteras=11) == 1
