"""
tendencia_bolsa.py — La tendencia de largo plazo de la bolsa (2019-2024) leida
en las muestras ya guardadas del GSA directo (actividad 4.1; propuesta, V:
«proyecciones de largo plazo con tendencias historicas»). Encargo D del
escalado, 20-dic-2026 (decision del autor: «Leer la tendencia de 2019-2024»).

NO SIMULA NADA. Dos pasos:

1. La tendencia. Las medias anuales de la bolsa de XM de los anos que hay en
   `data/` (2019, 2021, 2023 y 2024; 2020 y 2022 no estan descargados) se
   calculan de las series horarias `data/precios_bolsa_xm_audit_<ano>.csv`
   y se pasan al factor del GSA con la base del diseno (§13.2 y el apartado 4
   del diseno del GSA): la media de la bolsa del horizonte (6 144 h desde el
   2025-04-04) con el techo PES aplicado, 181,33 (COP/kWh), la misma que fijo
   el soporte [0,75; 4]. Se ajusta una recta por minimos cuadrados (media
   frente a ano) con su error tipico, su intervalo al 95 % (t con n - 2
   grados) y la banda de confianza de la recta en 2019, 2024, 2025 y 2026.
   Variante declarada: con el horizonte de 2025 como quinto punto (media
   cruda de 2025-04-04 a 2025-12-15, no un ano calendario).

2. La lectura en la caja. Tramos de `f_bolsa` fijados ANTES de leer las
   brechas:
     T_periodo   [max(0,75; y(2019)); y(2024)]  lo que recorre la recta
                 ajustada en el periodo observado, dentro de la caja;
     T_proyecta  [y(2024); 4,0]                 la recta mas alla de 2024
                 (en 2025 ya sale de la caja por arriba: el borde alto de
                 la caja es lo mas cerca que llegan las muestras);
     T_banda2025 [0,75; 4,0]                    la banda al 95 % de la recta
                 en 2025, recortada a la caja (cubre la caja entera): es
                 la caja completa y reproduce §13.3 y §13.11 (control).
   En cada caso del Sobol y cada tramo, sobre las filas A y B (2 x n,
   como §13.2), la fraccion de filas cuya brecha tiene signo distinto del
   punto base, con su intervalo de Wilson al 95 %, y el minimo de la
   brecha, para P2P - C1, P2P - C2 (PPA), P2P - C3, P2P - C4 y P2P - C5.
   Las brechas salen de los niveles guardados en las muestras del GSA con
   H1 (grupos gsa3/, las unicas con C2ppa), con cada fila en su `idx`.

Control: en T_banda2025 la fraccion de P2P - C5 y de P2P - C3 reproduce al
bit la P(inversion) de §13.3 (`inversion_<caso>.csv`) y de §13.11.

    timeout 600 .venv/Scripts/python.exe -u reformateo/documento/scripts/prometido_2026-12-20/tendencia_bolsa.py

Salida: SALIDAS_LOCAL/prometido_2026-12-20/tendencia_bolsa/ (medias_anuales.csv,
tendencia.csv, tramos.csv, inversion_tramos.csv, procedencia.txt, tendencia.log).
"""
from __future__ import annotations

import argparse
import warnings
import hashlib
import json
import math
import platform
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
sys.path.insert(0, str(RAIZ))
from gsa_directo import analizar, comun  # noqa: E402

GSA3_RAIZ = RAIZ / "SALIDAS_SERVIDOR" / "entrega_gsa_directo_h1_2026-10-04"
GSA3 = GSA3_RAIZ / "SALIDAS_SERVIDOR" / "gsa_directo_h1_2026-10-04"
GSA = (RAIZ / "SALIDAS_SERVIDOR" / "entrega_gsa_directo_completo_2026-09-27"
       / "SALIDAS_SERVIDOR" / "gsa_directo")
