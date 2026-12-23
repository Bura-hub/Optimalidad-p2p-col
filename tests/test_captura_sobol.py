"""CS (2026-12-23): `gsa_directo/captura_sobol.py`. Actividades 1.1 y 4.1.
Sin datos del MTE: una captura sintetica con indices conocidos."""
import pandas as pd
import pytest

from gsa_directo import captura_sobol as CS
from gsa_directo import comun
from gsa_directo import equidad_caja as EC


def _puntos(n=16, caso="E1"):
    f = []
    for i, fila, b, x in EC.puntos_saltelli(n):
        d = dict(zip(comun.NOMBRES, map(float, x)))
        v = 1.0 - 0.05 * d["f_cv"]
        f.append(dict(caso=caso, idx=i, fila=fila, bloque=b, **d,
                      captura_media=v, captura_agregada=v + 0.001, motivo=""))
    return pd.DataFrame(f)


def _corre(tmp_path, pt, previa):
    pt.to_csv(tmp_path / CS.PUNTOS, index=False)
    previa.to_csv(tmp_path / "previa.csv", index=False)
    return CS.ejecuta(["indices", "--casos", "E1", "--n-resto", "16",
                       "--procesos", "1", "--salida-dir", str(tmp_path),
                       "--previa", str(tmp_path / "previa.csv")])


def test_indices_de_punta_a_punta(tmp_path):
    pt = _puntos()
    assert _corre(tmp_path, pt, pt[pt.fila.isin(["A", "B"])]) == 0
    d = pd.read_csv(tmp_path / "indices_captura.csv")
    u = d[d.salida == "captura_media"].set_index("entrada")
    assert u.ST.idxmax() == "f_cv"
    assert u.drop("f_cv").ST.abs().max() < 1e-9


def test_rechaza_una_captura_distinta_de_la_del_canon(tmp_path):
    pt = _puntos()
    q = pt[pt.fila.isin(["A", "B"])].copy()
    q.iloc[3, q.columns.get_loc("captura_media")] += 1e-6
    assert _corre(tmp_path, pt, q) == 1
    assert not (tmp_path / "indices_captura.csv").exists()


@pytest.mark.parametrize("que", ["falta", "fallo"])
def test_rechaza_una_muestra_incompleta(tmp_path, que):
    pt = _puntos()
    previa = pt[pt.fila.isin(["A", "B"])].copy()
    if que == "falta":
        pt = pt.drop(index=5)
    else:
        pt.loc[5, "motivo"] = "ValueError: x"
    assert _corre(tmp_path, pt, previa) == 1


def test_cv2_queda_fuera():
    assert CS.ejecuta(["indices", "--casos", "CV2"]) == 2
