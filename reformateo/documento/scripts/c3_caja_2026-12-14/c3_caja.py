"""
c3_caja.py — C3 (vender todo a la bolsa) dentro de la caja del GSA directo
(actividad 4.1). Encargo P11 de la revisión de la tesis (14-dic-2026), diseño
de `revision_2026-12-14/tratamientos/s5_diseno.md` §1.

El GSA guarda C3 como nivel en cada evaluación, pero `comun.BRECHAS` no tiene
ninguna brecha con C3: hasta hoy no había P(inversión) de P2P − C3 ni se
había medido el orden de C3 entre los regulados. Este guion las deriva de los
niveles ya guardados. No simula.

Regla de la P(inversión), la de §13.2 y §13.3 del CANON y la de
`gsa_directo/analizar.py::analiza` (l. 183-204): fracción de las filas A y B
de los bloques válidos (2 × n filas) cuyo signo es distinto del de la brecha
en el punto base, con el intervalo al 95 % por 1 000 remuestreos (semilla 42,
el mismo arreglo de remuestreo para todas las brechas). Antes de medir,
reproduce al bit la P(inversión) ya registrada de P2P − C5 (§13.3) y se
detiene si no coincide.

Lectura: `gsa_directo.analizar.lee_corrida`, que pone cada fila en su `idx`.
Las filas de `muestras_*.csv` NO están en el orden de `idx` (se escriben según
termina cada evaluación): nunca se toman por posición.

Fuente: las muestras del GSA con H1 (`entrega_gsa_directo_h1_2026-10-04`,
grupos `gsa3/`), las únicas que traen C2 como PPA (`C2ppa`), necesario para el
orden de C3 entre C1, C2, C3 y C4. Se coteja al bit con las del 27-sep
(grupos `gsa/`) en P2P, C1, C3, C4 y C5.

Mide, en los doce casos del Sobol:
  - P(inversión) de P2P − C3, P2Pcom − C3, C3 − C1, C3 − C4, C3 − C5,
    C2ppa − C3 y H1 − C3 (2 × n filas A y B);
  - el signo de P2P − C3 en las 14 × n filas (150 528), como la nota P10;
  - el puesto de C3 entre C1, C2 (PPA), C3 y C4 (1 = el que más deja) en las
    filas A y B y en las 14 × n, y en el punto base.

  timeout 600 .venv/Scripts/python.exe -u reformateo/documento/scripts/c3_caja_2026-12-14/c3_caja.py

Salida: SALIDAS_LOCAL/c3_caja_2026-12-14/ (inversion_c3.csv, signo_c3.csv,
orden_c3.csv, cifras.csv, GUIONES.csv, procedencia.txt, logs/c3_caja.log).
"""
from __future__ import annotations

import argparse
import hashlib
import json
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
sys.path.insert(0, str(RAIZ))
from gsa_directo import analizar, comun  # noqa: E402

SAL = RAIZ / "SALIDAS_SERVIDOR"
GSA3_RAIZ = SAL / "entrega_gsa_directo_h1_2026-10-04"
GSA3 = GSA3_RAIZ / "SALIDAS_SERVIDOR" / "gsa_directo_h1_2026-10-04"
GSA_RAIZ = SAL / "entrega_gsa_directo_completo_2026-09-27"
GSA = GSA_RAIZ / "SALIDAS_SERVIDOR" / "gsa_directo"
HUELLAS = RAIZ / "Documentos" / "canon_2026-09" / "HUELLAS.csv"
OUT_DEF = RAIZ / "SALIDAS_LOCAL" / "c3_caja_2026-12-14"

CASOS = ["E0", "E2", "E4", "E1", "E3", "E5", "P1", "P2", "K1", "I1", "N1", "SINU"]
N = {"E0": 2048, "E2": 2048, "E4": 2048}
B = comun.B                      # 14
SEMILLA = comun.SEMILLA          # 42
REMUESTREOS = analizar.REMUESTREOS   # 1 000
# Brecha -> (minuendo, sustraendo), todas derivadas de niveles guardados.
BRECHAS_C3 = {
    "P2P_menos_C3": ("P2P", "C3"),
    "P2Pcom_menos_C3": ("P2Pcom", "C3"),
    "C3_menos_C1": ("C3", "C1"),
    "C3_menos_C4": ("C3", "C4"),
    "C3_menos_C5": ("C3", "C5"),
    "C2ppa_menos_C3": ("C2ppa", "C3"),
    "H1_menos_C3": ("H1", "C3"),
}
REGULADOS = ("C1", "C2ppa", "C3", "C4")   # el C2 de la tesis es el PPA
COMUNES_GSA = ("P2P", "C1", "C3", "C4", "C5", "f_bolsa")