OUT_DEF = RAIZ / "SALIDAS_LOCAL" / "prometido_2026-12-20" / "tendencia_bolsa"
ANOS = (2019, 2021, 2023, 2024)
T0, T_FIN, T_H = "2025-04-04", "2025-12-16", 6144
CASOS = list(comun.CASOS_SOBOL)
B = comun.B
BRECHAS = {"P2P_menos_C1": ("P2P", "C1"), "P2P_menos_C2ppa": ("P2P", "C2ppa"),
           "P2P_menos_C3": ("P2P", "C3"), "P2P_menos_C4": ("P2P", "C4"),
           "P2P_menos_C5": ("P2P", "C5")}
SOPORTE = tuple(comun.SOPORTES[comun.NOMBRES.index("f_bolsa")])
Z95 = 1.959963984540054
LOG: list[str] = []


warnings.filterwarnings("ignore", category=pd.errors.PerformanceWarning)


class MedicionError(RuntimeError):
    pass


def exige(c, m):
    if not c:
        raise MedicionError(m)


def say(t=""):
    print(t, flush=True)
    LOG.append(t)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def wilson(x: int, n: int) -> tuple:
    exige(n > 0, "Wilson con n = 0")
    p = x / n
    den = 1.0 + Z95 * Z95 / n
    c = (p + Z95 * Z95 / (2 * n)) / den
    m = Z95 * math.sqrt(p * (1 - p) / n + Z95 * Z95 / (4 * n * n)) / den
    return max(0.0, c - m), min(1.0, c + m)


def base_horizonte() -> tuple:
    """(media cruda, media con techo PES) de la bolsa del horizonte, con las
    funciones del evaluador del GSA (`get_pi_bolsa` y `aplica_bolsa`)."""
    import data.xm_prices as xmp
    from gsa_directo.evaluador import aplica_bolsa, _silencio
    with _silencio(True):
        b = np.asarray(xmp.get_pi_bolsa(T_H, t_start=T0, t_end=T_FIN, csv_path=None,
                                        scenario="2025_normal", apply_ceiling=False,
                                        dt=1.0), dtype=float)
    exige(b.size == T_H and np.isfinite(b).all(), "bolsa del horizonte")
    exige((xmp.ULTIMA_FUENTE or "").endswith("precios_bolsa_xm_api.csv"),
          f"fuente de la bolsa {xmp.ULTIMA_FUENTE!r}")
    return float(b.mean()), float(aplica_bolsa(b, 1.0, T0).mean())


def recta(x, y) -> dict:
    x, y = np.asarray(x, float), np.asarray(y, float)
    n = x.size
    r = stats.linregress(x, y)
    yh = r.intercept + r.slope * x
    s = math.sqrt(float(((y - yh) ** 2).sum()) / (n - 2))
    t = float(stats.t.ppf(0.975, n - 2))
    sxx = float(((x - x.mean()) ** 2).sum())
    d = dict(n=n, pendiente=r.slope, ee_pendiente=r.stderr,
             pendiente_inf=r.slope - t * r.stderr, pendiente_sup=r.slope + t * r.stderr,
             p_valor=r.pvalue, r2=r.rvalue ** 2, s_residual=s, t975=t,
             ordenada=r.intercept)
    for Y in (2019, 2024, 2025, 2026):
        f = r.intercept + r.slope * Y
        se = s * math.sqrt(1 / n + (Y - x.mean()) ** 2 / sxx)
        d[f"y{Y}"], d[f"y{Y}_inf"], d[f"y{Y}_sup"] = f, f - t * se, f + t * se
    return d


