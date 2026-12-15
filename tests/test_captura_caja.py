"""Pruebas de la captura dentro de la caja del GSA (CC, 2026-12-14; encargo
P11).

Actividades 1.1 y 4.1. Sin corridas largas: la captura media y agregada de
resultados horarios sinteticos, la regla de hora resuelta, el control
sum(captura·optimo) = excedente, el control contra CANON §4, el resumen, los
rechazos de la orden y, si la matriz del canon esta en la maquina, que
CAPTURA_CANON es la fila comunidad de `compara_matriz_reposo.csv`. La prueba
`humo` corre un dia de E0 (unos 30 s) y no escribe nada.

Con filtro, sin el humo:
    python -m pytest tests/test_captura_caja.py -q -k "not humo"
Con el humo:
    python -m pytest tests/test_captura_caja.py -q -k humo

Ninguna escribe fuera de `tmp_path`.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from gsa_directo import captura_caja as CC        # noqa: E402
from gsa_directo import comun                     # noqa: E402
from gsa_directo import equidad_caja as EQ        # noqa: E402

COMPARA = (RAIZ / "SALIDAS_SERVIDOR" / "entrega_matriz_reposo_2026-09-19"
           / "compara_matriz_reposo.csv")


def _r(k, cap, opt, motivo="", vend=(0,), comp=(1,), P=True):
    return SimpleNamespace(k=k, captura=cap, excedente_optimo=opt,
                           motivo=motivo, seller_ids=list(vend),
                           buyer_ids=list(comp),
                           P_star=np.ones((1, 1)) if P else None)


def _res():
    return [_r(0, 1.0, 100.0), _r(1, 0.5, 300.0),
            _r(2, 0.9, 0.0),                       # optimo nulo: fuera
            _r(3, 0.2, 50.0, motivo="sin resolver"),
            _r(4, 0.2, 50.0, vend=()),             # sin vendedores
            _r(5, 0.2, 50.0, P=False)]             # sin P_star (sin mercado)


def test_la_media_y_la_agregada_son_las_de_compara_matriz_reposo():
    m = CC.metricas_captura(_res())
    assert m["n_horas_captura"] == 2
    assert m["captura_media"] == pytest.approx(0.75)
    assert m["captura_agregada"] == pytest.approx((100 + 150) / 400)
    assert m["captura_min"] == 0.5 and m["n_captura_menor_1"] == 1
    assert m["suma_optimo"] == 400.0 and m["suma_captura_optimo"] == 250.0


@pytest.mark.parametrize("res", [
    [_r(0, 0.9, 0.0)],                             # ninguna con optimo > 0
    [_r(0, float("nan"), 10.0)],                   # no finita
    [_r(0, 1.2, 10.0)],                            # fuera de [0, 1]
])
def test_la_captura_falla_en_voz_alta(res):
    with pytest.raises(ValueError):
        CC.metricas_captura(res)


def test_el_control_del_excedente_y_de_los_retiros():
    m = CC.metricas_captura(_res())
    assert CC.comprueba_excedente({"excedente": 250.0, "retiros": 0.0}, m) == 0
    with pytest.raises(ValueError):
        CC.comprueba_excedente({"excedente": 251.0, "retiros": 0.0}, m)
    with pytest.raises(ValueError):
        CC.comprueba_excedente({"excedente": 250.0, "retiros": 1.0}, m)


def test_el_control_contra_el_canon_ve_una_diferencia():
    med, agr = CC.CAPTURA_CANON["E0"]
    assert CC.compara_canon("E0", dict(captura_media=med,
                                       captura_agregada=agr)) == []
    malas = CC.compara_canon("E0", dict(captura_media=med + 2e-6,
                                        captura_agregada=agr))
    assert [m[0] for m in malas] == ["captura_media"]


def test_los_puntos_son_los_de_eq_y_los_casos_los_del_sobol():
    assert sorted(CC.CAPTURA_CANON) == sorted(comun.CASOS_SOBOL)
    p = EQ.puntos_caja(2)
    assert [i for i, *_ in p] == [0, 13, 14, 27]


def _fila(caso, fila, media, agr, motivo="", x=None):
    f = {c: "" for c in CC.columnas()}
    f.update(caso=caso, fila=fila, motivo=motivo, gsa_dif_max="0.0",
             dif_excedente="1e-9", captura_media=str(media),
             captura_agregada=str(agr))
    for n, v in zip(comun.NOMBRES, x if x is not None else np.ones(6)):
        f[n] = str(float(v))
    return f


def test_el_resumen_cuenta_lo_que_debe():
    filas = [_fila("E0", "base", 0.96, 0.97)]
    for k in range(5):
        x = np.ones(6)
        x[comun.NOMBRES.index("f_bolsa")] = 1.0 + k
        filas.append(_fila("E0", "A", 0.90 + 0.01 * k, 0.95, x=x))
    filas.append(_fila("E0", "B", 0, 0, motivo="ValueError: x"))
    r = CC.resume_caso("E0", filas)
    assert r["n_puntos"] == 6 and r["n_buenas"] == 5 and r["n_fallidas"] == 1
    assert r["captura_media_base"] == pytest.approx(0.96)
    assert r["captura_media_min"] == pytest.approx(0.90)
    assert r["captura_media_max"] == pytest.approx(0.94)
    assert r["entrada_dominante"] == "f_bolsa"
    assert r["spearman_dominante"] == pytest.approx(1.0)
    assert "E0" in CC.texto_resumen([r], {"E0": "al peso"}, [], None, [])


@pytest.mark.parametrize("argv", [
    ["--casos", "CV2", "--dia", "2025-05-09", "--sin-escribir"],
    ["--casos", "X9", "--dia", "2025-05-09", "--sin-escribir"],
    ["--sin-escribir"],                                    # sin --matriz
    ["--dia", "2025-05-09", "--referencia-gsa", "x", "--sin-escribir"],
    ["--dia", "2025-05-09", "--matriz", "x", "--sin-escribir"],
    ["--n-base", "0", "--dia", "2025-05-09", "--sin-escribir"],
])
def test_rechazos_en_voz_alta(argv):
    assert CC.ejecuta(argv) == 2


@pytest.mark.skipif(not COMPARA.exists(),
                    reason="sin la entrega de la matriz en esta maquina")
def test_captura_canon_es_la_fila_comunidad_de_compara_matriz_reposo():
    import pandas as pd
    d = pd.read_csv(COMPARA, skiprows=1)
    d = d[d["institucion"] == "comunidad"].set_index("caso")
    for c, (med, agr) in CC.CAPTURA_CANON.items():
        assert float(d.loc[c, "captura_media_nueva"]) == med
        assert float(d.loc[c, "captura_agregada_nueva"]) == agr


@pytest.mark.skipif(not (RAIZ / "MedicionesMTE_v3").is_dir(),
                    reason="sin los datos del MTE en esta maquina")
def test_humo_un_dia_cierra_el_excedente(capsys):
    """Un dia de E0, dos puntos y un proceso: el motor y el evaluador sin
    cambios, la envoltura guarda los resultados horarios y
    sum(captura·optimo) = excedente en los tres (base incluido)."""
    cod = CC.ejecuta(["--dia", "2025-05-09", "--casos", "E0", "--n-base", "1",
                      "--sin-escribir", "--procesos", "1"])
    txt = capsys.readouterr().out
    assert cod == 0, txt[-2000:]
    assert "2 puntos buenos de 2" in txt
    assert "sum(captura·optimo) = excedente en todos" in txt
