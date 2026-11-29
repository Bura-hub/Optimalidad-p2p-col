"""
m14_factores_extremos.py — M14: las otras cinco entradas del GSA fuera de su caja
===============================================================================
Comentario C-7 de la revisión r1 y reunión con los asesores (2026-11-26, «fuera
del rango no hay variación»). El GSA directo (CANON §13.2) mueve cada entrada en
una caja. La tarifa ya se llevó a niveles extremos (TE, §14.32). Aquí se hace lo
mismo con las otras cinco, una a la vez y con las demás en 1, en los cinco casos
del artículo:

  f_bolsa   0,25  0,5  | caja 0,75 a 4 |  5  5,5  6  7  8
  f_peaje   0     0,5  | caja 0,85 a 1,15 |  1,5  2
  f_cv      0,1        | caja 0,25 a 2 |  3  4
  e_G       0,8   0,9  | caja 0,95 a 1,05 |  1,1  1,2
  e_D       0,8   0,9  | caja 0,95 a 1,05 |  1,1  1,2

EL MISMO EVALUADOR de TE (`gsa_directo/evaluador._evalua_todo`), sin cambios.
EL CONTROL: el punto base de cada caso tiene que dar, columna por columna y al
peso (mín(10⁻⁶ relativo, 0,5 COP)), el `base/punto_base.csv` de TE, que el
bloque 10 del canon ata a la matriz. Con el control en rojo sale con 1.
UNA EVALUACIÓN QUE FALLA (piso negativo, salida no finita) no se imputa: queda
con su motivo, y el código de salida es 3.

Brechas de la comunidad, con su signo frente al punto base (empate: medio peso):
P2P − C1, P2P − C4, P2P colectivo − C4 (`P2Pcom`) y C1 − C4.

    PYTHONUNBUFFERED=1 .venv/Scripts/python.exe -u \\
        reformateo/documento/scripts/articulo_r1/m14_factores_extremos.py \\
        --salida-dir <carpeta> --procesos 4
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import math
import platform
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402

from gsa_directo import comun  # noqa: E402
from gsa_directo.tarifa_extrema import compara_referencia, lee_referencia, signo  # noqa: E402

CASOS = ["E0", "E3", "E4", "I1", "SINU"]
REJILLA = {
    "f_bolsa": (0.25, 0.5, 5.0, 5.5, 6.0, 7.0, 8.0),
    "f_peaje": (0.0, 0.5, 1.5, 2.0),
    "f_cv": (0.1, 3.0, 4.0),
    "e_G": (0.8, 0.9, 1.1, 1.2),
    "e_D": (0.8, 0.9, 1.1, 1.2),
}
BRECHAS = {
    "P2P_menos_C1": ("P2P_menos_C1", 1.0),
    "P2P_menos_C4": ("P2P_menos_C4", 1.0),
    "P2Pcom_menos_C4": ("P2Pcom_menos_C4", 1.0),
    "C1_menos_C4": ("C4_menos_C1", -1.0),
}
REF = RAIZ / "SALIDAS_SERVIDOR" / "tarifa_extrema_2026-10-06" / "base" / "punto_base.csv"
_EST = {}


def punto(entrada: str | None, v: float | None) -> np.ndarray:
    x = comun.PUNTO_BASE.copy()
    if entrada is not None:
        x[comun.NOMBRES.index(entrada)] = float(v)
    return x


def _inicia(datos):
    from gsa_directo import evaluador
    evaluador.inicia_proceso()
    comun.salida_utf8()
    _EST["datos"] = datos


def _tarea(args):
    caso, entrada, v = args
    from gsa_directo import evaluador
    if caso not in _EST:
        _EST[caso] = evaluador.prepara_caso(caso, _EST["datos"])
    t0 = time.time()
    try:
        with evaluador._silencio(True):
            out, _cr, _n = evaluador._evalua_todo(_EST[caso], punto(entrada, v), 1.0, None, 1.0)
    except ValueError as exc:
        return caso, entrada, v, None, time.time() - t0, f"{type(exc).__name__}: {exc}"[:300]
    return caso, entrada, v, {k: float(x) for k, x in out.items()}, time.time() - t0, ""


def _bolsa(args):
    """Bolsa media del horizonte, con el techo de escasez ya aplicado, y techo
    mediano de los compradores, para un f_bolsa dado."""
    caso, v = args
    from gsa_directo import evaluador
    if caso not in _EST:
        _EST[caso] = evaluador.prepara_caso(caso, _EST["datos"])
    fa = evaluador.aplica_factores(_EST[caso], punto("f_bolsa", v))
    b, t = np.asarray(fa["bolsa"], dtype=float), np.asarray(fa["techo"], dtype=float)
    return caso, v, float(b.mean()), float(np.median(t))


GUIONES = ["reformateo/documento/scripts/articulo_r1/m14_factores_extremos.py",
           "gsa_directo/evaluador.py", "gsa_directo/tarifa_extrema.py", "gsa_directo/comun.py"]


def _git(*a) -> str:
    return subprocess.run(["git", *a], cwd=RAIZ, capture_output=True, text=True).stdout.strip()


def main(argv=None) -> int:
    comun.salida_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida-dir", required=True)
    ap.add_argument("--procesos", type=int, default=4)
    ap.add_argument("--casos", nargs="+", default=CASOS)
    ap.add_argument("--referencia", default=str(REF),
                    help="punto_base.csv de TE (§14.32) para el control")
    args = ap.parse_args(argv)
    ref_p = Path(args.referencia)
    from gsa_directo import evaluador

    ref = lee_referencia(ref_p)
    t0 = time.time()
    datos = evaluador.carga_mte(None, Path(args.salida_dir) / "cache")
    trabajos = [(c, None, None) for c in args.casos]
    trabajos += [(c, e, v) for c in args.casos for e, vs in REJILLA.items() for v in vs]
    with ProcessPoolExecutor(max_workers=args.procesos, initializer=_inicia,
                             initargs=(datos,)) as ex:
        res = list(ex.map(_tarea, trabajos))
        bol = list(ex.map(_bolsa, [(c, v) for c in args.casos for v in (1.0,) + REJILLA["f_bolsa"]]))
    print(f"  {len(trabajos)} evaluaciones en {time.time() - t0:.0f} s")
    por = {(c, e, v): (out, s, m) for c, e, v, out, s, m in res}

    rojo = False
    for c in args.casos:
        out, _s, m = por[(c, None, None)]
        if out is None:
            print(f"  control {c}: FALLA {m}")
            rojo = True
            continue
        malas = compara_referencia(out, ref[c])
        print(f"  control {c:<5} punto base: " + ("al peso" if not malas else f"DIFIERE en {len(malas)}"))
        for col, r, v, d, t in malas[:10]:
            print(f"      {col}: ref {r!r} evaluado {v!r} |dif| {d:.3g} > {t:.3g}")
        rojo |= bool(malas)

    filas, fallos, cambios = [], [], []
    for c in args.casos:
        base = por[(c, None, None)][0]
        for e, vs in REJILLA.items():
            for v in vs:
                out, s, m = por[(c, e, v)]
                fila = dict(caso=c, entrada=e, valor=v, seg=round(s, 2), motivo=m)
                if out is None:
                    fallos.append((c, e, v, m))
                    filas.append(fila)
                    continue
                fila["energia"] = out["energia"]
                for b, (col, sg) in BRECHAS.items():
                    x, xb = sg * out[col], sg * base[col]
                    fila[b] = x
                    fila[f"base_{b}"] = xb
                    fila[f"cambia_{b}"] = int(signo(x) != signo(xb))
                    if signo(x) != signo(xb):
                        cambios.append((c, e, v, b, xb, x))
                filas.append(fila)

    sal = Path(args.salida_dir)
    sal.mkdir(parents=True, exist_ok=True)
    campos = []
    for f in filas:
        campos += [k for k in f if k not in campos]
    with open(sal / "m14_factores_extremos.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=campos)
        w.writeheader()
        w.writerows(filas)

    print("\n  Brechas de la comunidad (MCOP), una entrada a la vez:")
    print(f"  {'caso':<5} {'entrada':<8} {'valor':>5}  {'P2P-C1':>8} {'P2P-C4':>8} {'P2Pcol-C4':>9} {'C1-C4':>8}  energia")
    for c in args.casos:
        b = por[(c, None, None)][0]
        print(f"  {c:<5} {'base':<8} {'1':>5}  " + " ".join(
            f"{sg * b[col] / 1e6:8.3f}" if k != "P2Pcom_menos_C4" else f"{sg * b[col] / 1e6:9.3f}"
            for k, (col, sg) in BRECHAS.items()) + f"  {b['energia']:9.1f}")
        for f in filas:
            if f["caso"] != c:
                continue
            if f["motivo"]:
                print(f"  {c:<5} {f['entrada']:<8} {f['valor']:>5g}  FALLA: {f['motivo'][:70]}")
                continue
            print(f"  {c:<5} {f['entrada']:<8} {f['valor']:>5g}  " + " ".join(
                (f"{f[k] / 1e6:8.3f}" if k != "P2Pcom_menos_C4" else f"{f[k] / 1e6:9.3f}")
                + ("*" if f[f"cambia_{k}"] else "") for k in BRECHAS) + f"  {f['energia']:9.1f}")
    print(f"\n  cambios de signo frente al punto base: {len(cambios)}")
    for c, e, v, b, xb, x in cambios:
        print(f"    {c} {e}={v:g} {b}: {xb / 1e6:.3f} -> {x / 1e6:.3f}")
    print(f"  evaluaciones fallidas: {len(fallos)}")
    print("\n  Bolsa media del horizonte (con el techo de escasez) y techo mediano de los compradores (COP/kWh):")
    with open(sal / "m14_bolsa_techo.csv", "w", newline="", encoding="utf-8") as fh:
        fh.write("caso,f_bolsa,bolsa_media,techo_mediano\n")
        for c, v, bm, tm in bol:
            fh.write(f"{c},{v!r},{bm!r},{tm!r}\n")
            print(f"    {c:<5} f_bolsa {v:>4g}: {bm:8.2f} frente a {tm:8.2f}")
    import pandas as _pd
    import scipy as _sp
    with open(sal / "procedencia.txt", "w", encoding="utf-8", newline="\n") as fh:
        fh.write("m14_factores_extremos: las otras cinco entradas del GSA fuera de su caja (C-7)\n")
        fh.write(f"git rev-parse HEAD: {_git('rev-parse', 'HEAD')}\n")
        fh.write("cambios sin commit en los guiones:\n"
                 + (_git("status", "--porcelain", "--", *GUIONES) or "(ninguno)") + "\n")
        for g in GUIONES:
            d = (RAIZ / g).read_bytes()
            fh.write(f"  {g} {len(d)} {hashlib.sha256(d).hexdigest()}\n")
        fh.write(f"referencia del control: {ref_p.as_posix()} "
                 f"{hashlib.sha256(ref_p.read_bytes()).hexdigest()}\n")
        fh.write(f"python {platform.python_version()}, numpy {np.__version__}, scipy {_sp.__version__}, "
                 f"pandas {_pd.__version__}\n")
        fh.write(f"host {platform.node()}; procesos {args.procesos}; evaluaciones {len(trabajos)}; "
                 f"fallidas {len(fallos)}; cambios de signo {len(cambios)}; control "
                 + ("ROJO" if rojo else "al peso") + "\n")
    if rojo:
        print("M14: CONTROL EN ROJO; ninguna cifra vale")
        return 1
    print("M14 TERMINADA: control al peso" + (f"; {len(fallos)} fallidas" if fallos else ""))
    return 3 if fallos else 0


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(main())
