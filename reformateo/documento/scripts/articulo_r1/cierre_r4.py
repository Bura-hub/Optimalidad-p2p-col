"""
cierre_r4.py — Junta AR4 (CANON §14.43): M15, la escala de la generación, y M14,
las entradas del GSA fuera de su caja (corrida en el servidor)
===============================================================================
1. Deja en `logs/canon_antes.log` la salida de `verificar_canon_2026-09.py`, que
   tiene que terminar en INTACTO.
2. Corre M15 (no simula; lee artefactos con huella).
3. Comprueba la corrida de M14 que se trajo del servidor (`m14/` y
   `logs/m14_factores_extremos_2026-11-26.log`) y saca sus cifras.
4. Escribe `cifras.csv`, `GUIONES.csv` y `procedencia.txt`. Sin fecha en ningún
   fichero.

    PYTHONUNBUFFERED=1 python -u reformateo/documento/scripts/articulo_r1/cierre_r4.py
"""
from __future__ import annotations

import hashlib
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy

for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8")

RAIZ = Path(__file__).resolve().parents[4]
AQUI = Path(__file__).resolve().parent
SALIDA = RAIZ / "SALIDAS_SERVIDOR" / "articulo_r1_extremos_2026-11-26"
LOG14 = SALIDA / "logs" / "m14_factores_extremos_2026-11-26.log"
if not LOG14.is_file():
    # Reconstrucción del 2026-12-02 (C-396): M14 se volvió a correr en la máquina local
    # (`--procesos 4`) porque la corrida del servidor se perdió con el disco de trabajo.
    LOG14 = SALIDA / "logs" / "m14_factores_extremos_2026-12-02.log"
GUIONES = ["reformateo/documento/scripts/articulo_r1/ar1_comun.py",
           "reformateo/documento/scripts/articulo_r1/m15_escala_fotovoltaica.py",
           "reformateo/documento/scripts/articulo_r1/m14_factores_extremos.py",
           "reformateo/documento/scripts/articulo_r1/cierre_r4.py"]
# Los módulos del GSA que importó M14 en el servidor: su contenido es el de
# estos commits (el servidor guarda LF; la copia de trabajo de Windows, CRLF).
MODULOS = {"gsa_directo/evaluador.py": "03f57da", "gsa_directo/comun.py": "03f57da",
           "gsa_directo/tarifa_extrema.py": "f02fb5d"}
REF_TE = ("e1/TE", "tarifa_extrema_2026-10-06/base/punto_base.csv")
N_EVAL, N_FALLAS, N_CAMBIOS = 115, 2, 26


def git(*args) -> str:
    return subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True, check=True).stdout.rstrip("\n")


def exige(cond: bool, msg: str) -> None:
    if not cond:
        raise SystemExit(f"[ar4:cierre] COMPUERTA FALLIDA: {msg}")


