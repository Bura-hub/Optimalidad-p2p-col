"""
mediciones_n8.py — Rehace la base de la medición N8 de CANON §14.39 (punto NOV,
4-nov-2026), perdida con el disco. Encargo P4 de la revisión de la tesis
(14-dic-2026), por la instrucción del autor «Todo lo que se perdió tiene que
volver a hacerse». Guion hermano de `mediciones_n.py` (K-11b); no lo modifica.

Actividad 3.3.

Definición recuperada de la función `e1_nov` del verificador de noviembre
(sesión bura-transient-whisper, l. 54981): `n8_emisiones.csv` con
`generacion_MWh`, `tCO2_inventario = generacion_MWh × 0,220` y
`tCO2_mdl_solar = generacion_MWh × 0,660` (constante `E1_NOV_FE`, con el
comentario «UPME, Res. 000085 de 2026: inventarios y MDL solar»).

Lo que se rehace aquí es solo la generación en MWh, por caso e institución, del
horizonte, desde el almacén con huella. **Las emisiones no se calculan**: la
fuente del factor (la Resolución UPME 000085 de 2026) no está en el
repositorio con huella ni en el canon, y el encargo prohíbe usar el factor sin
ella. Cuando el documento esté en el repositorio con huella, las emisiones son
`generacion_MWh` por el factor y no hace falta volver a leer el almacén.

No simula. Lee solo artefactos con huella única en HUELLAS.csv (sha256 exacto)
y, para la compuerta contra N2, `n2_semana_instituciones.csv` con la sha256 de
`HUELLAS_propuestas.csv` de K-11b. Se detiene si una compuerta no se cumple.

  timeout 600 .venv/Scripts/python.exe -u reformateo/documento/scripts/mediciones_n_2026-12-14/mediciones_n8.py

Salida: SALIDAS_LOCAL/mediciones_n_2026-12-14/n8/ (n8_generacion.csv,
cifras.csv, GUIONES.csv, procedencia.txt y logs/mediciones_n8.log).
"""
from __future__ import annotations

import csv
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
NV = RAIZ / "SALIDAS_LOCAL" / "mediciones_n_2026-12-14"
OUT = NV / "n8"

CASOS = ["E0", "E1", "E2", "E3", "E4", "E5", "P1", "P2", "K1", "I1", "N1", "CV2", "SINU"]
INST = ["Udenar", "Mariana", "UCC", "HUDN", "Cesmag"]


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


def huella_propuesta(p: Path) -> None:
    """Un fichero de K-11b aún sin registrar: su sha256 contra HUELLAS_propuestas.csv."""
    with open(NV / "HUELLAS_propuestas.csv", encoding="utf-8", newline="") as fh:
        f = [r for r in csv.DictReader(fh) if r["ruta"].endswith("/" + p.name)]
    exige(len(f) == 1, f"{p.name}: {len(f)} filas en HUELLAS_propuestas.csv")
    h = sha256(p)
    exige(h == f[0]["sha256"].strip(), f"{p.name}: sha256 distinta de HUELLAS_propuestas.csv")
    LEIDOS.append(f"{p.relative_to(RAIZ).as_posix()} (K-11b, HUELLAS_propuestas.csv; sha256 {h[:16]}...)")


def tabla(caso: str, t: str) -> pd.DataFrame:
    partes = sorted((MATRIZ / caso / "almacen" / "m1" / t).glob("*.parquet"))
    exige(partes, f"sin partes en {caso}/{t}")
    for p in partes:
        huella(p)
    d = pd.concat([pd.read_parquet(p) for p in partes], ignore_index=True)
    for c in d.columns:
        if d[c].dtype == "float32":
            d[c] = d[c].astype("float64")
    return d


def igual(a, b, tol, que):
    exige(abs(float(a) - float(b)) <= tol, f"compuerta {que}: {float(a)!r} frente a {float(b)!r} (tol. {tol})")


def compuerta(texto):
    COMPUERTAS.append(texto)
    say(f"  [compuerta] {texto}")


def cifra(clave, valor, unidad, fuente):
    exige(np.isfinite(valor), f"cifra no finita: {clave}")
    CIFRAS.append(dict(clave=clave, valor=repr(float(valor)), unidad=unidad, fuente=fuente))