def lee(caso):
    n = comun.n_base_de(caso)
    tag = f"muestras_{caso}_n{n}_s{comun.SEMILLA}"
    csv, mj = GSA3 / caso / f"{tag}.csv", GSA3 / caso / f"{tag}.meta.json"
    meta = json.loads(mj.read_text(encoding="utf-8"))
    exige(int(meta["n_base"]) == n and int(meta["M"]) == B * n, f"{caso}: meta")
    X, Y, validas, presentes, _ = analizar.lee_corrida(csv, meta)
    exige(bool(presentes.all() and validas.all()), f"{caso}: filas no validas")
    return n, meta, X, Y, csv, mj


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--out-dir", type=Path, default=OUT_DEF)
    a = ap.parse_args()
    t0 = datetime.now()
    say(f"TENDENCIA DE LA BOLSA · {t0:%Y-%m-%d %H:%M:%S} · python "
        f"{platform.python_version()} · numpy {np.__version__} · pandas {pd.__version__}")
    leidos = []

    # 1. medias anuales y tendencia
    cruda25, base = base_horizonte()
    say(f"  horizonte 2025 ({T_H} h desde {T0}): media cruda {cruda25:.4f}, con techo "
        f"PES {base:.4f} COP/kWh (la base del factor, §13.2)")
    exige(abs(base - 181.33) < 0.01, f"base {base} no es la 181,33 del diseno")
    med = []
    for y in ANOS:
        p = RAIZ / "data" / f"precios_bolsa_xm_audit_{y}.csv"
        d = pd.read_csv(p, encoding="utf-8-sig")
        v = pd.to_numeric(d["Precio_COP_kWh"], errors="raise").to_numpy(float)
        horas = 8784 if y % 4 == 0 else 8760
        exige(v.size == horas and np.isfinite(v).all(), f"{y}: {v.size} horas")
        med.append(dict(ano=y, horas=v.size, media=float(v.mean()),
                        factor=float(v.mean()) / base))
        leidos.append(f"{p.relative_to(RAIZ).as_posix()} sha256 {sha256(p)}")
    dm = pd.DataFrame(med)
    say(dm.to_string(index=False))
    t4 = recta(dm["ano"], dm["media"])
    t5 = recta(list(dm["ano"]) + [2025], list(dm["media"]) + [cruda25])
    for etq, t in (("2019-2024 (4 anos)", t4), ("con el horizonte de 2025 (5 puntos)", t5)):
        say(f"  recta {etq}: pendiente {t['pendiente']:.2f} COP/kWh por ano "
            f"(ee {t['ee_pendiente']:.2f}; IC95 [{t['pendiente_inf']:.2f}; "
            f"{t['pendiente_sup']:.2f}]; p = {t['p_valor']:.4f}; R2 {t['r2']:.4f}); "
            f"2025: {t['y2025']:.1f} [{t['y2025_inf']:.1f}; {t['y2025_sup']:.1f}] COP/kWh "
            f"= factor {t['y2025'] / base:.3f} [{t['y2025_inf'] / base:.3f}; "
            f"{t['y2025_sup'] / base:.3f}]")
    tend = pd.DataFrame([dict(variante="2019-2024", **t4), dict(variante="con_2025", **t5)])

    lo, hi = SOPORTE
    f19, f24 = t4["y2019"] / base, t4["y2024"] / base
    b25 = (max(lo, t4["y2025_inf"] / base), min(hi, t4["y2025_sup"] / base))
    exige(lo <= f24 <= hi, f"y(2024) = {f24} fuera de la caja")
    tramos = {"T_periodo": (max(lo, f19), f24), "T_proyecta": (f24, hi),
              "T_banda2025": b25}
    exige(b25 == (lo, hi), f"la banda de 2025 no cubre la caja: {b25}")
    for k, (u, v) in tramos.items():
        say(f"  tramo {k}: f_bolsa en [{u:.4f}; {v:.4f}]")

    # 2. lectura en la caja
    filas = []
    for caso in CASOS:
        n, meta, X, Y, csv, mj = lee(caso)
        for p in (csv, mj, GSA3 / caso / f"inversion_{caso}.csv"):
            leidos.append(f"{p.relative_to(RAIZ).as_posix()} sha256 {sha256(p)[:16]}...")
        ab = np.flatnonzero(analizar.filas_ab(n, B))
        exige(ab.size == 2 * n, f"{caso}: filas A y B")
        fb = X[ab, comun.NOMBRES.index("f_bolsa")]
        base_c = meta["punto_base"]
        for s, (m1, m2) in BRECHAS.items():
            y = (Y[m1] - Y[m2])[ab]
            exige(np.isfinite(y).all(), f"{caso} {s}: no finita")
            bs = float(base_c[m1]) - float(base_c[m2])
            exige(bs != 0.0, f"{caso} {s}: base nula")
            for k, (u, v) in tramos.items():
                sel = (fb >= u) & (fb <= v)
                nn = int(sel.sum())
                inv = int((np.sign(y[sel]) != np.sign(bs)).sum())
                wl, wh = wilson(inv, nn)
                filas.append(dict(caso=caso, n_base=n, brecha=s, tramo=k, f_inf=u, f_sup=v,
                                  filas=nn, invertidas=inv, p_inversion=inv / nn,
                                  wilson_inf=wl, wilson_sup=wh, base_COP=bs,
                                  minimo_COP=float(y[sel].min()),
                                  mediana_COP=float(np.median(y[sel]))))
        # control: en la caja entera, P2P - C5 al bit con §13.3 (gsa3 y gsa)
        r5 = [f for f in filas if f["caso"] == caso and f["brecha"] == "P2P_menos_C5"
              and f["tramo"] == "T_banda2025"][0]
        for d_ in (GSA3, GSA):
            iv = pd.read_csv(d_ / caso / f"inversion_{caso}.csv").set_index("salida")
            exige(float(iv.loc["P2P_menos_C5", "p_inversion"]) == r5["p_inversion"],
                  f"{caso}: P2P - C5 no reproduce §13.3 en {d_.name}")
            # el minimo del CSV pasa por texto: a 1e-9 relativa (bloque 9)
            m_ = float(iv.loc["P2P_menos_C5", "minimo"])
            exige(abs(m_ - r5["minimo_COP"]) <= 1e-9 * max(1.0, abs(m_)),
                  f"{caso}: minimo de P2P - C5 {r5['minimo_COP']!r} != {m_!r} ({d_.name})")
        say(f"  {caso:>4} n={n:>4}: control P2P-C5 en la caja entera al bit con §13.3")
    di = pd.DataFrame(filas)
    # control: P2P - C3 en la caja entera, el de §13.11
    C3_1311 = {"E4": 0.2241, "E5": 0.1963, "I1": 0.0518, "N1": 0.0195}
    for caso in CASOS:
        p = float(di[(di.caso == caso) & (di.brecha == "P2P_menos_C3")
                     & (di.tramo == "T_banda2025")].p_inversion.iloc[0])
        exige(abs(p - C3_1311.get(caso, 0.0)) < 5e-5, f"{caso}: P2P - C3 {p} no es §13.11")
    say("  control P2P-C3 en la caja entera: los doce casos como §13.11")

    say("\nP(inversion) por tramo (%, filas A y B del tramo):")
    piv = di.pivot_table(index=["caso", "tramo"], columns="brecha", values="p_inversion")
    piv = piv.reindex(pd.MultiIndex.from_product([CASOS, list(tramos)]))
    say((100 * piv[list(BRECHAS)]).round(2).to_string())
    say("\nFilas por tramo: " + ", ".join(
        f"{c} {int(di[(di.caso == c) & (di.tramo == 'T_proyecta')].filas.iloc[0])}"
        for c in CASOS) + " (T_proyecta)")

    out = a.out_dir
    out.mkdir(parents=True, exist_ok=True)
    dm.to_csv(out / "medias_anuales.csv", index=False, lineterminator="\n")
    tend.to_csv(out / "tendencia.csv", index=False, lineterminator="\n")
    pd.DataFrame([dict(tramo=k, f_inf=u, f_sup=v) for k, (u, v) in tramos.items()]
                 + [dict(tramo="base_COP_kWh", f_inf=base, f_sup=cruda25)]) \
        .to_csv(out / "tramos.csv", index=False, lineterminator="\n")
    di.to_csv(out / "inversion_tramos.csv", index=False, lineterminator="\n")
    say(f"\nTERMINADO en {(datetime.now() - t0).total_seconds():.1f} s")
    (out / "procedencia.txt").write_text(
        "Tendencia de la bolsa 2019-2024 leida en la caja del GSA (encargo D, 2026-12-20)\n"
        f"guion: {Path(__file__).relative_to(RAIZ).as_posix()} sha256 {sha256(Path(__file__))}\n"
        f"python {platform.python_version()}; numpy {np.__version__}; pandas {pd.__version__}\n"
        "leidos:\n  " + "\n  ".join(leidos) + "\n", encoding="utf-8")
    (out / "tendencia.log").write_text("\n".join(LOG) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except MedicionError as e:
        say(f"DETENIDO: {e}")
        sys.exit(2)
