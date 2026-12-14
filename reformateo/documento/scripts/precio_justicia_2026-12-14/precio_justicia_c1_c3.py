"""
precio_justicia_c1_c3.py — El precio de la justicia del mercado P2P frente a
C1, C2 y C3 en los 13 casos (actividad 3.3). Encargo P5 de la revisión de la
tesis (14-dic-2026), decisión D-8 del autor: «si no está medido, simplemente se
debe hacer para reportarse».

Definición, la única citable (C-208; CANON §10.0, trampa 2, y §14.6), la de
Bertsimas, Farias y Trichakis, la misma del guion de septiembre
`reformateo/documento/scripts/precio_justicia_p2p_c4.py` (C4):

  PoF(P2P → X) = (W_P2P − W_X) / W_P2P

con W el beneficio neto de la comunidad y la equidad medida con el Gini del
beneficio por institución. Clase del par (la función `clase` de septiembre,
con X en lugar de C4 y la misma tolerancia de 10⁻⁹ en el Gini):

  - «intercambio»: X reparte con más equidad (Gini menor) y deja menos; el PoF
    es el costo de su equidad;
  - «P2P domina»: el mercado deja al menos lo de X y su Gini no es mayor; el
    PoF no es un costo, es la ventaja del mercado en eficiencia;
  - «X domina»: X deja más y reparte con más equidad; el mercado no es la
    asignación eficiente del par y no hay precio de la justicia que medir: el
    PoF queda vacío, con su motivo;
  - «otro»: cualquier otra combinación; PoF vacío, con su motivo.

Fuentes de W y del Gini:
  - C1, C3 y C4: hojas `Resumen` y `PoF_Fairness` del libro de cada caso (la
    matriz del 19-sep, el canon), como en septiembre.
  - C2: el de la tesis es el PPA de todo el excedente a la media de XM (§14.22;
    decisión del autor del 2-oct), fila `comunidad` de
    `c2_ppa_2026-10-02/c2_ppa_13casos.csv` (e1/P): `B_C2_media_COP` y
    `gini_C2_media`. La columna `C2` de la hoja `Resumen` es otra cosa, el
    contrato interno de CAL-52, con el mismo W que el mercado por construcción:
    frente a ella el PoF es cero idéntico y no mide ningún costo de la
    equidad; se emite la fila con el PoF vacío y el motivo. e1/P guarda los
    Gini con seis decimales: el del PPA se usa así, y los de P2P, C1, C3 y C4
    de e1/P solo se cotejan con la hoja `PoF_Fairness` a ese redondeo.

Antes de medir, reproduce la cifra frente a C4 ya registrada
(`precio_justicia_2026-09-27/pof_p2p_c4_13casos.csv`, e1/C2, §14.6): W, Gini,
PoF y clase. Si no coincide, se detiene.

No simula. Lee solo artefactos con huella única en HUELLAS.csv (sha256 exacto)
y se detiene si una compuerta no se cumple.

  timeout 600 .venv/Scripts/python.exe -u reformateo/documento/scripts/precio_justicia_2026-12-14/precio_justicia_c1_c3.py

Salida: SALIDAS_LOCAL/precio_justicia_2026-12-14/ (precio_justicia_13casos.csv,
cifras.csv, GUIONES.csv, procedencia.txt y logs/precio_justicia.log).
"""
from __future__ import annotations

import hashlib
import platform
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
SAL = RAIZ / "SALIDAS_SERVIDOR"
MATRIZ = SAL / "entrega_matriz_reposo_2026-09-19" / "SALIDAS_SERVIDOR" / "matriz_reposo"
HUELLAS = RAIZ / "Documentos" / "canon_2026-09" / "HUELLAS.csv"
OUT = RAIZ / "SALIDAS_LOCAL" / "precio_justicia_2026-12-14"

CASOS = ["E0", "E1", "E2", "E3", "E4", "E5", "P1", "P2", "K1", "I1", "N1", "CV2", "SINU"]
TOL_GINI = 1e-9          # la de precio_justicia_p2p_c4.py
TOL_W = 1.0              # COP: la de e1_c2 entre el CSV de septiembre y la hoja Resumen
# Mecanismos medidos: (rótulo en la salida, de dónde sale)
MECS = [("C1", "libro"), ("C2", "ppa"), ("C3", "libro"), ("C4", "libro"), ("C2_CAL52", "libro")]


