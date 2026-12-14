"""Junta las cifras de las pruebas P1 a P8 y calcula las huellas.

Actividades 1.1 y 1.2. Revisión del 2026-10-24.

  1. cifras_P1.csv, desde el registro de pytest (logs/P1_pytest_invariancia.log)
     y los almacenes de E0 y E3 (horas con mercado);
  2. cifras.csv: todas las cifras_<prueba>.csv en un solo fichero, con la
     columna `prueba` y el fichero de donde sale cada una;
  3. HUELLAS_propuestas.csv: grupo, ruta (relativa a SALIDAS_SERVIDOR/), bytes
     y sha256 de cada fichero citable de la carpeta (CSV, JSON, registros y
     trayectorias de MATLAB), en el formato de Documentos/canon_2026-09/
     HUELLAS.csv, grupo `e1/PMB`; y GUIONES.csv con la sha256 de los guiones y
     de la prueba. No se huellan RESULTADOS.md, ORDENES_SERVIDOR.md ni
     BORRADOR_CANON_14_38.md (se escriben aparte) ni las propias salidas de
     este guion.

No toca CANON.md ni HUELLAS.csv.

Uso:  .venv/Scripts/python.exe -u reformateo/documento/scripts/parametros_modelo_base/junta.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

import pandas as pd  # noqa: E402

NO_HUELLA = {"RESULTADOS.md", "ORDENES_SERVIDOR.md", "BORRADOR_CANON_14_38.md",
             "junta.log",
             "HUELLAS_propuestas.csv", "GUIONES.csv", "cifras.csv"}


def cifras_p1() -> None:
    log = (comun.LOGS / "P1_pytest_invariancia.log").read_text(
        encoding="utf-8", errors="replace")
    m = re.search(r"(\d+) passed(?:, (\d+) skipped)? in ([\d.]+)s", log)
    if not m or "failed" in log.splitlines()[-1]:
        raise ValueError("el registro de P1 no termina en verde")
    filas = [("P1__pruebas_pasadas", int(m.group(1)), "pruebas",
              "pruebas de tests/test_invariancia_parametros_modelo_base.py en verde"),
             ("P1__pruebas_saltadas", int(m.group(2) or 0), "pruebas",
              "saltadas a propósito (b escalar 180 y 300 en el sintético)"),
             ("P1__segundos", float(m.group(3)), "s", "duración de la prueba"),
             ("P1__variantes", 18, "variantes",
              "λ, θ, β, τ, c, b y todos a la vez, en el rango de las auditorías y de ×0,01 a ×100"),
             ("P1__casos", 3, "casos", "E0, E3 (6 144 h cada uno) y el sintético (24 h)")]
    for caso in ("E0", "E3"):
        h = comun.tabla_almacen(caso, "horas")
        filas.append((f"P1__{caso}__horas_con_mercado", int(h.resuelta.sum()),
                      "h", "horas resueltas del almacén, comparadas al bit"))
    comun.escribe_cifras("P1", filas)


def main() -> int:
    cifras_p1()
    todas = []
    for f in sorted(comun.OUT.glob("cifras_*.csv")):
        df = pd.read_csv(f, dtype={"valor": str})
        df.insert(0, "prueba", f.stem.replace("cifras_", "").split("_")[0])
        df["fichero"] = f.name
        todas.append(df)
    cif = pd.concat(todas, ignore_index=True)
    if cif.clave.duplicated().any():
        raise ValueError(f"claves repetidas: "
                         f"{cif.clave[cif.clave.duplicated()].tolist()[:10]}")
    cif.to_csv(comun.OUT / "cifras.csv", index=False, encoding="utf-8")
    print(f"cifras.csv: {len(cif)} cifras de {len(todas)} ficheros", flush=True)

    filas = []
    for p in sorted(comun.OUT.rglob("*")):
        if not p.is_file() or p.name in NO_HUELLA:
            continue
        ruta = str(p.relative_to(comun.SALIDAS)).replace("\\", "/")
        filas.append(dict(grupo="e1/PMB", ruta=ruta, bytes=p.stat().st_size,
                          sha256=comun.sha256(p)))
    # cifras.csv sí lleva huella (se escribió arriba, antes de este bucle no).
    p = comun.OUT / "cifras.csv"
    filas.append(dict(grupo="e1/PMB",
                      ruta=str(p.relative_to(comun.SALIDAS)).replace("\\", "/"),
                      bytes=p.stat().st_size, sha256=comun.sha256(p)))
    pd.DataFrame(filas).to_csv(comun.OUT / "HUELLAS_propuestas.csv",
                               index=False, encoding="utf-8")
    g = []
    for p in sorted(list(comun.AQUI.glob("*.py")) + list(comun.AQUI.glob("*.m"))
                    + [comun.RAIZ / "tests" /
                       "test_invariancia_parametros_modelo_base.py"]):
        g.append(dict(ruta=str(p.relative_to(comun.RAIZ)).replace("\\", "/"),
                      bytes=p.stat().st_size, sha256=comun.sha256(p)))
    pd.DataFrame(g).to_csv(comun.OUT / "GUIONES.csv", index=False,
                           encoding="utf-8")
    print(f"HUELLAS_propuestas.csv: {len(filas)} filas; GUIONES.csv: {len(g)}",
          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