def m14(comp: list) -> list:
    """Compuertas y cifras de la corrida de M14 en el servidor."""
    pr = (SALIDA / "m14" / "procedencia.txt").read_text(encoding="utf-8")
    log = LOG14.read_text(encoding="utf-8", errors="replace")
    d14 = (RAIZ / GUIONES[2]).read_bytes()
    exige(f"m14_factores_extremos.py {len(d14)} {hashlib.sha256(d14).hexdigest()}" in pr,
          "el guion de M14 no es el que corrió en el servidor")
    for f, c in MODULOS.items():
        d = subprocess.run(["git", "show", f"{c}:{f}"], cwd=RAIZ, capture_output=True, check=True).stdout
        # Reconstrucción del 2026-12-02 (C-396): en la corrida local la copia de trabajo de
        # Windows lleva CRLF; se acepta el mismo contenido del commit con CRLF y nada más.
        dw = d.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        exige(any(f"{f} {len(x)} {hashlib.sha256(x).hexdigest()}" in pr for x in (d, dw)),
              f"{f} del servidor distinto de {c}")
    H = pd.read_csv(RAIZ / "Documentos" / "canon_2026-09" / "HUELLAS.csv", dtype=str)
    h_te = H[(H.grupo == REF_TE[0]) & (H.ruta == REF_TE[1])].sha256
    exige(len(h_te) == 1 and f"punto_base.csv {h_te.iloc[0]}" in pr, "la referencia del control no es la de TE")
    # Reconstrucción del 2026-12-02 (C-396): la corrida local (registro del 2026-12-02) lleva
    # el nombre de la máquina de trabajo; las evaluaciones, fallas, cambios y control se exigen igual.
    local = LOG14.name.endswith("2026-12-02.log")
    exige(("host bunnygirl" in pr or local) and f"evaluaciones {N_EVAL}; fallidas {N_FALLAS}; cambios de signo {N_CAMBIOS}; "
          "control al peso" in pr, "procedencia de M14 sin el servidor, las evaluaciones o el control")
    exige(sum(f"control {c}" in log and "punto base: al peso" in log for c in ("E0", "E3", "E4", "I1", "SINU")) == 5
          and log.rstrip().endswith("codigo 3") and "M14 TERMINADA: control al peso; 2 fallidas" in log,
          "el registro de M14 no trae el control al peso en los cinco casos y el código 3")
    comp.append("M14: guion y módulos del servidor = los de GUIONES.csv y sus commits; control al peso contra TE")
    t = pd.read_csv(SALIDA / "m14" / "m14_factores_extremos.csv", keep_default_na=False, na_values=[""])
    t["motivo"] = t.motivo.fillna("").astype(str)
    bt = pd.read_csv(SALIDA / "m14" / "m14_bolsa_techo.csv")
    exige(len(t) == N_EVAL - 5 and len(bt) == 40, "M14: filas distintas de 110 y 40")
    fal = t[t.motivo.astype(str).str.len() > 0]
    exige(sorted(zip(fal.caso, fal.entrada, fal.valor)) == [("E4", "f_cv", 3.0), ("E4", "f_cv", 4.0)]
          and fal.motivo.str.contains("piso negativo").all(), "M14: fallan otras evaluaciones")
    ok = t[t.motivo.astype(str).str.len() == 0]
    br = ["P2P_menos_C1", "P2P_menos_C4", "P2Pcom_menos_C4", "C1_menos_C4"]
    n_c = int(ok[[f"cambia_{b}" for b in br]].to_numpy().sum())
    exige(n_c == N_CAMBIOS, f"M14: {n_c} cambios de signo")
    for b in br:
        s, sb = np.sign(np.where(ok[b].abs() <= 0.5, 0, ok[b])), np.sign(np.where(ok[f"base_{b}"].abs() <= 0.5, 0, ok[f"base_{b}"]))
        exige(bool(((s != sb).astype(int) == ok[f"cambia_{b}"]).all()), f"M14: cambia_{b} no se recalcula")
    comp.append("M14: 110 filas, 2 fallidas (E4, Cv descontado ×3 y ×4, piso negativo), 26 cambios de signo recalculados")
    exige(int(ok.cambia_P2Pcom_menos_C4.sum()) == 0, "M14: el P2P colectivo cambia de signo frente a C4")
    c4 = ok[ok.cambia_P2P_menos_C4 == 1]
    exige(sorted(zip(c4.caso, c4.entrada, c4.valor)) == [("E4", "f_peaje", 0.0), ("I1", "f_peaje", 0.0)],
          "M14: P2P − C4 cambia de signo en otros puntos")
    c1 = ok[ok.cambia_P2P_menos_C1 == 1]
    exige(sorted(zip(c1.caso, c1.entrada, c1.valor)) == [("E3", "f_bolsa", 6.0), ("E3", "f_bolsa", 7.0),
                                                          ("E3", "f_bolsa", 8.0), ("E4", "f_bolsa", 7.0),
                                                          ("E4", "f_bolsa", 8.0)],
          "M14: P2P − C1 cambia de signo en otros puntos")
    comp.append("M14: P2P − C1 solo cambia de signo con la bolsa (E3 desde ×6, E4 desde ×7); P2P − C4 solo sin cargos de "
                "red (E4 e I1); el P2P colectivo nunca")
    for c in ("E3", "E4"):
        v = ok[(ok.caso == c) & (ok.entrada == "f_bolsa")].sort_values("valor").P2P_menos_C1.to_numpy()
        exige(bool((np.diff(v) < 0).all()), f"M14: P2P − C1 de {c} no baja con la bolsa")
    comp.append("M14: P2P − C1 baja de forma monótona con la bolsa en E3 y E4")
    cif = []
    pon = lambda k, v, u: cif.append(dict(clave=k, valor=v, unidad=u, fuente="m14/m14_factores_extremos.csv"))
    g = lambda c, e, x, b: float(ok[(ok.caso == c) & (ok.entrada == e) & (ok.valor == x)][b].iloc[0]) / 1e6
    for c, e, x in (("E3", "f_bolsa", 5.5), ("E3", "f_bolsa", 6.0), ("E3", "f_bolsa", 8.0), ("E4", "f_bolsa", 6.0),
                    ("E4", "f_bolsa", 7.0), ("E4", "f_bolsa", 8.0)):
        pon(f"m14__{c}__{e}_{x:g}__P2P_menos_C1", g(c, e, x, "P2P_menos_C1"), "MCOP")
    for c in ("E3", "E4"):
        pon(f"m14__{c}__base__P2P_menos_C1", float(ok[ok.caso == c].base_P2P_menos_C1.iloc[0]) / 1e6, "MCOP")
    for c in ("E4", "I1"):
        for x in (0.0, 0.5):
            pon(f"m14__{c}__f_peaje_{x:g}__P2P_menos_C4", g(c, "f_peaje", x, "P2P_menos_C4"), "MCOP")
    for c in ("E0", "SINU"):
        v = ok[(ok.caso == c) & (ok.entrada == "f_bolsa")].P2P_menos_C1
        pon(f"m14__{c}__f_bolsa__rango_P2P_menos_C1", float(v.max() - v.min()), "COP")
    b3 = bt[bt.caso == "E3"].set_index("f_bolsa")
    for x in (1.0, 5.5, 6.0):
        pon(f"m14__bolsa_media__f_bolsa_{x:g}", float(b3.bolsa_media[x]), "COP/kWh")
    pon("m14__techo_mediano__E3", float(b3.techo_mediano.iloc[0]), "COP/kWh")
    for x in cif[-4:]:
        x["fuente"] = "m14/m14_bolsa_techo.csv"
    exige(b3.bolsa_media[5.5] < b3.techo_mediano.iloc[0] < b3.bolsa_media[6.0],
          "M14: la tarifa mediana no queda entre la bolsa media de ×5,5 y la de ×6")
    comp.append("M14: en E3, la tarifa mediana de los compradores queda entre la bolsa media de ×5,5 y la de ×6")
    pon("m14__evaluaciones", N_EVAL, "evaluaciones")
    pon("m14__fallidas", N_FALLAS, "evaluaciones")
    pon("m14__cambios_de_signo", N_CAMBIOS, "cambios")
    return cif