class MedicionError(RuntimeError):
    pass


def exige(c, m):
    if not c:
        raise MedicionError(m)


_H = pd.read_csv(HUELLAS)
LEIDOS: list[str] = []
COMPUERTAS: list[str] = []
CIFRAS: list[dict] = []
LOG: list[str] = []


def say(t):
    print(t)
    LOG.append(t)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def huella(p: Path) -> None:
    pos = p.resolve().as_posix()
    f = _H[[pos.endswith("/" + r) for r in _H["ruta"]]]
    exige(len(f) == 1, f"{p}: {len(f)} huellas en HUELLAS.csv")
    h = sha256(p)
    exige(h == f["sha256"].iloc[0], f"{p}: sha256 distinta de HUELLAS.csv")
    LEIDOS.append(f"{p.relative_to(RAIZ).as_posix()} (grupo {f['grupo'].iloc[0]}; sha256 {h[:16]}...)")


def compuerta(texto):
    COMPUERTAS.append(texto)
    say(f"  [compuerta] {texto}")


def cifra(clave, valor, unidad, fuente):
    exige(np.isfinite(valor), f"cifra no finita: {clave}")
    CIFRAS.append(dict(clave=clave, valor=repr(float(valor)), unidad=unidad, fuente=fuente))


def clase(wp: float, wx: float, gp: float, gx: float, x: str) -> str:
    """La de precio_justicia_p2p_c4.py, con X en lugar de C4."""
    mas_eficiente = wp - wx
    mas_equitativo_x = gp - gx
    if mas_eficiente > 0 and mas_equitativo_x > TOL_GINI:
        return "intercambio"
    if mas_eficiente >= 0 and mas_equitativo_x <= TOL_GINI:
        return "P2P domina"
    if mas_eficiente < 0 and mas_equitativo_x > TOL_GINI:
        return f"{x} domina"
    return "otro"


def lee_libro(caso: str) -> tuple[dict, dict]:
    libro = MATRIZ / caso / "outputs" / "resultados_comparacion.xlsx"
    huella(libro)
    res = pd.read_excel(libro, sheet_name="Resumen")
    w = {str(e): float(v) for e, v in zip(res["Escenario"], res["Ganancia_neta_COP"])}
    pof = pd.read_excel(libro, sheet_name="PoF_Fairness").set_index("escenario")
    g = {str(e): float(pof.loc[e, "gini"]) for e in pof.index}
    for e in ("P2P", "C1", "C2", "C3", "C4"):
        exige(e in w and e in g, f"{caso}: falta {e} en Resumen o PoF_Fairness")
        exige(np.isfinite(w[e]) and np.isfinite(g[e]), f"{caso} {e}: valor no finito")
        exige(abs(float(pof.loc[e, "beneficio_total"]) - w[e]) <= TOL_W,
              f"{caso} {e}: beneficio_total de PoF_Fairness distinto de Resumen")
    return w, g


