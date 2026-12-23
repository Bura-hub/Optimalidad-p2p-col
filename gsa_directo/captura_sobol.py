"""Los indices de Sobol de la captura (CS, 2026-12-23; pedido del autor).

Actividades 1.1 y 4.1. CANON §14.51 mide la captura (D55) en las filas A y B
de los 512 primeros bloques y la lee por correlacion de rangos. Aqui se mide
en TODA la muestra de Saltelli del GSA directo (§13; D77: n = 2 048 en E0, E2
y E4 y 512 en los demas; semilla 42; CV2 fuera) y se calculan S1, ST y S2.

No se cambia nada de lo que ya produjo cifras: la captura de un punto es la
de `captura_caja.py` (envoltura de `EMSP2P.run`, horas resueltas con optimo
positivo) y los indices, los de `metricas_sobol.analiza_caso` (SALib, 1 000
remuestreos, criterio de nivel 0,03 y 0,08).

CONTROLES, que fallan en voz alta: el punto base contra CANON §4; cada punto
contra su fila del GSA con H1; sum(captura·optimo) = excedente; y, antes de
los indices, los 12 288 puntos de §14.51 iguales en el mismo `idx`.

    python -u gsa_directo/captura_sobol.py evaluar --procesos 16
    python -u gsa_directo/captura_sobol.py indices --procesos 8

Codigos: 0 bien; 1 un control en rojo; 2 uso; 3 evaluaciones fallidas.
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from gsa_directo import captura_caja as CC  # noqa: E402
from gsa_directo import comun  # noqa: E402
from gsa_directo import equidad_caja as EC  # noqa: E402
from gsa_directo import metricas_sobol as MS  # noqa: E402

SALIDAS = ("captura_media", "captura_agregada")
PUNTOS = "captura_puntos.csv"
MAX_ROJOS = 10
TOL_PREVIA = 1e-12               # contra los puntos de §14.51


def _escribe(w, r, dif_gsa=""):
    caso, idx, fila, bloque, x, out, met, dif, _pa, _net, _nom, seg, rss, mot = r
    if mot:
        f = {k: "" for k in CC.columnas()}
        f.update(caso=caso, idx=idx, fila=fila, bloque=bloque)
        f.update({k: repr(float(v)) for k, v in zip(comun.NOMBRES, x)})
    else:
        f = CC.fila_punto(caso, idx, fila, bloque, x, out, met, dif)
        f = {k: repr(v) if isinstance(v, float) else v for k, v in f.items()}
    f.update(gsa_dif_max=dif_gsa, seg=round(seg, 3), rss_mb=round(rss, 1),
             motivo=mot)
    w.writerow(f)


def evaluar(a) -> int:
    from gsa_directo import evaluador
    salida, ref = comun.RAIZ / a.salida_dir, comun.RAIZ / a.referencia_gsa
    salida.mkdir(parents=True, exist_ok=True)
    ruta, hechos = salida / PUNTOS, set()
    if ruta.exists():
        if not a.reanudar:
            print(f"{ruta} ya existe: --reanudar u otra --salida-dir")
            return 2
        prev = pd.read_csv(ruta, usecols=["caso", "idx"])
        hechos = set(zip(prev.caso, prev.idx.astype(int)))
    tareas, gsa = [], {}
    for c in a.casos:
        ps = [p for p in EC.puntos_saltelli(
            comun.n_base_de(c, a.n_diseno, a.n_resto)) if (c, p[0]) not in hechos]
        ps = ps[:a.max_puntos] if a.max_puntos else ps
        gsa[c] = EC.lee_gsa_numerico(ref, c, [p[0] for p in ps]) if ps else {}
        tareas += [(c, *p) for p in ps]
    print(f"CAPTURA (CS): {len(tareas)} puntos por evaluar, {len(hechos)} ya "
          f"hechos, {a.procesos} procesos", flush=True)
    datos = evaluador.carga_mte(a.mte_root, salida / "cache")
    t0, rojos, fallos, n = time.time(), [], [], 0
    with ProcessPoolExecutor(max_workers=a.procesos, initializer=CC._inicia,
                             initargs=(datos, None)) as ex:
        def al_base(r):
            malas = [r[13]] if r[13] else CC.compara_canon(r[0], r[6])
            rojos.extend((r[0], m) for m in malas)
            print(f"  base {r[0]:<5} " + (f"EN ROJO {malas}" if malas else
                  "igual al canon: " + ", ".join(
                      f"{k} {r[6][k]:.6f}" for k in SALIDAS)), flush=True)

        CC.corre_pool(ex, [(c, -1, "base", -1, comun.PUNTO_BASE.copy())
                           for c in a.casos], al_base, a.procesos)
        if rojos:
            print("CONTROL DEL PUNTO BASE EN ROJO: no se corre la muestra")
            return 1
        with open(ruta, "a", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=CC.columnas())
            if not hechos:
                w.writeheader()

            def al_punto(r):
                nonlocal n
                peor = ""
                if r[13]:
                    fallos.append((r[0], r[1], r[13]))
                else:
                    peor, malas = EC.compara_gsa(r[5], r[4], gsa[r[0]][r[1]])
                    if malas:
                        rojos.append((r[0], r[1], malas[:2]))
                        print(f"  DIFIERE DEL GSA {rojos[-1]}", flush=True)
                _escribe(w, r, peor)
                n += 1
                if n % 500 == 0:
                    fh.flush()
                    os.fsync(fh.fileno())
                if n % 5000 == 0:
                    v = (time.time() - t0) / n
                    print(f"  {n}/{len(tareas)} · faltan "
                          f"{v * (len(tareas) - n) / 3600:.1f} h", flush=True)
                return "parar" if len(rojos) >= MAX_ROJOS else None

            CC.corre_pool(ex, tareas, al_punto, a.procesos)
    print(f"  {n} puntos en {time.time() - t0:.0f} s; distintos del GSA: "
          f"{len(rojos)}; fallidos: {len(fallos)}")
    if rojos:
        print("CAPTURA: PUNTOS DISTINTOS DEL GSA; NINGUNA cifra vale")
        return 1
    if fallos:
        print(f"CAPTURA CON EVALUACIONES FALLIDAS: {fallos[:5]}")
        return 3
    print("CAPTURA EVALUADA: todos los puntos iguales a los del GSA")
    return 0


def compara_previa(pt: pd.DataFrame, previa: pd.DataFrame) -> tuple:
    """(puntos comunes con §14.51, mayor diferencia de las dos capturas)."""
    q = previa[previa.fila != "base"]
    m = pt.merge(q, on=["caso", "idx"], suffixes=("", "_q"))
    d = [np.abs(m[k] - m[f"{k}_q"]).max() for k in SALIDAS]
    return len(m), float(max(d)) if len(m) else float("nan")


def informe(ind, conv, n_de) -> str:
    l = ["# Indices de Sobol de la captura (CS)", "",
         "Las dos entradas de mayor ST en el n mayor, con su semiancho.", "",
         "| Caso | n | Salida | Manda | Segunda | Suma S1 | Converge |",
         "|---|---:|---|---|---|---:|---|"]
    for c, n in n_de.items():
        for s in SALIDAS:
            d = ind[(ind.caso == c) & (ind.n == n) & (ind.salida == s)]
            if d.varianza_nula.all():
                l.append(f"| {c} | {n} | {s} | constante | | | si |")
                continue
            o = d.sort_values("ST", ascending=False, kind="stable")
            x = [f"{f.entrada} {f.ST:.3f} ({f.ST_conf:.3f})"
                 for f in o.head(2).itertuples()]
            k = conv[(conv.caso == c) & (conv.salida == s)]
            ok = "si" if len(k) and k.cumple.all() else "no"
            l.append(f"| {c} | {n} | {s} | {x[0]} | {x[1]} | {d.S1.sum():.3f} "
                     f"| {ok} |")
    return "\n".join(l) + "\n"


def indices(a) -> int:
    salida = comun.RAIZ / a.salida_dir
    n_de = {c: comun.n_base_de(c, a.n_diseno, a.n_resto) for c in a.casos}
    pt = pd.read_csv(salida / PUNTOS, dtype={"motivo": str, "fila": str})
    if (pt["motivo"].fillna("") != "").any():
        print("CAPTURA: hay evaluaciones fallidas; no se escribe nada")
        return 1
    trabajos = []
    try:
        for c, n in n_de.items():
            p = MS._ordena(pt, c, comun.muestra(n), "captura")
            trabajos.append((c, {k: p[k].to_numpy(float) for k in SALIDAS}, n))
    except MS.ControlError as exc:
        print(f"CAPTURA: {exc}; no se escribe nada")
        return 1
    if a.previa:
        k, d = compara_previa(pt, pd.read_csv(comun.RAIZ / a.previa,
                                              dtype={"fila": str}))
        quiero = sum(2 * min(n, CC.N_BASE) for n in n_de.values())
        print(f"  contra §14.51: {k} puntos comunes (eran {quiero}), "
              f"diferencia maxima {d:.2g}")
        if k != quiero or not d <= TOL_PREVIA:
            print("CAPTURA: NO ES LA DE §14.51; no se escribe nada")
            return 1
    hecho = {}
    with ProcessPoolExecutor(max_workers=a.procesos) as ex:
        for c, r in ex.map(MS._uno, trabajos):
            hecho[c] = r
            print(f"  {c}: indices listos", flush=True)
    t = [pd.DataFrame([f for c in a.casos for f in hecho[c][k]])
         for k in range(4)]
    if t[2].empty:                   # un solo n: no hay con que comparar
        t[2] = pd.DataFrame(columns=["caso", "salida", "entrada", "n", "dST",
                                     "ST_conf", "cumple"])
    for nombre, x in zip(("indices_captura.csv", "s2_captura.csv",
                          "convergencia_captura.csv", "resumen_caja.csv"), t):
        x.to_csv(salida / nombre, index=False, lineterminator="\n")
    txt = informe(t[0], t[2], n_de)
    (salida / "INFORME_CAPTURA.md").write_text(txt, encoding="utf-8")
    print(txt)
    print("CAPTURA SOBOL TERMINADO")
    return 0


def ejecuta(argv=None) -> int:
    comun.salida_utf8()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("orden", choices=("evaluar", "indices"))
    ap.add_argument("--referencia-gsa",
                    default="SALIDAS_SERVIDOR/gsa_directo_h1_2026-10-04")
    ap.add_argument("--previa", default="SALIDAS_SERVIDOR/"
                    "captura_caja_2026-12-15/captura_puntos.csv",
                    help="los puntos de §14.51; vacio para no comparar")
    ap.add_argument("--salida-dir", default="SALIDAS_SERVIDOR/gsa_captura_2026-12")
    ap.add_argument("--casos", nargs="+", default=list(comun.CASOS_SOBOL))
    ap.add_argument("--n-diseno", type=int, default=comun.N_BASE_DISENO)
    ap.add_argument("--n-resto", type=int, default=comun.N_BASE_RESTO)
    ap.add_argument("--max-puntos", type=int, default=0)
    ap.add_argument("--procesos", type=int, default=4)
    ap.add_argument("--reanudar", action="store_true")
    ap.add_argument("--mte-root", default=None)
    a = ap.parse_args(argv)
    malos = [c for c in a.casos if c not in comun.CASOS_SOBOL]
    if malos or a.procesos < 1:
        print(f"casos fuera del Sobol: {malos}; procesos {a.procesos}")
        return 2
    return evaluar(a) if a.orden == "evaluar" else indices(a)


if __name__ == "__main__":
    import multiprocessing as mp
    mp.freeze_support()
    sys.exit(ejecuta())