def n8() -> pd.DataFrame:
    """N8 (base): generación del horizonte por caso e institución, en kWh y MWh."""
    cd = pd.read_csv(SAL / "cifras_datos_2026-09-28" / "cifras.csv", dtype={"valor": str})
    huella(SAL / "cifras_datos_2026-09-28" / "cifras.csv")
    cd = cd.set_index("clave")["valor"]
    p2 = NV / "n2_semana_instituciones.csv"
    huella_propuesta(p2)
    n2 = pd.read_csv(p2)
    filas = []
    for caso in CASOS:
        a = tabla(caso, "agentes")
        exige(a.hora.nunique() == 6144, f"N8 {caso}: {a.hora.nunique()} horas, no 6144")
        exige((a.generacion >= 0).all() and np.isfinite(a.generacion).all(), f"N8 {caso}: generación negativa o no finita")
        g = a.groupby("agente").generacion.sum()
        agentes = [x for x in INST if x in g.index]
        exige(len(agentes) == len(g), f"N8 {caso}: agentes {sorted(g.index)}")
        for ag in agentes + ["comunidad"]:
            kwh = float(g[agentes].sum()) if ag == "comunidad" else float(g[ag])
            s = n2[(n2.caso == caso) & (n2.institucion == ag)]
            igual((s.generacion_kwh_dia * s.n_dias).sum(), kwh, 1e-6 * max(1.0, kwh), f"N8 {caso} {ag}: generación = N2")
            filas.append(dict(caso=caso, institucion=ag, generacion_kWh=kwh, generacion_MWh=kwh / 1000.0))
    d = pd.DataFrame(filas)
    e0 = d[d.caso == "E0"].set_index("institucion")
    for ag in INST + ["comunidad"]:
        igual(e0.loc[ag, "generacion_kWh"], float(cd[f"generacion_kWh__{ag}"]), 0.05, f"N8 E0 {ag}: generación = e1/D")
    compuerta("N8: generación del horizonte de los 13 casos = la de N2 (Σ media por día × días, 10⁻⁶ relativo); "
              "E0 por institución y comunidad = generacion_kWh de e1/D (0,05 kWh, redondeada a 0,1); 6 144 horas")
    for r in d.itertuples():
        cifra(f"n8__{r.caso}__{r.institucion}__generacion_MWh", r.generacion_MWh, "MWh", "almacén agentes")
    return d


def main():
    t0 = datetime.now()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "logs").mkdir(exist_ok=True)
    say(f"[P4] medición N8 (base: generación); salida {OUT}")
    d = n8()
    say("[P4] emisiones: no se calculan; la fuente del factor (UPME, Res. 000085 de 2026) no está "
        "en el repositorio con huella ni en el canon")
    d.to_csv(OUT / "n8_generacion.csv", index=False, encoding="utf-8", float_format="%.10g", lineterminator="\n")
    c = pd.DataFrame(CIFRAS)
    exige(not c.clave.duplicated().any(), "claves repetidas")
    c.to_csv(OUT / "cifras.csv", index=False, encoding="utf-8", lineterminator="\n")
    guion = Path(__file__).resolve()
    pd.DataFrame([dict(ruta=guion.relative_to(RAIZ).as_posix(), bytes=guion.stat().st_size, sha256=sha256(guion))]) \
        .to_csv(OUT / "GUIONES.csv", index=False, lineterminator="\n")
    leidos = sorted(set(LEIDOS))
    (OUT / "procedencia.txt").write_text(
        f"Medición N8 de CANON §14.39 (base: generación), rehecha (encargo P4), {t0:%Y-%m-%d %H:%M}\n"
        f"Guion: {guion.relative_to(RAIZ).as_posix()} (sha256 {sha256(guion)})\n"
        f"Python {platform.python_version()}, numpy {np.__version__}, pandas {pd.__version__}\n"
        f"compuertas: {len(COMPUERTAS)}\ncifras: {len(c)}\n"
        "Emisiones: NO calculadas. La definición de noviembre (e1_nov) multiplicaba la generación en MWh por "
        "0,220 y 0,660 tCO2/MWh (UPME, Res. 000085 de 2026); ese documento no está en el repositorio con "
        "huella ni en el canon, y el factor no se usa sin su fuente.\n"
        f"Artefactos leídos con huella ({len(leidos)}):\n" + "".join(f"  - {x}\n" for x in leidos)
        + "Compuertas:\n" + "".join(f"  - {x}\n" for x in COMPUERTAS), encoding="utf-8")
    say(f"[P4] {len(COMPUERTAS)} compuertas, {len(c)} cifras, {len(leidos)} artefactos con huella, "
        f"{(datetime.now() - t0).total_seconds():.0f} s")
    (OUT / "logs" / "mediciones_n8.log").write_text("\n".join(LOG) + "\n", encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except MedicionError as ex:
        print(f"[P4] DETENIDO: {ex}")
        sys.exit(2)