class MedicionError(RuntimeError):
    pass


def exige(c, m):
    if not c:
        raise MedicionError(m)


LOG: list[str] = []
LEIDOS: list[str] = []
COMPUERTAS: list[str] = []
CIFRAS: list[dict] = []


def say(t=""):
    print(t, flush=True)
    LOG.append(t)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


_H = pd.read_csv(HUELLAS)


def huella(p: Path, raiz: Path, prefijo: str) -> None:
    rel = p.relative_to(raiz).as_posix()
    f = _H[(_H["ruta"] == rel) & _H["grupo"].str.startswith(prefijo)]
    exige(len(f) == 1, f"{rel}: {len(f)} huellas {prefijo} en HUELLAS.csv")
    h = sha256(p)
    exige(h == f["sha256"].iloc[0], f"{rel}: sha256 distinta de HUELLAS.csv")
    LEIDOS.append(f"{p.relative_to(RAIZ).as_posix()} (grupo {f['grupo'].iloc[0]}; "
                  f"sha256 {h[:16]}...)")


def compuerta(t):
    COMPUERTAS.append(t)
    say(f"  [compuerta] {t}")


def cifra(clave, valor, unidad):
    exige(np.isfinite(valor), f"cifra no finita: {clave}")
    CIFRAS.append(dict(clave=clave, valor=repr(float(valor)), unidad=unidad))


def lee(caso: str, gdir: Path, raiz: Path, prefijo: str):
    n = N.get(caso, 512)
    tag = f"muestras_{caso}_n{n}_s{SEMILLA}"
    csv, mj = gdir / caso / f"{tag}.csv", gdir / caso / f"{tag}.meta.json"
    huella(csv, raiz, prefijo)
    huella(mj, raiz, prefijo)
    meta = json.loads(mj.read_text(encoding="utf-8"))
    exige(int(meta["n_base"]) == n and int(meta["M"]) == B * n and int(meta["B"]) == B,
          f"{caso}: meta n/M/B")
    if prefijo == "gsa3/":
        X, Y, validas, presentes, motivos = analizar.lee_corrida(csv, meta)
        exige(bool(presentes.all()) and bool(validas.all()),
              f"{caso}: {int((~validas).sum())} filas no validas")
        return n, meta, X, Y
    # La muestra del 27-sep no trae las salidas que `comun.SALIDAS` sumo
    # despues (P2Pcom, C2ppa, H1), y `lee_corrida` las exige: se lee con la
    # misma regla (cada fila en su idx, todas buenas) solo para el cotejo.
    df = pd.read_csv(csv, dtype={"motivo": str})
    df = df.sort_values("idx").reset_index(drop=True)
    exige(np.array_equal(df["idx"].to_numpy(), np.arange(B * n)), f"{caso} gsa/: idx")
    exige((df["motivo"].fillna("").str.strip() == "").all(), f"{caso} gsa/: fallidas")
    X = df[list(comun.NOMBRES)].to_numpy(dtype=float)
    Y = {c: df[c].to_numpy(dtype=float) for c in df.columns if c not in comun.NOMBRES}
    return n, meta, X, Y


def p_inversion(y_ab: np.ndarray, base: float, boot: np.ndarray) -> dict:
    """Las l. 191-204 de analizar.analiza, para una brecha."""
    signo = np.sign(base)
    inv = (np.sign(y_ab) != signo).astype(float)
    p_boot = inv[boot].mean(axis=1)
    return dict(base=base, signo_referencia=int(signo), referencia="punto base",
                p_inversion=float(inv.mean()),
                p_inf=float(np.percentile(p_boot, 2.5)),
                p_sup=float(np.percentile(p_boot, 97.5)),
                minimo=float(y_ab.min()), maximo=float(y_ab.max()),
                n_filas=int(y_ab.size))