def main():
    t0 = datetime.now()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "logs").mkdir(exist_ok=True)
    say(f"[P5] precio de la justicia del mercado P2P frente a C1, C2 y C3 (y C4 de control); salida {OUT}")

    sep = SAL / "precio_justicia_2026-09-27" / "pof_p2p_c4_13casos.csv"
    huella(sep)
    sep = pd.read_csv(sep).set_index("caso")
    ppa_f = SAL / "c2_ppa_2026-10-02" / "c2_ppa_13casos.csv"
    huella(ppa_f)
    ppa = pd.read_csv(ppa_f)
    ppa = ppa[ppa.institucion == "comunidad"].set_index("caso")
    exige(sorted(ppa.index) == sorted(CASOS) and sorted(sep.index) == sorted(CASOS), "casos distintos de los 13")

    filas = []
    for caso in CASOS:
        w, g = lee_libro(caso)
        q = ppa.loc[caso]
        # compuerta: e1/P usa los mismos W y Gini de P2P, C1, C3 y C4
        for e in ("P2P", "C1", "C3", "C4"):
            exige(abs(float(q[f"B_{e}_COP"]) - w[e]) <= TOL_W, f"{caso} {e}: B de e1/P distinto de Resumen")
            exige(abs(float(q[f"gini_{e}"]) - g[e]) <= 5.000001e-7,   # e1/P guarda el Gini con 6 decimales
                  f"{caso} {e}: Gini de e1/P distinto de PoF_Fairness")
        exige(np.isfinite(q.B_C2_media_COP) and np.isfinite(q.gini_C2_media), f"{caso}: PPA no finito")
        fuente = {"C1": (w["C1"], g["C1"], "Resumen y PoF_Fairness"),
                  "C2": (float(q.B_C2_media_COP), float(q.gini_C2_media),
                         "e1/P, comunidad: B_C2_media_COP y gini_C2_media (PPA a la media de XM, §14.22)"),
                  "C3": (w["C3"], g["C3"], "Resumen y PoF_Fairness"),
                  "C4": (w["C4"], g["C4"], "Resumen y PoF_Fairness"),
                  "C2_CAL52": (w["C2"], g["C2"], "Resumen y PoF_Fairness (columna C2: contrato interno de CAL-52)")}
        wp, gp = w["P2P"], g["P2P"]
        for mec, _ in MECS:
            wx, gx, de = fuente[mec]
            rel = (wp - wx) / wp
            if mec == "C2_CAL52":
                exige(abs(wp - wx) <= TOL_W, f"{caso}: el C2 de CAL-52 no tiene el W del mercado")
                cl, pof = "sin precio", np.nan
                motivo = ("mismo bienestar que el mercado por construcción (CAL-52: reparte la misma banda); "
                          "el PoF es cero idéntico y no mide ningún costo de la equidad")
            else:
                cl = clase(wp, wx, gp, gx, mec)
                if cl in ("intercambio", "P2P domina"):
                    pof, motivo = rel, ""
                else:
                    pof = np.nan
                    motivo = (f"{mec} deja más bienestar que el mercado: el mercado no es la asignación "
                              f"eficiente del par y no hay precio de la justicia que medir")
            filas.append(dict(caso=caso, mecanismo=mec, W_P2P=wp, W_X=wx, gini_P2P=gp, gini_X=gx,
                              brecha_rel=rel, PoF_P2P_a_X=pof, clase=cl, motivo=motivo, fuente_X=de))
    d = pd.DataFrame(filas)

    # compuerta: reproduce la cifra frente a C4 ya registrada (§14.6, e1/C2)
    c4 = d[d.mecanismo == "C4"].set_index("caso")
    for caso in CASOS:
        a, b = c4.loc[caso], sep.loc[caso]
        exige(a.W_P2P == float(b.W_P2P) and a.W_X == float(b.W_C4), f"{caso}: W frente a C4 distinto del de septiembre")
        exige(a.gini_P2P == float(b.gini_P2P) and a.gini_X == float(b.gini_C4), f"{caso}: Gini distinto del de septiembre")
        exige(abs(a.PoF_P2P_a_X - float(b.PoF_P2P_a_C4)) <= 1e-15, f"{caso}: PoF frente a C4 distinto del de septiembre")
        exige(a.clase == b.clase, f"{caso}: clase frente a C4 distinta de la de septiembre")
    compuerta("C4 reproduce precio_justicia_2026-09-27 (e1/C2, §14.6) en los 13 casos: W y Gini al bit, "
              "PoF a 10⁻¹⁵ y la misma clase")
    compuerta("beneficio_total de PoF_Fairness = Resumen (1 COP) en P2P, C1, C2, C3 y C4; e1/P (comunidad) "
              "trae los mismos B (1 COP) y Gini (al redondeo de sus 6 decimales) de P2P, C1, C3 y C4")
    compuerta("el C2 de CAL-52 (columna C2 de Resumen) tiene el W del mercado en los 13 casos (1 COP): "
              "sin precio de la justicia")

    for r in d.itertuples():
        if r.mecanismo == "C2_CAL52":
            continue
        k = f"pj__{r.caso}__{r.mecanismo}"
        cifra(k + "__W_COP", r.W_X, "COP", r.fuente_X)
        cifra(k + "__gini", r.gini_X, "-", r.fuente_X)
        cifra(k + "__brecha_rel", r.brecha_rel, "-", "(W_P2P - W_X) / W_P2P")
        if np.isfinite(r.PoF_P2P_a_X):
            cifra(k + "__PoF", r.PoF_P2P_a_X, "-", "(W_P2P - W_X) / W_P2P, clase " + r.clase)
    for caso in CASOS:
        f = d[(d.caso == caso) & (d.mecanismo == "C1")].iloc[0]
        cifra(f"pj__{caso}__P2P__W_COP", f.W_P2P, "COP", "Resumen")
        cifra(f"pj__{caso}__P2P__gini", f.gini_P2P, "-", "PoF_Fairness")

    d.to_csv(OUT / "precio_justicia_13casos.csv", index=False, encoding="utf-8",
             float_format="%.17g", lineterminator="\n")
    c = pd.DataFrame(CIFRAS)
    exige(not c.clave.duplicated().any(), "claves repetidas")
    c.to_csv(OUT / "cifras.csv", index=False, encoding="utf-8", lineterminator="\n")
    guion = Path(__file__).resolve()
    pd.DataFrame([dict(ruta=guion.relative_to(RAIZ).as_posix(), bytes=guion.stat().st_size, sha256=sha256(guion))]) \
        .to_csv(OUT / "GUIONES.csv", index=False, lineterminator="\n")

    # resumen en el registro
    for mec in ("C1", "C2", "C3", "C4"):
        x = d[d.mecanismo == mec]
        say(f"  {mec}: " + "; ".join(f"{r.caso} {r.clase}"
                                     + (f" {100 * r.PoF_P2P_a_X:.1f} %" if np.isfinite(r.PoF_P2P_a_X) else "")
                                     for r in x.itertuples()))
        say(f"     intercambio {int((x.clase == 'intercambio').sum())}, P2P domina "
            f"{int((x.clase == 'P2P domina').sum())}, {mec} domina {int((x.clase == mec + ' domina').sum())}, "
            f"otro {int((x.clase == 'otro').sum())}")

    leidos = sorted(set(LEIDOS))
    (OUT / "procedencia.txt").write_text(
        f"Precio de la justicia del mercado P2P frente a C1, C2 y C3 (encargo P5, D-8), {t0:%Y-%m-%d %H:%M}\n"
        f"Guion: {guion.relative_to(RAIZ).as_posix()} (sha256 {sha256(guion)})\n"
        f"Python {platform.python_version()}, numpy {np.__version__}, pandas {pd.__version__}\n"
        f"compuertas: {len(COMPUERTAS)}\ncifras: {len(c)}\n"
        "Definición: PoF(P2P → X) = (W_P2P − W_X) / W_P2P (Bertsimas, Farias y Trichakis; C-208, §14.6), "
        "Gini del beneficio por institución; clase como precio_justicia_p2p_c4.py.\n"
        "C2 = el PPA de §14.22 (e1/P). La columna C2 de Resumen (CAL-52) no tiene precio: mismo W que el mercado.\n"
        "PoF vacío donde X deja más que el mercado (X domina u otro), con su motivo.\n"
        f"Artefactos leídos con huella ({len(leidos)}):\n" + "".join(f"  - {x}\n" for x in leidos)
        + "Compuertas:\n" + "".join(f"  - {x}\n" for x in COMPUERTAS), encoding="utf-8")
    say(f"[P5] {len(COMPUERTAS)} compuertas, {len(c)} cifras, {len(leidos)} artefactos con huella, "
        f"{(datetime.now() - t0).total_seconds():.0f} s")
    (OUT / "logs" / "precio_justicia.log").write_text("\n".join(LOG) + "\n", encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except MedicionError as ex:
        print(f"[P5] DETENIDO: {ex}")
        sys.exit(2)
