"""MS (2026-12-22): las metricas de `gsa_directo/metricas_sobol.py`.

Actividades 3.3 y 4.1. Sin datos del MTE: casos a mano y funciones con
indices conocidos.
"""
import numpy as np
import pandas as pd
import pytest

from gsa_directo import comun
from gsa_directo import metricas_sobol as MS


def test_fisicas_a_mano():
    G = np.array([[3.0, 0.0], [0.0, 1.0]])
    D = np.array([[1.0, 2.0], [2.0, 5.0]])
    m = MS.fisicas(G, D)
    assert m["autoconsumo"] == pytest.approx(2.0 / 4.0)
    assert m["autosuficiencia"] == pytest.approx(2.0 / 10.0)


def test_coincidencia_del_colectivo_a_mano():
    # h0: el 0 inyecta 2 y el 1 importa 2; h1: el 0 importa 2. Un mes.
    G = np.array([[3.0, 0.0], [0.0, 0.0]])
    D = np.array([[1.0, 2.0], [2.0, 0.0]])
    mes = np.array(["2025-05", "2025-05"])
    cero = np.zeros((2, 2))
    # Sin mercado es C4 con el reparto igual: coincide 1 de 2.
    assert MS.coincidencia_pcom(G, D, cero, cero, mes) == pytest.approx(0.5)
    # Todo transado en h0: todo coincide.
    v = np.array([[2.0, 0.0], [0.0, 0.0]])
    q = np.array([[0.0, 0.0], [2.0, 0.0]])
    assert MS.coincidencia_pcom(G, D, v, q, mes) == pytest.approx(1.0)
    # Transado 1: residual 1 al fondo, medio a cada uno; coincide el del 1.
    assert MS.coincidencia_pcom(G, D, v / 2, q / 2, mes) == pytest.approx(0.75)


def test_pof():
    assert MS.pof([10.0], [9.0])[0] == pytest.approx(0.1)
    with pytest.raises(ValueError):
        MS.pof([0.0], [1.0])


def test_indices_de_una_funcion_conocida():
    n = 256
    X = comun.muestra(n)
    y = 3.0 * X[:, comun.NOMBRES.index("e_D")]
    ind, s2, conv, res = MS.analiza_caso(
        "E0", {"lineal": y, "plana": np.zeros(len(X))}, n, remuestreos=50)
    d = pd.DataFrame(ind)
    u = d[(d.salida == "lineal") & (d.n == n)].set_index("entrada")
    assert u.loc["e_D", "ST"] == pytest.approx(1.0, abs=0.05)
    assert u.drop("e_D").ST.abs().max() < 1e-9
    assert d[d.salida == "plana"].varianza_nula.all()
    c = pd.DataFrame(conv)
    assert c[c.salida == "plana"].cumple.all()
    assert {f["salida"] for f in s2} == {"lineal"}
    assert res[0]["puntos"] == 2 * n


def test_la_muestra_incompleta_se_rechaza():
    X = comun.muestra(16)
    df = pd.DataFrame(X, columns=comun.NOMBRES).assign(
        caso="E0", idx=range(len(X)))
    assert len(MS._ordena(df, "E0", X, "p")) == len(X)
    with pytest.raises(MS.ControlError):
        MS._ordena(df.iloc[1:], "E0", X, "p")
    otra = df.copy()
    otra.loc[3, "e_D"] += 1e-6
    with pytest.raises(MS.ControlError):
        MS._ordena(otra, "E0", X, "p")
