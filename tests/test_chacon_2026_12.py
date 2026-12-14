"""Pruebas de los guiones de las corridas de Chacon y de K-5 (diciembre de 2026).

Actividades 1.1, 1.2 y 4.2. Sin datos reales salvo la de la traza, que solo
importa el arnes (no carga el MTE). Correr con filtro:
    python -m pytest tests/test_chacon_2026_12.py -q
"""
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[1]
CONS = RAIZ / "reformateo" / "documento" / "scripts" / "sonda" / "consenso"
SONDA = CONS.parent
CHACON = RAIZ / "reformateo" / "documento" / "scripts" / "chacon_2026-12"
for p in (RAIZ, CONS, SONDA, CHACON):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import medicion_horizonte as MH      # noqa: E402
import lectura_horizonte as LH       # noqa: E402

N_E0 = {"compradores_cortos": 153, "cuantal": 57, "excluidos": 172,
        "interiores": 271, "suma_no_cabe": 74, "topados": 347,
        "un_comprador": 52}


def test_reparto_e0_como_el_diseno():
    n = MH.reparto(N_E0, 260 * 3600.0)
    assert n["excluidos"] == 172                     # censo, como en s2 §2.3
    assert all(v >= 5 for v in n.values())
    assert all(n[h] <= N_E0[h] for h in n)
    costo = sum(n[h] * MH.C_PREVIO[h] for h in n) / 3600
    assert abs(costo - 260) < 10
    assert 4.0 < MH.semiancho_previsto(N_E0, n) < 6.0


def test_intercala_proporcional_y_sin_repetir():
    por = {"excluidos": list(range(40)), "topados": list(range(10)),
           "cuantal": list(range(5))}
    orden = MH.intercala(por)
    assert len(orden) == 55 and len(set(orden)) == 55
    pref = orden[:11]                                 # un quinto del plan
    cuenta = {r: sum(1 for x, _ in pref if x == r) for r in por}
    assert cuenta == {"excluidos": 8, "topados": 2, "cuantal": 1}
    # dentro de cada estrato, el orden de la permutacion
    assert [i for r, i in orden if r == "topados"] == list(range(10))


def _horas(n_por_reg):
    horas = {}
    k = 0
    for r, n in n_por_reg.items():
        for o in range(n):
            caso = "E0" if o % 2 else "E1"
            horas.setdefault(caso, {}).setdefault(r, []).append(
                dict(fecha=f"2025-05-{1 + k // 24:02d} {k % 24:02d}:00",
                     orden=o))
            k += 1
    return horas


def test_specs_deterministas_y_completas():
    horas = _horas({"excluidos": 7, "topados": 3, "interiores": 5})
    a = MH.specs(horas, dict(semilla=1, tope_s=600, huella="x"))
    b = MH.specs(horas, dict(semilla=1, tope_s=600, huella="x"))
    assert a == b and len(a) == 15
    assert len({(s["caso"], s["fecha"]) for s in a}) == 15
    assert {s["grupo"] for s in a} == {"excluidos", "topados", "interiores"}
    assert all(s["medicion"] == "M-A3" and s["var"]["k_lento"] == 1000.0
               and s["var"]["mu_ent"] == 1.0 and s["tope"] == 600
               and s["cortes"][-1] == 0.16 for s in a)
    assert not hasattr(MH, "omite")                    # sin parada por futilidad
    assert MH.huella_plan(a) == MH.huella_plan(b)


def test_specs_sin_orden_falla_en_voz_alta():
    with pytest.raises(ValueError, match="orden"):
        MH.specs({"E0": {"excluidos": [dict(fecha="2025-05-01 10:00")]}})


def test_wilson_y_estratificada():
    lo, hi = LH.wilson(99, 141)
    assert 0.62 < lo < 0.63 and 0.77 < hi < 0.78
    N = {"a": 100, "b": 300}
    e = LH.estratificada(N, {"a": 10, "b": 5}, {"a": 10, "b": 10})
    assert math.isclose(e["p"], 0.25 * 1.0 + 0.75 * 0.5)
    v = 0.75 ** 2 * (1 - 10 / 300) * 0.25 / 9
    assert math.isclose(e["ee"], math.sqrt(v))
    e2 = LH.estratificada(N, {"a": 1, "b": 0}, {"a": 1, "b": 0})
    assert e2["sin_horas"] == ["b"]


def test_estado_de_clasifica_sin_descartar():
    base = dict(spec=dict(caso="E0", fecha="x", grupo="topados",
                          var=dict(k_lento=1000.0)), filas=[], veredicto={})
    assert MH.estado_de(dict(base, msg="FALLA ValueError: x",
                             traza="Traceback ..."))[0] == "falla"
    assert MH.estado_de(dict(base, msg="FALLA BrokenProcessPool: trabajador "
                             "muerto (probable falta de memoria)",
                             trabajador_muerto=1))[0] == "trabajador_muerto"
    assert MH.estado_de(dict(base, msg="sin mercado", avisos=[]))[0] == "sin_mercado"
    assert MH.estado_de(dict(base, msg="ok", recorte_movio=True,
                             veredicto={"cerrada": {}}))[0] == "recorte_movio"


def test_trabajo_con_traza_guarda_la_traza():
    sp = MH._spec("NO_ES_UN_CASO", "2025-05-01 10:00", "excluidos", 0, 1,
                  dict(tope_s=5, semilla=1, huella="x"))
    res = MH.trabajo_con_traza(sp)
    assert res["estado"] == "falla"
    assert "Traceback" in res["traza"]
    assert res["entorno"]["numpy"] == np.__version__
    assert "avisos_python" in res


def test_informe_clase_motivo():
    import informe_fallos as IF
    assert IF.clase_motivo("vencio el plazo de 15 min").startswith("vencida")
    assert IF.clase_motivo("excepcion ValueError: x").startswith("excepcion")
    assert IF.clase_motivo("integrador sin exito: Unexpected istate").startswith("integrador")
    assert IF.clase_motivo("solucion no finita").startswith("solucion")
    assert IF.clase_motivo("sin mercado esa hora") == "sin mercado"


def test_k5_rellenos():
    import k5_tratamientos as K
    idx = pd.date_range("2025-05-01", periods=24 * 30, freq="1h")
    s = pd.Series(np.tile(np.arange(24, dtype=float), 30), index=idx)
    hueco = pd.Series(False, index=idx)
    hueco.iloc[24 * 10 + 12] = True                    # un mediodia
    s2 = s.copy()
    s2[hueco] = np.nan
    pv = K.perfil_vecinos(s2, hueco)
    assert pv[hueco].iloc[0] == 12.0
    assert pv[~hueco].isna().all()
    per = K.periodo(pd.Series([np.nan, 1, np.nan, 2, np.nan], dtype=float))
    assert per.tolist() == [False, True, True, True, False]
    comp = pd.Series(True, index=idx)
    pc = K.perfil_completas(s, comp)
    assert np.allclose(pc.values, s.values)
    assert set(K.COTAS) <= set(K.TRATAMIENTOS)
    defend = {t for g in K.DEFENDIBLES.values() for t in g}
    assert not defend & set(K.COTAS)