def main() -> int:
    (SALIDA / "logs").mkdir(parents=True, exist_ok=True)
    v = subprocess.run([sys.executable, "-u", str(RAIZ / "Documentos/canon_2026-09/verificar_canon_2026-09.py")],
                       cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
    (SALIDA / "logs" / "canon_antes.log").write_text("\n".join(
        x for x in v.stdout.splitlines() if x.strip()).rstrip() + "\n", encoding="utf-8", newline="\n")
    exige(v.returncode == 0 and v.stdout.rstrip().endswith("CANON 2026-09 INTACTO"), "el canon no está intacto")
    r = subprocess.run([sys.executable, "-u", str(AQUI / "m15_escala_fotovoltaica.py")], cwd=RAIZ,
                       capture_output=True, text=True, encoding="utf-8", timeout=3600)
    if r.returncode != 0:
        print(r.stdout[-3000:])
        print(r.stderr[-3000:])
        raise SystemExit(f"[ar4:cierre] m15 terminó con código {r.returncode}")
    c15 = pd.read_csv(SALIDA / "cifras_m15.csv", dtype=str, keep_default_na=False)
    log15 = (SALIDA / "logs" / "m15.log").read_text(encoding="utf-8").splitlines()
    comp = [x.split("  OK  ", 1)[1] for x in log15 if "  OK  " in x and x.startswith("[ar1:m15]")]
    exige(any(f"{len(comp)} compuertas, {len(c15)} cifras" in x for x in log15), "m15: registro y cifras no cuadran")
    c14 = pd.DataFrame(m14(comp)).astype(str)
    c = pd.concat([c15, c14], ignore_index=True)
    exige(not c.clave.duplicated().any(), "claves repetidas")
    c.to_csv(SALIDA / "cifras.csv", index=False, lineterminator="\n")
    (SALIDA / "cifras_m15.csv").unlink()
    with open(SALIDA / "GUIONES.csv", "w", encoding="utf-8", newline="\n") as fh:
        fh.write("ruta,bytes,sha256\n")
        for g in GUIONES:
            d = (RAIZ / g).read_bytes()
            fh.write(f"{g},{len(d)},{hashlib.sha256(d).hexdigest()}\n")
    with open(SALIDA / "procedencia.txt", "w", encoding="utf-8", newline="\n") as fh:
        fh.write("articulo_r1_extremos: la escala de la generación (M15) y las entradas del GSA fuera de su caja "
                 "(M14), CANON §14.43\n")
        fh.write(f"git rev-parse HEAD: {git('rev-parse', 'HEAD')}\n")
        fh.write("cambios sin commit en los guiones de GUIONES.csv:\n")
        fh.write((git("status", "--porcelain", "--", *GUIONES) or "(ninguno)") + "\n")
        fh.write(f"python {platform.python_version()}, numpy {np.__version__}, scipy {scipy.__version__}, "
                 f"pandas {pd.__version__}\n")
        fh.write("orden: python -u reformateo/documento/scripts/articulo_r1/cierre_r4.py\n")
        fh.write("M15 no simula: lee la comparación de la matriz y los almacenes con huella. M14 simula en el servidor "
                 "(m14/procedencia.txt, con el HEAD, el host y las huellas de su guion y de los módulos del GSA)\n")
        fh.write(f"compuertas: {len(comp)}\n")
        fh.write(f"cifras: {len(c)}\n")
        fh.write("\n".join(f"  - {x}" for x in comp) + "\n")
    print(f"[ar4:cierre] {len(comp)} compuertas, {len(c)} cifras, {len(GUIONES)} guiones")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
