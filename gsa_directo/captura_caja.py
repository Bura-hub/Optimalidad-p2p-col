"""La captura dentro de la caja del analisis de sensibilidad global (CC,
2026-12-14; encargo P11, diseno de
`Documentos/Tesis_entrega/revision_2026-12-14/tratamientos/s5_diseno.md` §2).

Actividades 1.1 y 4.1. Hasta hoy la captura del reposo (D55; ecuacion G.1,
eta = X / X_optimo, con X_optimo el mayor ahorro del intercambio del mismo
volumen) solo se media en el punto base (CANON §4) y por terciles de dias
(§14.9): las muestras del GSA guardan el excedente, pero no el optimo de cada
hora, y la media de la captura es una media de cocientes horarios que no se
reconstruye de totales. Aqui se mide dentro de la caja.

LA CAJA Y LOS PUNTOS SON LOS DE EQ (`equidad_caja.py`, §14.35), SIN CAMBIOS:
las filas A y B de los `n` primeros bloques de la muestra de Saltelli del GSA
(semilla 42) en los doce casos del Sobol (CV2 fuera); con el defecto n = 512,
1 024 por caso y 12 288 en los doce, con el mismo `idx` que el CSV del GSA.

EL EVALUADOR Y EL MOTOR NO CAMBIAN. Cada trabajador envuelve
`core.ems_p2p.EMSP2P.run` (como `parametros_modelo_base/t7_servidor.py`) para
quedarse con los resultados horarios, y llama a `evaluador._evalua_todo` tal
cual. De esos resultados, sobre las HORAS RESUELTAS (sin motivo, con
vendedores, compradores y `P_star`, la regla de `main_simulation.py` al
escribir el almacen) CON OPTIMO POSITIVO, la regla de
`reformateo/documento/scripts/sonda/compara_matriz_reposo.py` (l. 302-308):
  - captura media      = media simple de `captura` de esas horas;
  - captura agregada   = sum(captura · optimo) / sum(optimo);
y ademas el numero de horas, la captura horaria minima, las horas con
captura menor que uno, sum(optimo) y sum(captura · optimo).

LOS CONTROLES, que fallan en voz alta (codigo 1, y ninguna cifra vale):
  1. EL PUNTO BASE de cada caso, antes de la caja: AL PESO contra la matriz
     del canon (`--matriz`, la comparacion de `compuerta_punto_base.py`, como
     EQ), con `--referencia-base` contra el `punto_base.csv` de esa compuerta,
     y su captura media y agregada contra CANON §4 (`CAPTURA_CANON`, de
     `compara_matriz_reposo.csv`, fila comunidad) a TOL_CAPTURA (el almacen
     guarda en float32). Con el control en rojo no se corre la caja.
  2. CADA PUNTO, con `--referencia-gsa`, contra su fila del GSA con H1
     (entradas a 1e-12; salidas comunes con la tolerancia de EQ).
  3. En cada punto, sum(captura · optimo) = la salida `excedente` del
     evaluador (TOL_EXCEDENTE relativa), y `retiros` = 0 (con retiros el
     motor no calcula las cotas, `ems_p2p.py` l. 2003).

UNA EVALUACION QUE FALLA no se imputa: queda con su motivo (codigo 3).

SALIDAS en `--salida-dir`: `captura_puntos.csv` (una fila por caso y punto,
el punto base con `fila` = «base»), `captura_resumen.csv` (por caso: el punto
base, minimo, p5, mediana, p95 y maximo de la media y de la agregada, y la
entrada con mayor correlacion de rangos con la media) y `resumen.txt`.

    python -u gsa_directo/captura_caja.py \\
        --matriz SALIDAS_SERVIDOR/matriz_reposo \\
        --referencia-base SALIDAS_SERVIDOR/captura_caja/base/punto_base.csv \\
        --referencia-gsa SALIDAS_SERVIDOR/gsa_directo_h1_2026-10-04 \\
        --salida-dir SALIDAS_SERVIDOR/captura_caja --procesos 16

    python -u gsa_directo/captura_caja.py --dia 2025-05-09 --casos E0 \\
        --n-base 2 --sin-escribir --procesos 2     # humo de un dia

Codigos: 0 todo bien; 1 un control en rojo; 2 uso; 3 evaluaciones fallidas
(con su motivo); 4 incompleta (`--reanudar` sigue donde quedo).
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

from gsa_directo import comun  # noqa: E402
from gsa_directo import equidad_caja as EQ  # noqa: E402  (puntos y el GSA)

N_BASE = EQ.N_BASE                # 512
TOL_CAPTURA = 1e-6                # contra CANON §4 (almacen en float32)
TOL_EXCEDENTE = 1e-6              # sum(captura·optimo) frente a `excedente`
TOL_UNO = 1e-9                    # captura «menor que uno»
MAX_ROJOS_GSA = EQ.MAX_ROJOS_GSA
NOMBRE_PUNTOS = "captura_puntos.csv"
NOMBRE_RESUMEN = "captura_resumen.csv"
# CANON §4, columnas «Captura media» y «Captura agregada»: fila «comunidad»
# de `entrega_matriz_reposo_2026-09-19/compara_matriz_reposo.csv`
# (`captura_media_nueva`, `captura_agregada_nueva`), con todas sus cifras.
CAPTURA_CANON = {
    "E0": (0.961162621926245, 0.971719711521318),
    "E2": (0.9918277964061168, 0.9983167023875544),
    "E4": (0.9951594705482236, 0.9991932240075098),
    "E1": (0.9872251713070376, 0.9962912605110866),
    "E3": (0.9948210050001054, 0.9991178875904848),
    "E5": (0.994957558979276, 0.9992265039694314),
    "P1": (0.9950625523601172, 0.9992832204892804),
    "P2": (0.9519084370686784, 0.9713778298179008),
    "K1": (0.9121923834590588, 0.9374281502180776),
    "I1": (0.9816187085995636, 0.9913292565281164),
    "N1": (0.9886744407327126, 0.995890849516866),
    "SINU": (0.956989078822722, 0.9613851295230506),
}
METRICAS = ("captura_media", "captura_agregada", "n_horas_captura",
            "captura_min", "n_captura_menor_1", "suma_optimo",
            "suma_captura_optimo")

_EST = {}


# ── La captura de un punto ─────────────────────────────────────────────────
def hora_resuelta(r) -> bool:
    """La regla de `main_simulation.py` (l. 1420-1441) para `resuelta` en el
    almacen: sin motivo, con vendedores y compradores, y con `P_star`."""
    if (getattr(r, "motivo", "") or ""):
        return False
    if not r.seller_ids or not r.buyer_ids:
        return False
    return r.P_star is not None


def metricas_captura(res) -> dict:
    """Las metricas de captura de una corrida (lista de resultados horarios
    del motor). Falla en voz alta con valores no finitos, capturas fuera de
    [0, 1] o sin ninguna hora con optimo positivo."""
    cap, opt = [], []
    for r in res:
        if not hora_resuelta(r):
            continue
        o = float(getattr(r, "excedente_optimo", float("nan")))
        c = float(getattr(r, "captura", float("nan")))
        if not (math.isfinite(o) and math.isfinite(c)):
            raise ValueError(f"hora {r.k}: optimo {o!r} o captura {c!r} no "
                             f"finitos")
        if o > 0.0:
            cap.append(c)
            opt.append(o)
    if not cap:
        raise ValueError("ninguna hora resuelta con optimo positivo")
    cap = np.asarray(cap, dtype=float)
    opt = np.asarray(opt, dtype=float)
    if cap.min() < -TOL_UNO or cap.max() > 1.0 + TOL_UNO:
        raise ValueError(f"captura fuera de [0, 1]: [{cap.min()!r}; "
                         f"{cap.max()!r}]")
    sco = float(np.sum(cap * opt))
    so = float(np.sum(opt))
    return dict(captura_media=float(np.mean(cap)),
                captura_agregada=sco / so,
                n_horas_captura=int(cap.size),
                captura_min=float(cap.min()),
                n_captura_menor_1=int(np.sum(cap < 1.0 - TOL_UNO)),
                suma_optimo=so, suma_captura_optimo=sco)


def comprueba_excedente(out: dict, met: dict) -> float:
    """Control 3: sum(captura · optimo) es el excedente del evaluador, y sin
    retiros. Devuelve la diferencia (COP)."""
    if float(out.get("retiros", 0.0)) != 0.0:
        raise ValueError(f"{int(out['retiros'])} retiros: con retiros el motor "
                         f"no calcula las cotas de la hora")
    exc = float(out["excedente"])
    dif = met["suma_captura_optimo"] - exc
    if not abs(dif) <= TOL_EXCEDENTE * max(1.0, abs(exc)):
        raise ValueError(f"sum(captura·optimo) = {met['suma_captura_optimo']!r}"
                         f" no es el excedente {exc!r} (dif {dif:.6g} COP)")
    return dif


def compara_canon(caso: str, met: dict) -> list:
    """Control 1 (captura): [(columna, canon, evaluado)] de las que difieren
    de CANON §4 mas que TOL_CAPTURA."""
    malas = []
    for k, ref in zip(("captura_media", "captura_agregada"),
                      CAPTURA_CANON[caso]):
        if not abs(met[k] - ref) <= TOL_CAPTURA:
            malas.append((k, ref, met[k]))
    return malas


def columnas() -> list:
    return (["caso", "idx", "fila", "bloque", *comun.NOMBRES, *METRICAS,
             "excedente", "dif_excedente", "n_horas_mercado", "n_cuantal",
             "retiros", "gsa_dif_max", "seg", "rss_mb", "motivo"])


def fila_punto(caso, idx, fila, bloque, x, out, met, dif) -> dict:
    f = dict(caso=caso, idx=idx, fila=fila, bloque=bloque)
    for nombre, v in zip(comun.NOMBRES, np.asarray(x, dtype=float)):
        f[nombre] = float(v)
    for k in METRICAS:
        f[k] = met[k]
    f["excedente"] = float(out["excedente"])
    f["dif_excedente"] = float(dif)
    for k in ("n_horas_mercado", "n_cuantal", "retiros"):
        f[k] = float(out[k])
    return f


# ── El pool ────────────────────────────────────────────────────────────────
def _inicia(datos, dia):
    """Cada trabajador envuelve `EMSP2P.run` para quedarse con los resultados
    horarios de la ultima corrida; el motor no cambia."""
    import core.ems_p2p as ems
    from gsa_directo import evaluador
    evaluador.inicia_proceso()
    comun.salida_utf8()
    _EST["datos"] = datos
    _EST["dia"] = dia
    run0 = ems.EMSP2P.run
    if not getattr(run0, "_captura_caja", False):
        def run_capturado(self, D, G, verbose_dr=False):
            out = run0(self, D, G, verbose_dr=verbose_dr)
            _EST["res"] = out[0]
            return out
        run_capturado._captura_caja = True
        ems.EMSP2P.run = run_capturado


def _tarea(args):
    caso, idx, fila, bloque, x = args
    from gsa_directo import evaluador
    if caso not in _EST:
        _EST[caso] = evaluador.prepara_caso(caso, _EST["datos"],
                                            dia=_EST["dia"])
    ins = _EST[caso]
    t0 = time.time()
    try:
        _EST.pop("res", None)
        with evaluador._silencio(True):
            out, cr, _nuevos = evaluador._evalua_todo(ins, x, 1.0, None, 1.0)
        res = _EST.pop("res", None)
        if res is None:
            raise ValueError("la envoltura de EMSP2P.run no guardo los "
                             "resultados horarios")
        met = metricas_captura(res)
        dif = comprueba_excedente(out, met)
        pa = net = None
        if fila == "base":
            pa = {e: np.asarray(v, dtype=float).copy()
                  for e, v in cr.net_benefit_per_agent.items()}
            pa.update({k: np.asarray(v, dtype=float).copy()
                       for k, v in _nuevos.items()})
            net = {e: float(v) for e, v in cr.net_benefit.items()}
    except ValueError as exc:
        return (caso, idx, fila, bloque, x, None, None, None, None, None,
                list(ins.nombres), time.time() - t0, comun.rss_mb(),
                f"{type(exc).__name__}: {exc}".replace("\n", " ")[:400])
    return (caso, idx, fila, bloque, x, out, met, dif, pa, net,
            list(ins.nombres), time.time() - t0, comun.rss_mb(), "")


def corre_pool(ex, tareas, al_terminar, procesos, tope_total=0.0,
               t_inicio=None) -> tuple:
    """La de `equidad_caja.py` (ventana acotada, CAL-43e) con la `_tarea` de
    este modulo."""
    t_inicio = time.time() if t_inicio is None else t_inicio
    ventana = max(2, 4 * int(procesos))
    cola = iter(tareas)
    vuelo = set()
    sometidas = 0
    cortado = False

    def llena():
        nonlocal sometidas, cortado
        while len(vuelo) < ventana:
            if tope_total and time.time() - t_inicio > tope_total:
                cortado = True
                return
            try:
                t = next(cola)
            except StopIteration:
                return
            vuelo.add(ex.submit(_tarea, t))
            sometidas += 1

    llena()
    parar = False
    while vuelo:
        listos, _ = wait(vuelo, return_when=FIRST_COMPLETED)
        for fu in listos:
            vuelo.discard(fu)
            if al_terminar(fu.result()) == "parar":
                parar = True
        if parar:
            cortado = True
            continue
        if not cortado:
            llena()
    if not cortado:
        try:
            next(cola)
            cortado = True
        except StopIteration:
            pass
    return sometidas, cortado


# ── El resumen ─────────────────────────────────────────────────────────────
def _num(v):
    return float(v) if v not in (None, "") else float("nan")


def _rangos(v: np.ndarray) -> np.ndarray:
    """Rangos con empates promediados (los de Spearman)."""
    from scipy.stats import rankdata
    return rankdata(np.asarray(v, dtype=float), method="average")


def resume_caso(caso: str, filas: list) -> dict:
    base = [f for f in filas if f["fila"] == "base" and not f["motivo"]]
    caja = [f for f in filas if f["fila"] in ("A", "B")]
    buenas = [f for f in caja if not f["motivo"]]
    r = dict(caso=caso, n_puntos=len(caja), n_buenas=len(buenas),
             n_fallidas=len(caja) - len(buenas))
    b = base[0] if base else None
    for k in ("captura_media", "captura_agregada"):
        v = np.array([_num(f[k]) for f in buenas])
        r[f"{k}_base"] = _num(b[k]) if b else float("nan")
        r[f"{k}_canon"] = CAPTURA_CANON.get(caso, (math.nan, math.nan))[
            0 if k == "captura_media" else 1]
        if v.size:
            r[f"{k}_min"] = float(v.min())
            r[f"{k}_p05"] = float(np.percentile(v, 5))
            r[f"{k}_p50"] = float(np.percentile(v, 50))
            r[f"{k}_p95"] = float(np.percentile(v, 95))
            r[f"{k}_max"] = float(v.max())
    if len(buenas) >= 3:
        y = _rangos(np.array([_num(f["captura_media"]) for f in buenas]))
        mejor, rho_m = "", 0.0
        for x in comun.NOMBRES:
            xr = _rangos(np.array([_num(f[x]) for f in buenas]))
            if np.std(xr) > 0 and np.std(y) > 0:
                rho = float(np.corrcoef(xr, y)[0, 1])
                r[f"spearman_{x}"] = rho
                if abs(rho) > abs(rho_m):
                    mejor, rho_m = x, rho
        r["entrada_dominante"] = mejor
        r["spearman_dominante"] = rho_m
    difs = [_num(f["gsa_dif_max"]) for f in buenas if f["gsa_dif_max"] != ""]
    r["gsa_comprobados"] = len(difs)
    r["gsa_dif_max"] = max(difs) if difs else float("nan")
    de = [abs(_num(f["dif_excedente"])) for f in buenas]
    r["dif_excedente_max"] = max(de) if de else float("nan")
    return r


def texto_resumen(resumenes, control, fallos, dia, rojo_gsa) -> str:
    l = ["", "  LA CAPTURA DENTRO DE LA CAJA DEL GSA (CC): media y agregada "
         "sobre las horas resueltas con optimo positivo", ""]
    for r in resumenes:
        l.append(f"  {r['caso']}: {r['n_buenas']} puntos buenos de "
                 f"{r['n_puntos']} ({r['n_fallidas']} fallidos); contra el GSA: "
                 f"{r['gsa_comprobados']} (max |dif| {r['gsa_dif_max']:.3g}); "
                 f"|sum(cap·opt) - excedente| max {r['dif_excedente_max']:.3g}"
                 f" COP")
        for k in ("captura_media", "captura_agregada"):
            if f"{k}_min" not in r:
                continue
            l.append(f"    {k:<17s} base {r[f'{k}_base']:.6f} (canon "
                     f"{r[f'{k}_canon']:.6f})  min {r[f'{k}_min']:.4f}  p5 "
                     f"{r[f'{k}_p05']:.4f}  p50 {r[f'{k}_p50']:.4f}  p95 "
                     f"{r[f'{k}_p95']:.4f}  max {r[f'{k}_max']:.4f}")
        if r.get("entrada_dominante"):
            l.append(f"    mayor correlacion de rangos con la media: "
                     f"{r['entrada_dominante']} ({r['spearman_dominante']:+.3f})")
        l.append("")
    l.append("  CONTROL DEL PUNTO BASE: " + ", ".join(
        f"{c} {v}" for c, v in control.items()))
    if rojo_gsa:
        l.append(f"  CONTROL CONTRA EL GSA EN ROJO en {len(rojo_gsa)} puntos; "
                 f"el primero: {rojo_gsa[0]}")
    if dia:
        l.append(f"  HUMO DE UN DIA ({dia}): sin control contra el canon; "
                 f"estas cifras no son resultados")
    if fallos:
        l.append(f"  EVALUACIONES FALLIDAS: {len(fallos)}")
        for c, i, m in fallos[:20]:
            l.append(f"    {c} idx {i}: {m[:200]}")
    l.append("")
    return "\n".join(l)


def lee_puntos(ruta: Path) -> list:
    if not ruta.exists():
        return []
    with open(ruta, newline="", encoding="utf-8") as fh:
        filas = list(csv.DictReader(fh))
    cols = columnas()
    return [f for f in filas if None not in f
            and all(f.get(c) is not None for c in cols) and f.get("caso")]


# ── La orden ───────────────────────────────────────────────────────────────
def ejecuta(argv=None) -> int:
    comun.salida_utf8()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--matriz", default=None,
                    help="la matriz por reposo del canon (OBLIGATORIA salvo "
                         "con --dia)")
    ap.add_argument("--referencia-base", default=None)
    ap.add_argument("--referencia-gsa", default=None)
    ap.add_argument("--casos", nargs="+", default=list(comun.CASOS_SOBOL))
    ap.add_argument("--n-base", type=int, default=N_BASE)
    ap.add_argument("--max-puntos", type=int, default=0)
    ap.add_argument("--procesos", type=int, default=4)
    ap.add_argument("--salida-dir", default=str(comun.RAIZ / "SALIDAS_SERVIDOR"
                                                / "captura_caja"))
    ap.add_argument("--sin-escribir", action="store_true")
    ap.add_argument("--reanudar", action="store_true")
    ap.add_argument("--tope-total", type=float, default=0.0)
    ap.add_argument("--sin-huella-canon", action="store_true")
    ap.add_argument("--permite-omitir", action="store_true")
    ap.add_argument("--dia", default=None)
    ap.add_argument("--mte-root", default=None)
    ap.add_argument("--cache", default=None)
    args = ap.parse_args(argv)

    malos = [c for c in args.casos if c not in comun.CASOS]
    if malos:
        print(f"  casos desconocidos: {malos}")
        return 2
    fuera = [c for c in args.casos if c in comun.SOLO_DETERMINISTAS
             or c not in CAPTURA_CANON]
    if fuera:
        print(f"  {fuera}: fuera de la caja, como en el GSA (CV2 no corre el "
              f"Sobol)")
        return 2
    if args.n_base < 1 or args.procesos < 1:
        print("  --n-base y --procesos tienen que ser positivos")
        return 2
    if args.dia and (args.referencia_gsa or args.referencia_base
                     or args.matriz):
        print("  --dia es un humo sin controles: no se combina con la matriz "
              "ni con las referencias")
        return 2
    from gsa_directo import tarifa_extrema as TE
    matriz = None
    if args.dia is None:
        if not args.matriz:
            print("  --matriz es obligatoria (el control del punto base "
                  "contra el canon); solo --dia la omite")
            return 2
        matriz = Path(args.matriz)
        if not matriz.is_absolute():
            matriz = comun.RAIZ / matriz
        if not args.sin_huella_canon:
            from gsa_directo.compuerta_punto_base import (HUELLAS_CANON,
                                                          huella_libro)
            ajenos = []
            for c in args.casos:
                try:
                    if huella_libro(matriz / c) != HUELLAS_CANON.get(c):
                        ajenos.append(c)
                except OSError as exc:
                    print(f"  CANON ILEGIBLE en {c}: {exc}")
                    return 2
            if ajenos:
                print(f"  LA MATRIZ NO ES LA DEL CANON 2026-09: "
                      f"{' '.join(ajenos)}")
                return 2
    ref = None
    if args.referencia_base:
        ref = TE.lee_referencia(Path(args.referencia_base))
        faltan = [c for c in args.casos if c not in ref]
        if faltan:
            print(f"  {args.referencia_base} no trae {faltan}")
            return 2

    puntos = EQ.puntos_caja(args.n_base)
    if args.max_puntos:
        puntos = puntos[:args.max_puntos]
    gsa = {}
    if args.referencia_gsa:
        dg = Path(args.referencia_gsa)
        if not dg.is_absolute():
            dg = comun.RAIZ / dg
        for c in args.casos:
            try:
                gsa[c] = EQ.lee_gsa(dg, c, [p[0] for p in puntos])
            except (OSError, ValueError) as exc:
                print(f"  REFERENCIA DEL GSA ILEGIBLE en {c}: {exc}")
                return 2

    salida = Path(args.salida_dir)
    ruta_p = salida / NOMBRE_PUNTOS
    hechos = set()
    previas = []
    if not args.sin_escribir:
        previas = lee_puntos(ruta_p)
        if previas and not args.reanudar:
            print(f"  {ruta_p} ya tiene {len(previas)} filas: --reanudar sigue "
                  f"donde quedo, u otra --salida-dir")
            return 2
        hechos = {(f["caso"], int(f["idx"])) for f in previas
                  if f["fila"] in ("A", "B")}

    from gsa_directo import evaluador
    cache = (Path(args.cache) if args.cache else
             None if args.sin_escribir else salida / "cache")
    print("=" * 70)
    print("LA CAPTURA DENTRO DE LA CAJA DEL GSA (CC)")
    print("=" * 70)
    print(f"  casos    {' '.join(args.casos)}")
    print(f"  puntos   {len(puntos)} por caso: filas A y B de los "
          f"{args.n_base} primeros bloques de la muestra del GSA (semilla "
          f"{comun.SEMILLA})" + (f", recortados a {args.max_puntos}"
                                 if args.max_puntos else ""))
    print(f"  control  punto base contra "
          + ("NADA (humo de un dia)" if args.dia else
             f"{matriz} y CANON §4" + (f" y {args.referencia_base}"
                                       if ref else ""))
          + (f"; cada punto contra el GSA de {args.referencia_gsa}"
             if gsa else "; SIN comparar los puntos con el GSA")
          + "; en cada punto, sum(captura·optimo) = excedente y 0 retiros")
    print(f"  procesos {args.procesos}"
          + (f"; tope de sometimiento {args.tope_total:.0f} s"
             if args.tope_total else ""))
    if hechos:
        print(f"  reanuda: {len(hechos)} puntos ya escritos")
    t0 = time.time()
    datos = evaluador.carga_mte(args.mte_root, cache)

    base_res = {}
    filas_nuevas = []
    fallos = []
    rojo_gsa = []
    control = {}
    rojo = []
    escritor = {"fh": None, "w": None, "n": 0}
    cols = columnas()

    def abre():
        if args.sin_escribir or escritor["fh"] is not None:
            return
        salida.mkdir(parents=True, exist_ok=True)
        nuevo = not ruta_p.exists() or ruta_p.stat().st_size == 0
        escritor["fh"] = open(ruta_p, "a", newline="", encoding="utf-8")
        escritor["w"] = csv.DictWriter(escritor["fh"], fieldnames=cols)
        if nuevo:
            escritor["w"].writeheader()

    def escribe(f):
        filas_nuevas.append(f)
        if args.sin_escribir:
            return
        abre()
        escritor["w"].writerow({c: EQ._txt(f.get(c, "")) for c in cols})
        escritor["n"] += 1
        escritor["fh"].flush()
        if escritor["n"] % 50 == 0:
            os.fsync(escritor["fh"].fileno())

    def al_base(r):
        base_res[r[0]] = r

    def al_punto(r):
        caso, idx, fila, bloque, x, out, met, dif, _pa, _net, _nom, s, rss, \
            m = r
        if out is None:
            fallos.append((caso, idx, m))
            f = dict(caso=caso, idx=idx, fila=fila, bloque=bloque,
                     seg=round(s, 3), rss_mb=rss, motivo=m)
            for nombre, v in zip(comun.NOMBRES, x):
                f[nombre] = float(v)
            escribe(f)
            return None
        f = fila_punto(caso, idx, fila, bloque, x, out, met, dif)
        f["gsa_dif_max"] = ""
        if caso in gsa:
            peor, malas = EQ.compara_gsa(out, x, gsa[caso][idx])
            f["gsa_dif_max"] = peor
            if malas:
                rojo_gsa.append((caso, idx, malas[:3]))
                print(f"    DIFIERE DEL GSA {caso} idx {idx}: {malas[:3]}",
                      flush=True)
        f.update(seg=round(s, 3), rss_mb=rss, motivo="")
        escribe(f)
        if len(rojo_gsa) >= MAX_ROJOS_GSA:
            return "parar"
        return None

    with ProcessPoolExecutor(max_workers=args.procesos, initializer=_inicia,
                             initargs=(datos, args.dia)) as ex:
        # ── 1. el punto base, antes de la caja ───────────────────────────
        tareas_base = [(c, -1, "base", -1, comun.PUNTO_BASE.copy())
                       for c in args.casos]
        corre_pool(ex, tareas_base, al_base, args.procesos)
        for c in args.casos:
            (_c, _i, _f, _b, x, out, met, dif, pa, net, nom, s, rss,
             m) = base_res[c]
            if out is None:
                control[c] = f"FALLA: {m}"
                rojo.append((c, "evaluacion", m))
                continue
            if args.dia:
                control[c] = "sin control (humo de un dia)"
            else:
                malas = TE.control_canon(matriz, c, out, pa, net, nom,
                                         args.permite_omitir,
                                         not args.sin_huella_canon)
                if ref is not None:
                    malas += [(c, f"punto_base {col}", r_, v, d, t, False)
                              for col, r_, v, d, t
                              in TE.compara_referencia(out, ref[c])]
                malas += [(c, f"CANON §4 {k}", r_, v, abs(v - r_),
                           TOL_CAPTURA, False)
                          for k, r_, v in compara_canon(c, met)]
                if malas:
                    control[c] = f"DIFIERE en {len(malas)}"
                    for f_ in malas[:20]:
                        print(f"      DIFIERE {c} {f_[1]}: canon {f_[2]!r} "
                              f"evaluado {f_[3]!r} |dif| {f_[4]:.3g} > "
                              f"{f_[5]:.3g}", flush=True)
                    rojo.extend((c, f_[1], "") for f_ in malas)
                else:
                    control[c] = "al peso"
            print(f"  control {c:<5} punto base: {control[c]}; captura media "
                  f"{met['captura_media']:.6f} (canon "
                  f"{CAPTURA_CANON[c][0]:.6f}), agregada "
                  f"{met['captura_agregada']:.6f} (canon "
                  f"{CAPTURA_CANON[c][1]:.6f}); sum(cap·opt) - excedente "
                  f"{dif:.3g} COP", flush=True)
        if rojo:
            print(f"CAPTURA EN LA CAJA: CONTROL DEL PUNTO BASE EN ROJO en "
                  f"{len({r[0] for r in rojo})} casos; no se corre la caja y "
                  f"NINGUNA cifra vale")
            return 1
        ya_base = {f["caso"] for f in previas if f["fila"] == "base"}
        for c in args.casos:
            if c in ya_base:
                continue
            (_c, _i, _f, _b, x, out, met, dif, _pa, _net, _nom, s, rss,
             _m) = base_res[c]
            fb = fila_punto(c, -1, "base", -1, x, out, met, dif)
            fb.update(gsa_dif_max="", seg=round(s, 3), rss_mb=rss, motivo="")
            escribe(fb)
        # ── 2. la caja ───────────────────────────────────────────────────
        tareas = [(c, i, fila, b, x) for c in args.casos
                  for (i, fila, b, x) in puntos if (c, i) not in hechos]
        print(f"  {len(tareas)} puntos por evaluar", flush=True)
        t_caja = time.time()
        _som, cortado = corre_pool(ex, tareas, al_punto, args.procesos,
                                   args.tope_total, t_caja)
    if escritor["fh"] is not None:
        escritor["fh"].flush()
        os.fsync(escritor["fh"].fileno())
        escritor["fh"].close()
    print(f"  {len(filas_nuevas)} filas nuevas en {time.time() - t0:.0f} s",
          flush=True)

    todas = (lee_puntos(ruta_p) if not args.sin_escribir
             else [{c: EQ._txt(f.get(c, "")) for c in cols}
                   for f in filas_nuevas])
    todas = [{k: ("" if v is None else str(v)) for k, v in f.items()}
             for f in todas]
    resumenes = [resume_caso(c, [f for f in todas if f["caso"] == c])
                 for c in args.casos]
    txt = texto_resumen(resumenes, control, fallos, args.dia, rojo_gsa)
    print(txt)
    if not args.sin_escribir:
        EQ.escribe_resumen(salida / NOMBRE_RESUMEN, resumenes)
        (salida / "resumen.txt").write_text(txt, encoding="utf-8")
        print(f"  escrito {salida}/{NOMBRE_PUNTOS}, {NOMBRE_RESUMEN} y "
              f"resumen.txt")
    if rojo_gsa:
        print(f"CAPTURA EN LA CAJA: {len(rojo_gsa)} PUNTOS DIFIEREN DEL GSA: "
              f"el evaluador o la caja no son los del canon; NINGUNA cifra "
              f"vale")
        return 1
    if cortado:
        print("CAPTURA EN LA CAJA INCOMPLETA: el tope de sometimiento dejo "
              "puntos sin correr; --reanudar sigue donde quedo")
        return 4
    if fallos:
        print(f"CAPTURA EN LA CAJA TERMINADA CON {len(fallos)} EVALUACIONES "
              f"FALLIDAS (con su motivo)")
        return 3
    print("CAPTURA EN LA CAJA TERMINADA: control "
          + ("sin comprobar (humo de un dia)" if args.dia
             else "del punto base AL PESO y contra CANON §4")
          + (f"; los {sum(r['gsa_comprobados'] for r in resumenes)} puntos "
             f"iguales a los del GSA" if gsa else "")
          + "; sum(captura·optimo) = excedente en todos")
    return 0


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(ejecuta())
