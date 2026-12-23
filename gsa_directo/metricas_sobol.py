"""Los indices de Sobol de las metricas que no los tenian (MS, 2026-12-22):
autosuficiencia, autoconsumo, factor de coincidencia y precio de la justicia.

Actividades 3.3 y 4.1. La propuesta pide la sensibilidad global de las
ganancias, la equidad «y otras metricas de desempeno»; las brechas (CANON
§13) y el Gini (§14.55) ya la tienen. El diseno es el MISMO del GSA directo
del canon (D73 a D79): seis entradas, la muestra de Saltelli entera, n = 2 048
en E0, E2 y E4 y 512 en los demas, semilla 42, CV2 fuera. Definiciones, las
del canon, sin ninguna nueva:

  - autoconsumo = suma min(G, D) / suma G y autosuficiencia = suma min(G, D) /
    suma D, de los circuitos medidos. Son de la fisica: unicos por caso, no
    dependen del mecanismo;
  - factor de coincidencia (D20, opcion C, `analysis/coincidencia.py`): el del
    mercado P2P y el de C4 son los que calcula `run_comparison` en cada
    evaluacion; el del P2P colectivo sigue `coincidencia_p2pcol` de
    `p2p_colectivo_derivados.py` (§14.24). C1 vale 0 y C5 vale 1 por
    construccion, y C2 y C3 no acreditan: no llevan indices;
  - precio de la justicia frente a C4 (§14.6): (W_X - W_C4) / W_X, con X el
    mercado P2P y el P2P colectivo. Solo es un PRECIO donde C4 es mas
    equitativo; en los demas puntos es la ventaja relativa sobre C4.

Tres ordenes:

  evaluar   evalua la muestra con el evaluador del GSA sin cambios
            (`evaluador._evalua_todo`) y guarda las metricas de coincidencia
            y las fisicas. Controles: el punto base contra la hoja
            `Coincidencia` de la matriz del canon (1e-9) y CADA punto contra
            su fila del GSA con H1 (`equidad_caja.compara_gsa`).
  indices   no evalua: junta esos puntos con los W de
            `equidad_puntos.csv` (§14.55) y calcula S1, ST, S2, semianchos y
            convergencia con `analizar.indices` y el criterio de nivel del
            GSA. Rehace ademas las metricas fisicas desde las series.
  fisicas   solo las metricas fisicas, desde las series (segundos).

    python -u gsa_directo/metricas_sobol.py evaluar \\
        --matriz SALIDAS_SERVIDOR/matriz_reposo \\
        --referencia-gsa SALIDAS_SERVIDOR/gsa_directo_h1_2026-10-04 \\
        --salida-dir SALIDAS_SERVIDOR/gsa_metricas_2026-12 --procesos 16
    python -u gsa_directo/metricas_sobol.py indices \\
        --equidad SALIDAS_SERVIDOR/gsa_gini_2026-12/equidad_puntos.csv \\
        --salida-dir SALIDAS_SERVIDOR/gsa_metricas_2026-12 --procesos 12

Codigos: 0 bien; 1 un control en rojo o la muestra incompleta; 2 uso; 3
evaluaciones fallidas (con su motivo; --reanudar no las repite).
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from gsa_directo import analizar, comun  # noqa: E402
from gsa_directo import equidad_caja as EC  # noqa: E402

FISICAS = ("autoconsumo", "autosuficiencia")
COINC = ("coinc_P2P", "coinc_P2Pcom", "coinc_C4")
CONSTANTES = {"coinc_C1": 0.0, "coinc_C5": 1.0}
SALIDAS = (*FISICAS, *COINC, "dcoinc_P2P_C4", "dcoinc_P2Pcom_C4",
           "pof_P2P_C4", "pof_P2Pcom_C4")
CRITERIO = (0.03, 0.08)          # el de nivel del GSA, fijado antes de correr
TOL = 1e-12
TOL_BASE = 1e-9
MAX_ROJOS = 10
PUNTOS = "metricas_puntos.csv"
COLUMNAS = ["caso", "idx", *comun.NOMBRES, *FISICAS, *COINC, *CONSTANTES,
            "gsa_dif_max", "seg", "motivo"]
_EST: dict = {}


class ControlError(RuntimeError):
    pass


# ── Las metricas ────────────────────────────────────────────────────────────
def fisicas(G, D) -> dict:
    """Autoconsumo y autosuficiencia de los circuitos medidos."""
    G, D = np.maximum(G, 0.0), np.maximum(D, 0.0)
    a = float(np.minimum(G, D).sum())
    return dict(autoconsumo=a / float(G.sum()),
                autosuficiencia=a / float(D.sum()))


def coincidencia_pcom(G, D, v, q, mes) -> float:
    """La del P2P colectivo: lo transado coincide (D-7); el residual va al
    fondo con el reparto igual y se acredita contra la importacion residual."""
    from analysis.coincidencia import _cuenta_mes, _razon
    G, D = np.maximum(G, 0.0), np.maximum(D, 0.0)
    sr = np.maximum(np.maximum(G - D, 0.0) - v, 0.0)
    dr = np.maximum(np.maximum(D - G, 0.0) - q, 0.0)
    N = G.shape[0]
    fondo = sr.sum(axis=0)
    mes = np.asarray(mes)
    pares = [_cuenta_mes(np.full((N, 1), 1.0 / N) * fondo[None, mes == m],
                         dr[:, mes == m]) for m in np.unique(mes)]
    dentro = float(np.asarray(q, dtype=float).sum())
    return _razon(pares + [(dentro, dentro)])


def pof(w_x, w_c4):
    """(W_X - W_C4) / W_X (CANON §14.6)."""
    w_x, w_c4 = np.asarray(w_x, float), np.asarray(w_c4, float)
    if (w_x <= 0).any():
        raise ValueError("precio de la justicia: beneficio no positivo")
    return (w_x - w_c4) / w_x


def evalua_punto(ins, x) -> tuple:
    """(salidas del GSA, metricas). El evaluador no se toca: se observa la
    llamada con que liquida el P2P colectivo, que lleva las series y los
    flujos (G_klim, D, v, q) del punto."""
    from gsa_directo import evaluador
    visto = []
    original = evaluador.valor_p2p_colectivo

    def observa(G, D, v, q, *resto):
        visto.append((G, D, v, q))
        return original(G, D, v, q, *resto)

    evaluador.valor_p2p_colectivo = observa
    try:
        with evaluador._silencio(True):
            out, cr, _ = evaluador._evalua_todo(ins, x, 1.0, None, 1.0)
    finally:
        evaluador.valor_p2p_colectivo = original
    if len(visto) != 2:              # la guarda de C4 (sin flujos) y la real
        raise ValueError(f"{len(visto)} liquidaciones del colectivo; eran 2")
    G, D, v, q = visto[-1]
    if abs(float(v.sum()) - out["energia"]) > 1e-6 * max(1.0, out["energia"]):
        raise ValueError("lo vendido dentro no es la energia del mercado")
    m = fisicas(G, D)
    m["coinc_P2Pcom"] = coincidencia_pcom(G, D, v, q, ins.mes_m)
    for e in ("P2P", "C4", "C1", "C5"):
        m[f"coinc_{e}"] = float(cr.coincidencia[e])
    for k, valor in m.items():
        if not (np.isfinite(valor) and -TOL <= valor <= 1.0 + TOL):
            raise ValueError(f"{k} = {valor!r} fuera de [0, 1]")
    for k, c in CONSTANTES.items():
        if abs(m[k] - c) > TOL_BASE:
            raise ValueError(f"{k} = {m[k]!r}; por construccion es {c}")
    return out, m


# ── evaluar ─────────────────────────────────────────────────────────────────
def _inicia(datos):
    from gsa_directo import evaluador
    evaluador.inicia_proceso()
    _EST["datos"] = datos


def _tarea(t):
    from gsa_directo import evaluador
    caso, idx, x = t
    t0 = time.time()
    try:
        if caso not in _EST:
            _EST[caso] = evaluador.prepara_caso(caso, _EST["datos"])
        out, m = evalua_punto(_EST[caso], x)
        return caso, idx, x, out, m, time.time() - t0, ""
    except ValueError as exc:
        return (caso, idx, x, None, {}, time.time() - t0,
                f"{type(exc).__name__}: {exc}".replace("\n", " ")[:300])


def _corre(ex, tareas, al_terminar, procesos):
    """Ventana acotada (CAL-43e); `al_terminar` devuelve True para parar."""
    cola, vuelo, parar = iter(tareas), set(), False
    while True:
        while not parar and len(vuelo) < 4 * procesos:
            t = next(cola, None)
            if t is None:
                break
            vuelo.add(ex.submit(_tarea, t))
        if not vuelo:
            return parar
        listos, vuelo = wait(vuelo, return_when=FIRST_COMPLETED)
        for f in listos:
            parar = bool(al_terminar(f.result())) or parar


def control_base(matriz: Path, caso: str, m: dict) -> list:
    """El punto base contra la hoja `Coincidencia` del libro del canon."""
    hoja = pd.read_excel(matriz / caso / "outputs"
                         / "resultados_comparacion.xlsx",
                         sheet_name="Coincidencia").set_index("escenario")["valor"]
    return [(e, float(hoja[e]), m[f"coinc_{e}"]) for e in ("P2P", "C4", "C1", "C5")
            if not abs(float(hoja[e]) - m[f"coinc_{e}"]) <= TOL_BASE]


def evaluar(a) -> int:
    from gsa_directo import evaluador
    raiz = comun.RAIZ
    matriz, ref = raiz / a.matriz, raiz / a.referencia_gsa
    if not a.sin_huella_canon:
        from gsa_directo.compuerta_punto_base import (HUELLAS_CANON,
                                                      huella_libro)
        ajenos = [c for c in a.casos
                  if huella_libro(matriz / c) != HUELLAS_CANON.get(c)]
        if ajenos:
            print(f"LA MATRIZ NO ES LA DEL CANON 2026-09: {ajenos}")
            return 2
    salida = raiz / a.salida_dir
    salida.mkdir(parents=True, exist_ok=True)
    ruta = salida / PUNTOS
    hechos = set()
    if ruta.exists():
        if not a.reanudar:
            print(f"{ruta} ya existe: --reanudar u otra --salida-dir")
            return 2
        prev = pd.read_csv(ruta, usecols=["caso", "idx"])
        hechos = set(zip(prev.caso, prev.idx.astype(int)))
    tareas, gsa = [], {}
    for c in a.casos:
        X = comun.muestra(comun.n_base_de(c, a.n_diseno, a.n_resto))
        idx = [i for i in range(len(X)) if (c, i) not in hechos]
        idx = idx[:a.max_puntos] if a.max_puntos else idx
        gsa[c] = EC.lee_gsa_numerico(ref, c, idx) if idx else {}
        tareas += [(c, i, X[i]) for i in idx]
    print(f"METRICAS (MS): {len(tareas)} puntos por evaluar, {len(hechos)} ya "
          f"hechos, {a.procesos} procesos", flush=True)
    datos = evaluador.carga_mte(a.mte_root, salida / "cache")
    t0, rojos, fallos, n = time.time(), [], [], 0
    with ProcessPoolExecutor(max_workers=a.procesos, initializer=_inicia,
                             initargs=(datos,)) as ex:
        def al_base(r):
            c, _i, _x, _o, m, _s, motivo = r
            malas = [motivo] if motivo else control_base(matriz, c, m)
            rojos.extend((c, x) for x in malas)
            print(f"  base {c:<5} {'EN ROJO ' + str(malas) if malas else 'igual al canon'}: "
                  + ", ".join(f"{k} {v:.4f}" for k, v in m.items()), flush=True)

        _corre(ex, [(c, -1, comun.PUNTO_BASE.copy()) for c in a.casos],
               al_base, a.procesos)
        if rojos:
            print("CONTROL DEL PUNTO BASE EN ROJO: no se corre la muestra")
            return 1
        nuevo = not hechos
        with open(ruta, "a", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNAS)
            if nuevo:
                w.writeheader()

            def al_punto(r):
                nonlocal n
                c, i, x, out, m, s, motivo = r
                fila = dict(caso=c, idx=i, seg=round(s, 3), motivo=motivo,
                            **{k: repr(float(v)) for k, v in zip(comun.NOMBRES, x)},
                            **{k: repr(float(v)) for k, v in m.items()})
                if motivo:
                    fallos.append((c, i, motivo))
                else:
                    peor, malas = EC.compara_gsa(out, x, gsa[c][i])
                    fila["gsa_dif_max"] = peor
                    if malas:
                        rojos.append((c, i, malas[:2]))
                        print(f"  DIFIERE DEL GSA {c} {i}: {malas[:2]}", flush=True)
                w.writerow(fila)
                n += 1
                if n % 500 == 0:
                    fh.flush()
                    os.fsync(fh.fileno())
                if n % 5000 == 0:
                    v = (time.time() - t0) / n
                    print(f"  {n}/{len(tareas)} · faltan "
                          f"{v * (len(tareas) - n) / 3600:.1f} h", flush=True)
                return len(rojos) >= MAX_ROJOS

            _corre(ex, tareas, al_punto, a.procesos)
    print(f"  {n} puntos en {time.time() - t0:.0f} s; distintos del GSA: "
          f"{len(rojos)}; fallidos: {len(fallos)}")
    if rojos:
        print("METRICAS: PUNTOS DISTINTOS DEL GSA; NINGUNA cifra vale")
        return 1
    if fallos:
        print(f"METRICAS CON EVALUACIONES FALLIDAS: {fallos[:5]}")
        return 3
    print("METRICAS EVALUADAS: todos los puntos iguales a los del GSA")
    return 0


# ── fisicas ─────────────────────────────────────────────────────────────────
def fisicas_caso(caso: str, n: int, datos) -> pd.DataFrame:
    """Las dos metricas fisicas en toda la muestra, desde las series."""
    from gsa_directo import evaluador
    ins = evaluador.prepara_caso(caso, datos)
    X = comun.muestra(n)
    g, d = comun.NOMBRES.index("e_G"), comun.NOMBRES.index("e_D")
    pares, inv = np.unique(X[:, [g, d]], axis=0, return_inverse=True)
    val = [fisicas(ins.G * eg, ins.D * ed) for eg, ed in pares]
    return pd.DataFrame(val).iloc[inv.reshape(-1)].reset_index(drop=True)


# ── indices ─────────────────────────────────────────────────────────────────
def _ordena(df: pd.DataFrame, caso: str, X: np.ndarray, que: str) -> pd.DataFrame:
    d = df[df.caso == caso].sort_values("idx").reset_index(drop=True)
    if list(d["idx"].astype(int)) != list(range(len(X))):
        raise ControlError(f"{que}, {caso}: {len(d)} filas; eran {len(X)}")
    if not np.allclose(d[comun.NOMBRES].to_numpy(float), X, rtol=0, atol=TOL):
        raise ControlError(f"{que}, {caso}: las entradas no son las del GSA")
    return d


def analiza_caso(caso: str, Y: dict, n: int,
                 remuestreos: int = analizar.REMUESTREOS) -> tuple:
    """(indices, S2, convergencia, resumen) de un caso."""
    ind, s2, conv, res = [], [], [], []
    ns = analizar.niveles_de_n(n)
    ab = analizar.filas_ab(n, comun.B)
    for s, y in Y.items():
        ult = {}
        for k in ns:
            Si = analizar.indices(comun.PROBLEMA, y[:k * comun.B],
                                  comun.SEMILLA, remuestreos)
            ult[k] = Si
            for i, x in enumerate(comun.NOMBRES):
                ind.append(dict(caso=caso, n=k, salida=s, entrada=x,
                                varianza_nula=Si is None,
                                **{q: np.nan if Si is None else float(Si[q][i])
                                   for q in ("S1", "S1_conf", "ST", "ST_conf")}))
        Si = ult[ns[-1]]
        if Si is not None:
            s2 += [dict(caso=caso, n=n, salida=s, entrada_i=comun.NOMBRES[i],
                        entrada_k=comun.NOMBRES[j], S2=float(Si["S2"][i, j]),
                        S2_conf=float(Si["S2_conf"][i, j]))
                   for i in range(comun.D_ENTRADAS)
                   for j in range(i + 1, comun.D_ENTRADAS)]
        if len(ns) >= 2:
            ant = ult[ns[-2]]
            for i, x in enumerate(comun.NOMBRES):
                if Si is None or ant is None:
                    conv.append(dict(caso=caso, salida=s, entrada=x, n=n,
                                     dST=np.nan, ST_conf=np.nan,
                                     cumple=Si is None and ant is None))
                    continue
                dd = abs(float(Si["ST"][i]) - float(ant["ST"][i]))
                cf = float(Si["ST_conf"][i])
                conv.append(dict(caso=caso, salida=s, entrada=x, n=n, dST=dd,
                                 ST_conf=cf, cumple=bool(dd <= CRITERIO[0]
                                                         and cf <= CRITERIO[1])))
        ya = y[ab]
        res.append(dict(caso=caso, salida=s, puntos=int(ya.size),
                        minimo=ya.min(), p5=np.percentile(ya, 5),
                        mediana=np.median(ya), p95=np.percentile(ya, 95),
                        maximo=ya.max()))
    return ind, s2, conv, res


def _uno(t):
    return t[0], analiza_caso(*t)


def informe(ind, conv, n_de) -> str:
    l = ["# Indices de Sobol de las otras metricas (MS)", "",
         "La entrada de mayor ST en el n mayor, con su semiancho al 95 %.", "",
         "| Caso | n | Salida | Manda | ST | Semiancho | Converge |",
         "|---|---:|---|---|---:|---:|---|"]
    for c, n in n_de.items():
        for s in SALIDAS:
            d = ind[(ind.caso == c) & (ind.n == n) & (ind.salida == s)]
            if d.varianza_nula.all():
                l.append(f"| {c} | {n} | {s} | constante | | | si |")
                continue
            f = d.loc[d.ST.idxmax()]
            k = conv[(conv.caso == c) & (conv.salida == s)]
            ok = "si" if len(k) and k.cumple.all() else "no"
            l.append(f"| {c} | {n} | {s} | {f.entrada} | {f.ST:.3f} | "
                     f"{f.ST_conf:.3f} | {ok} |")
    return "\n".join(l) + "\n"


def indices(a) -> int:
    from gsa_directo import evaluador
    salida = comun.RAIZ / a.salida_dir
    n_de = {c: comun.n_base_de(c, a.n_diseno, a.n_resto) for c in a.casos}
    cols = ["caso", "idx", "fila", *comun.NOMBRES, "W_P2P", "W_P2Pcom", "W_C4"]
    eq = pd.read_csv(comun.RAIZ / a.equidad, usecols=cols)
    eq = eq[eq.fila != "base"]
    pt = pd.read_csv(salida / PUNTOS, dtype={"motivo": str})
    datos = evaluador.carga_mte(a.mte_root, salida / "cache")
    trabajos = []
    try:
        if (pt["motivo"].fillna("") != "").any():
            raise ControlError("hay evaluaciones fallidas")
        for c, n in n_de.items():
            X = comun.muestra(n)
            e, p = _ordena(eq, c, X, "equidad"), _ordena(pt, c, X, "metricas")
            Y = {k: p[k].to_numpy(float) for k in (*FISICAS, *COINC)}
            aparte = fisicas_caso(c, n, datos)
            for k in FISICAS:
                dif = float(np.abs(aparte[k].to_numpy() - Y[k]).max())
                if dif > TOL:
                    raise ControlError(f"{c}: {k} no es el de las series ({dif:.2g})")
            Y["dcoinc_P2P_C4"] = Y["coinc_P2P"] - Y["coinc_C4"]
            Y["dcoinc_P2Pcom_C4"] = Y["coinc_P2Pcom"] - Y["coinc_C4"]
            for m in ("P2P", "P2Pcom"):
                Y[f"pof_{m}_C4"] = pof(e[f"W_{m}"], e["W_C4"])
            # Una metrica constante salvo el redondeo no tiene indices.
            Y = {k: (np.full_like(y, y[0]) if np.ptp(y) <= TOL else y)
                 for k, y in Y.items()}
            trabajos.append((c, {k: Y[k] for k in SALIDAS}, n))
    except ControlError as exc:
        print(f"METRICAS: {exc}; no se escribe nada")
        return 1
    hecho = {}
    with ProcessPoolExecutor(max_workers=a.procesos) as ex:
        for c, r in ex.map(_uno, trabajos):
            hecho[c] = r
            print(f"  {c}: indices listos", flush=True)
    tablas = [pd.DataFrame([f for c in a.casos for f in hecho[c][k]])
              for k in range(4)]
    if tablas[2].empty:              # un solo n: no hay con que comparar
        tablas[2] = pd.DataFrame(columns=["caso", "salida", "entrada", "n",
                                          "dST", "ST_conf", "cumple"])
    for nombre, t in zip(("indices_metricas.csv", "s2_metricas.csv",
                          "convergencia_metricas.csv", "resumen_caja.csv"), tablas):
        t.to_csv(salida / nombre, index=False, lineterminator="\n")
    txt = informe(tablas[0], tablas[2], n_de)
    (salida / "INFORME_METRICAS.md").write_text(txt, encoding="utf-8")
    print(txt)
    print("METRICAS SOBOL TERMINADO")
    return 0


def ejecuta(argv=None) -> int:
    comun.salida_utf8()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("orden", choices=("evaluar", "indices", "fisicas"))
    ap.add_argument("--matriz", default="SALIDAS_SERVIDOR/matriz_reposo")
    ap.add_argument("--referencia-gsa",
                    default="SALIDAS_SERVIDOR/gsa_directo_h1_2026-10-04")
    ap.add_argument("--equidad",
                    default="SALIDAS_SERVIDOR/gsa_gini_2026-12/equidad_puntos.csv")
    ap.add_argument("--salida-dir", default="SALIDAS_SERVIDOR/gsa_metricas_2026-12")
    ap.add_argument("--casos", nargs="+", default=list(comun.CASOS_SOBOL))
    ap.add_argument("--n-diseno", type=int, default=comun.N_BASE_DISENO)
    ap.add_argument("--n-resto", type=int, default=comun.N_BASE_RESTO)
    ap.add_argument("--max-puntos", type=int, default=0)
    ap.add_argument("--procesos", type=int, default=4)
    ap.add_argument("--reanudar", action="store_true")
    ap.add_argument("--sin-huella-canon", action="store_true")
    ap.add_argument("--mte-root", default=None)
    a = ap.parse_args(argv)
    malos = [c for c in a.casos if c not in comun.CASOS_SOBOL]
    if malos or a.procesos < 1:
        print(f"casos fuera del Sobol: {malos}; procesos {a.procesos}")
        return 2
    if a.orden == "evaluar":
        return evaluar(a)
    if a.orden == "indices":
        return indices(a)
    from gsa_directo import evaluador
    datos = evaluador.carga_mte(a.mte_root, None)
    for c in a.casos:
        d = fisicas_caso(c, comun.n_base_de(c, a.n_diseno, a.n_resto), datos)
        print(f"  {c:<5} " + "; ".join(
            f"{k} {d[k].min():.4f} a {d[k].max():.4f}" for k in FISICAS), flush=True)
    return 0


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(ejecuta())
