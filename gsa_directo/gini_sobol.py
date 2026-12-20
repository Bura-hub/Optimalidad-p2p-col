"""Los indices de Sobol del Gini (GG, 2026-12-20; encargo D del escalado).

Actividades 3.3 y 4.1. La propuesta promete la sensibilidad relativa de cada
metrica con indices de sensibilidad global; la equidad (el Gini del beneficio
por institucion, C-214) solo tenia la caja sin indices (CANON §14.35), porque
las muestras del GSA guardan por institucion brechas y no niveles. Este modulo
NO EVALUA NADA: lee el `equidad_puntos.csv` que deja
`equidad_caja.py --saltelli-completa` (la muestra de Saltelli entera del GSA
directo, con el n del canon: D73 a D79) y calcula, caso por caso:

  - S1, ST y su semiancho al 95 % del Gini de los nueve mecanismos de
    `equidad_caja.MECANISMOS` y de las dos diferencias que deciden la clase
    frente a C4 (gini_P2P - gini_C4 y gini_P2Pcom - gini_C4), con
    `analizar.indices` (SALib, segundo orden, 1 000 remuestreos, semilla 42),
    en los n anidados de `analizar.niveles_de_n` (16, 32, ..., n);
  - S2 con el n mayor;
  - la convergencia con el criterio de NIVEL del GSA (|dST| <= 0,03 entre los
    dos ultimos n y semiancho de ST <= 0,08), fijado aqui antes de correr. Un
    Gini de varianza nula no tiene indices (se marca y cuenta como cumplido).

Exige la muestra completa: 14·n filas por caso, cada `idx` una vez, sin
ninguna fallida y con todas las entradas iguales a `comun.muestra(n)` a
1e-12; si no, codigo 1 y no escribe nada. El Gini se recalcula de las
instituciones de la fila y se coteja con la columna (1e-12).

    python -u gsa_directo/gini_sobol.py --puntos SALIDAS_SERVIDOR/gsa_gini_2026-12/equidad_puntos.csv \\
        --salida-dir SALIDAS_SERVIDOR/gsa_gini_2026-12

Escribe `indices_gini.csv`, `s2_gini.csv`, `convergencia_gini.csv` y
`INFORME_GINI.md`. Codigos: 0 bien; 1 muestra incompleta o incoherente; 2 uso.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from gsa_directo import analizar, comun  # noqa: E402
from gsa_directo.equidad_caja import MECANISMOS, gini  # noqa: E402

CRITERIO = (0.03, 0.08)          # el de los niveles del GSA (analizar.CRITERIOS)
DIFERENCIAS = {"dgini_P2P_C4": ("P2P", "C4"), "dgini_P2Pcom_C4": ("P2Pcom", "C4")}
SALIDAS = tuple(f"gini_{m}" for m in MECANISMOS) + tuple(DIFERENCIAS)
TOL_X = 1e-12


class MuestraError(RuntimeError):
    pass


def matrices(df: pd.DataFrame, caso: str, n: int) -> tuple:
    """(X, Y) en el orden de `idx` de un caso, o MuestraError."""
    d = df[(df["caso"] == caso) & (df["fila"] != "base")].copy()
    if (d["motivo"].fillna("").astype(str).str.strip() != "").any():
        raise MuestraError(f"{caso}: hay evaluaciones fallidas")
    d["idx"] = d["idx"].astype(int)
    if d["idx"].duplicated().any():
        raise MuestraError(f"{caso}: idx repetidos")
    M = comun.B * n
    if sorted(d["idx"]) != list(range(M)):
        raise MuestraError(f"{caso}: {len(d)} filas; se esperaban las {M} "
                           f"de la muestra (14 x {n})")
    d = d.sort_values("idx")
    X = d[comun.NOMBRES].to_numpy(dtype=float)
    if not np.allclose(X, comun.muestra(n), rtol=0, atol=TOL_X):
        raise MuestraError(f"{caso}: las entradas no son las de la muestra "
                           f"del GSA (semilla {comun.SEMILLA}, n = {n})")
    Y = {}
    del_caso = comun.nombres_caso(caso)
    for m in MECANISMOS:
        g = d[f"gini_{m}"].to_numpy(dtype=float)
        cols = [f"{m}__{i}" for i in del_caso]
        V = d[cols].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
        if not np.isfinite(V).all():
            raise MuestraError(f"{caso}: beneficio por institucion de {m} no "
                               f"finito o vacio")
        for j in range(M):
            if abs(gini(V[j]) - g[j]) > 1e-12:
                raise MuestraError(f"{caso} idx {j}: gini_{m} no es el de "
                                   f"sus instituciones")
        Y[f"gini_{m}"] = g
    for s, (a, c) in DIFERENCIAS.items():
        Y[s] = Y[f"gini_{a}"] - Y[f"gini_{c}"]
    for s, y in Y.items():
        if not np.isfinite(y).all():
            raise MuestraError(f"{caso}: {s} no finito")
    return X, Y


def analiza_caso(caso: str, n: int, Y: dict, remuestreos=analizar.REMUESTREOS
                 ) -> tuple:
    filas, s2, conv = [], [], []
    ns = analizar.niveles_de_n(n)
    nombres = comun.NOMBRES
    for k in ns:
        sel = np.arange(k * comun.B)
        for s in SALIDAS:
            Si = analizar.indices(comun.PROBLEMA, Y[s][sel], comun.SEMILLA,
                                  remuestreos)
            for i, x in enumerate(nombres):
                filas.append(dict(
                    caso=caso, n=k, salida=s, entrada=x,
                    rotulo_entrada=comun.ROTULOS.get(x, x),
                    S1=np.nan if Si is None else float(Si["S1"][i]),
                    S1_conf=np.nan if Si is None else float(Si["S1_conf"][i]),
                    ST=np.nan if Si is None else float(Si["ST"][i]),
                    ST_conf=np.nan if Si is None else float(Si["ST_conf"][i]),
                    varianza_nula=Si is None))
            if k == ns[-1] and Si is not None:
                for i in range(len(nombres)):
                    for j in range(i + 1, len(nombres)):
                        s2.append(dict(caso=caso, n=k, salida=s,
                                       entrada_i=nombres[i], entrada_k=nombres[j],
                                       S2=float(Si["S2"][i, j]),
                                       S2_conf=float(Si["S2_conf"][i, j])))
    df = pd.DataFrame(filas)
    if len(ns) >= 2:
        a = df[df.n == ns[-2]].set_index(["salida", "entrada"])
        b = df[df.n == ns[-1]].set_index(["salida", "entrada"])
        for (s, x), f in b.iterrows():
            d = abs(float(f.ST) - float(a.loc[(s, x)].ST))
            ok = bool(f.varianza_nula) or bool(
                np.isfinite(d) and d <= CRITERIO[0] and f.ST_conf <= CRITERIO[1])
            conv.append(dict(caso=caso, salida=s, entrada=x, n=ns[-1], dST=d,
                             ST_conf=float(f.ST_conf), cumple=ok))
    return filas, s2, conv


def informe(ind: pd.DataFrame, conv: pd.DataFrame, n_de: dict) -> str:
    l = ["# Indices de Sobol del Gini (GG)", "",
         "ST con su semiancho al 95 %, en el n mayor de cada caso; la entrada "
         "que manda es la de mayor ST. «conv» = cumple el criterio de nivel "
         f"(|dST| <= {CRITERIO[0]}, semiancho <= {CRITERIO[1]}) en todas las "
         "entradas.", ""]
    l.append("| Caso | n | Salida | Entrada que manda | ST | Semiancho | conv |")
    l.append("|---|---:|---|---|---:|---:|---|")
    for caso, n in n_de.items():
        d = ind[(ind.caso == caso) & (ind.n == n)]
        for s in SALIDAS:
            e = d[d.salida == s]
            if e["varianza_nula"].all():
                l.append(f"| {caso} | {n} | {s} | varianza nula | | | si |")
                continue
            f = e.loc[e["ST"].idxmax()]
            c = conv[(conv.caso == caso) & (conv.salida == s)]
            ok = ("sin par de n" if not len(c)
                  else "si" if c["cumple"].all() else "no")
            l.append(f"| {caso} | {n} | {s} | {f.entrada} | {f.ST:.3f} | "
                     f"{f.ST_conf:.3f} | {ok} |")
    return "\n".join(l) + "\n"


def ejecuta(argv=None) -> int:
    comun.salida_utf8()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--puntos", required=True)
    ap.add_argument("--salida-dir", required=True)
    ap.add_argument("--casos", nargs="+", default=list(comun.CASOS_SOBOL))
    ap.add_argument("--n-diseno", type=int, default=comun.N_BASE_DISENO)
    ap.add_argument("--n-resto", type=int, default=comun.N_BASE_RESTO)
    ap.add_argument("--sin-escribir", action="store_true")
    a = ap.parse_args(argv)
    malos = [c for c in a.casos if c not in comun.CASOS_SOBOL]
    if malos:
        print(f"  casos fuera del Sobol: {malos}")
        return 2
    df = pd.read_csv(a.puntos, dtype={"motivo": str, "fila": str})
    n_de = {c: comun.n_base_de(c, a.n_diseno, a.n_resto) for c in a.casos}
    ind, s2, conv = [], [], []
    for c, n in n_de.items():
        try:
            _X, Y = matrices(df, c, n)
        except MuestraError as e:
            print(f"GINI SOBOL: MUESTRA INCOMPLETA O INCOHERENTE: {e}; no se "
                  f"escribe nada")
            return 1
        f, s, v = analiza_caso(c, n, Y)
        ind += f
        s2 += s
        conv += v
        print(f"  {c:<5} n = {n}: {len(f)} indices", flush=True)
    di, ds = pd.DataFrame(ind), pd.DataFrame(s2)
    dc = pd.DataFrame(conv, columns=["caso", "salida", "entrada", "n", "dST",
                                     "ST_conf", "cumple"])
    txt = informe(di, dc, n_de)
    print(txt)
    if not a.sin_escribir:
        out = Path(a.salida_dir)
        out.mkdir(parents=True, exist_ok=True)
        di.to_csv(out / "indices_gini.csv", index=False, lineterminator="\n")
        ds.to_csv(out / "s2_gini.csv", index=False, lineterminator="\n")
        dc.to_csv(out / "convergencia_gini.csv", index=False, lineterminator="\n")
        (out / "INFORME_GINI.md").write_text(txt, encoding="utf-8")
    print("GINI SOBOL TERMINADO")
    return 0


if __name__ == "__main__":
    sys.exit(ejecuta())