def puesto(Y: dict, filas, nombre="C3") -> np.ndarray:
    """Puesto de `nombre` entre REGULADOS (1 = el que más deja). Falla si
    hay empate exacto con C3."""
    M = np.vstack([np.asarray(Y[m], dtype=float)[filas] for m in REGULADOS])
    i = REGULADOS.index(nombre)
    otros = np.delete(M, i, axis=0)
    exige(not (otros == M[i]).any(), f"empate exacto con {nombre}")
    return 1 + (otros > M[i]).sum(axis=0)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--out-dir", type=Path, default=OUT_DEF)
    a = ap.parse_args()
    out = a.out_dir
    t0 = datetime.now()
    say(f"C3 EN LA CAJA · {t0:%Y-%m-%d %H:%M:%S} · {platform.python_version()} · "
        f"numpy {np.__version__} · pandas {pd.__version__}")

    inv_filas, signo_filas, orden_filas = [], [], []
    tot14 = 0
    for caso in CASOS:
        n, meta, X, Y = lee(caso, GSA3, GSA3_RAIZ, "gsa3/")
        _, meta9, X9, Y9 = lee(caso, GSA, GSA_RAIZ, "gsa/")
        M = B * n
        tot14 += M
        # (0) lo comun con la muestra del 27-sep, al bit, alineado por idx
        exige(np.array_equal(X, X9), f"{caso}: entradas distintas de gsa/")
        for c in COMUNES_GSA:
            v = X[:, comun.NOMBRES.index(c)] if c in comun.NOMBRES else Y[c]
            v9 = X9[:, comun.NOMBRES.index(c)] if c in comun.NOMBRES else Y9[c]
            exige(np.array_equal(v, v9), f"{caso}: {c} distinto de gsa/")
        # filas A y B y el remuestreo, como analiza (todos los bloques validos)
        ab = analizar.filas_ab(n, B)
        idx_ab = np.flatnonzero(ab)
        exige(idx_ab.size == 2 * n, f"{caso}: {idx_ab.size} filas A y B")
        rng = np.random.default_rng(SEMILLA)
        boot = rng.integers(0, idx_ab.size, size=(REMUESTREOS, idx_ab.size))
        base = meta["punto_base"]

        # (1) compuerta: P2P - C5 reproduce al bit la P(inversion) registrada
        r5 = p_inversion(Y["P2P_menos_C5"][idx_ab], float(base["P2P_menos_C5"]), boot)
        for gdir, etq in ((GSA3, "gsa3"), (GSA, "gsa")):
            ip = gdir / caso / f"inversion_{caso}.csv"
            huella(ip, GSA3_RAIZ if etq == "gsa3" else GSA_RAIZ, etq + "/")
            f = pd.read_csv(ip).set_index("salida").loc["P2P_menos_C5"]
            for k in ("p_inversion", "p_inf", "p_sup", "minimo", "maximo"):
                exige(float(f[k]) == r5[k],
                      f"{caso} {etq}: P2P_menos_C5 {k} {r5[k]!r} != {float(f[k])!r}")
            # la base del CSV pasa por texto (puede perder el ultimo bit): a
            # 1e-9 relativa, como el bloque 9 del verificador
            exige(abs(float(f["base"]) - r5["base"]) <= 1e-9 * max(1.0, abs(r5["base"])),
                  f"{caso} {etq}: P2P_menos_C5 base {r5['base']!r} != {float(f['base'])!r}")
            exige(int(f["n_filas"]) == r5["n_filas"], f"{caso} {etq}: n_filas")
        # y la brecha guardada es P2P - C5 en las 14 x n filas
        d5 = Y["P2P"] - Y["C5"]
        exige(np.abs(d5 - Y["P2P_menos_C5"]).max() <= 1e-3, f"{caso}: P2P_menos_C5 != P2P - C5")

        # (2) las brechas con C3
        for s, (a_, b_) in BRECHAS_C3.items():
            y = Y[a_] - Y[b_]
            exige(np.isfinite(y).all(), f"{caso} {s}: no finita")
            bs = float(base[a_]) - float(base[b_])
            exige(bs != 0.0, f"{caso} {s}: base nula")
            r = p_inversion(y[idx_ab], bs, boot)
            inv_filas.append(dict(caso=caso, salida=s, **r))
            if s == "P2P_menos_C3":
                exige(not (y == 0).any(), f"{caso} {s}: filas nulas")
                i = int(np.argmin(y))
                signo_filas.append(dict(
                    caso=caso, filas=M, positivas=int((y > 0).sum()),
                    negativas=int((y < 0).sum()), minimo=float(y[i]), idx_minimo=i,
                    base=bs, negativas_ab=int((y[idx_ab] < 0).sum())))
                for k in ("p_inversion", "p_inf", "p_sup", "base"):
                    cifra(f"gsa__{caso}__P2P_C3__{k}", r[k], "fraccion" if k != "base" else "COP")

        # (3) el puesto de C3 entre C1, C2 (PPA), C3 y C4
        pb = puesto({m: np.array([float(base[m])]) for m in REGULADOS}, [0])[0]
        for etq, filas in (("AB", idx_ab), ("todas", np.arange(M))):
            p = puesto(Y, filas)
            orden_filas.append(dict(caso=caso, filas=etq, n=int(p.size), puesto_base=int(pb),
                                    **{f"puesto_{k}": int((p == k).sum()) for k in (1, 2, 3, 4)}))
        o = orden_filas[-2]
        say(f"  {caso:>4}  n={n:>4}  P2P-C5 al bit (gsa3 y gsa)  "
            f"P(inv) P2P-C3 {100 * inv_filas[-7]['p_inversion']:6.2f} %  "
            f"C3 puesto base {pb}; en A y B: 1o {o['puesto_1']}, ultimo {o['puesto_4']} de {o['n']}")

    exige(tot14 == 150528, f"{tot14} filas en total")
    compuerta("las 24 muestras y meta (gsa3/ y gsa/) y las 24 inversion_<caso>.csv con su sha256")
    compuerta("P2P, C1, C3, C4, C5 y las entradas de gsa3/ iguales al bit a las de gsa/, por idx")
    compuerta("P(inversion) de P2P - C5 (p, intervalo, minimo, maximo y n_filas) "
              "reproducida al bit (la base, a 1e-9 relativa) en los 12 casos, contra gsa3/ y gsa/ (CANON §13.3)")

    inv = pd.DataFrame(inv_filas)
    sig = pd.DataFrame(signo_filas)
    ordn = pd.DataFrame(orden_filas)
    out.mkdir(parents=True, exist_ok=True)
    (out / "logs").mkdir(exist_ok=True)
    inv.to_csv(out / "inversion_c3.csv", index=False, lineterminator="\n")
    sig.to_csv(out / "signo_c3.csv", index=False, lineterminator="\n")
    ordn.to_csv(out / "orden_c3.csv", index=False, lineterminator="\n")
    for _, f in ordn.iterrows():
        for k in (1, 2, 3, 4):
            cifra(f"c3c__{f['caso']}__puesto{k}__{f['filas']}", f[f"puesto_{k}"], "filas")
    for _, f in sig.iterrows():
        cifra(f"c3c__{f['caso']}__P2P_C3__negativas_14n", f["negativas"], "filas")
        cifra(f"c3c__{f['caso']}__P2P_C3__minimo_14n", f["minimo"], "COP")
    pd.DataFrame(CIFRAS).to_csv(out / "cifras.csv", index=False, lineterminator="\n")
    pd.DataFrame([dict(guion=Path(__file__).relative_to(RAIZ).as_posix(),
                       sha256=sha256(Path(__file__)))]) \
        .to_csv(out / "GUIONES.csv", index=False, lineterminator="\n")

    say("")
    say("P(inversion) de las brechas con C3 (%; 2 x n filas A y B):")
    piv = inv.pivot(index="caso", columns="salida", values="p_inversion").loc[CASOS]
    say((100 * piv[list(BRECHAS_C3)]).round(2).to_string())
    say("")
    say("P2P - C3 en las 14 x n filas:")
    say(sig.to_string(index=False))
    say("")
    say("Puesto de C3 entre C1, C2 (PPA), C3 y C4 (1 = el que mas deja):")
    say(ordn.to_string(index=False))
    say(f"\n150 528 filas; P2P - C3 negativa en {int(sig['negativas'].sum())}.")
    say(f"TERMINADO en {(datetime.now() - t0).total_seconds():.1f} s")
    (out / "procedencia.txt").write_text(
        "C3 en la caja (encargo P11, 2026-12-14)\n"
        f"guion: {Path(__file__).relative_to(RAIZ).as_posix()} sha256 {sha256(Path(__file__))}\n"
        f"python {platform.python_version()}; numpy {np.__version__}; pandas {pd.__version__}\n"
        "leidos:\n  " + "\n  ".join(LEIDOS) + "\ncompuertas:\n  " + "\n  ".join(COMPUERTAS)
        + f"\ncifras: {len(CIFRAS)}\n", encoding="utf-8")
    (out / "logs" / "c3_caja.log").write_text("\n".join(LOG) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except MedicionError as e:
        say(f"DETENIDO: {e}")
        sys.exit(2)
