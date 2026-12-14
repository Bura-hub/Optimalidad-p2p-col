"""Utilidades comunes de las pruebas de los parámetros del modelo base.

Revisión del 24 de octubre de 2026: pruebas que definen las dos auditorías del
objetivo 1 (reformateo/documento/revision_tesis_2026-10-24/
auditoria_modelo_original.md y auditoria_objetivo1.md). Actividades de la
propuesta: 1.1 (consolidación y verificación del modelo base) y 1.2
(parámetros del modelo, su fuente y su ajuste al sistema real).

Qué da este módulo
------------------
* Rutas: la raíz del repositorio, SALIDAS_SERVIDOR/, la carpeta de salida de
  esta revisión (la ÚNICA donde escriben los guiones) y la entrega canónica de
  la matriz del 19 de septiembre.
* `huella_canon(ruta)`: la sha256 que HUELLAS.csv registra para un fichero,
  con la raíz que corresponde a su grupo; `lee_verificado(ruta)` la comprueba
  antes de devolver la ruta, y falla en voz alta si no cuadra o no existe.
* `tabla_almacen(caso, tabla)`: las partes parquet de un almacén de la matriz,
  cada una con su huella comprobada.
* `b_tesis(nombres)`: el b_j que usa hoy la tesis (data/xm_prices.py).
* `entorno()`: versiones de Python, numpy, scipy y pandas.
* `SIGLA`: el nombre del almacén a la sigla que usa la tesis (RAE).

Falla en voz alta: ningún `except` silencioso; una huella distinta, un fichero
que falta o un valor no finito detienen el guion.
"""
from __future__ import annotations

import csv
import hashlib
import json
import platform
import sys
from functools import lru_cache
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

SALIDAS = RAIZ / "SALIDAS_SERVIDOR"
OUT = SALIDAS / "parametros_modelo_base_2026-10-24"
LOGS = OUT / "logs"
ENTREGA = SALIDAS / "entrega_matriz_reposo_2026-09-19"
MATRIZ = ENTREGA / "SALIDAS_SERVIDOR" / "matriz_reposo"
CANON_DIR = RAIZ / "Documentos" / "canon_2026-09"
HUELLAS = CANON_DIR / "HUELLAS.csv"

CASOS = ("E0", "E1", "E2", "E3", "E4", "E5", "P1", "P2", "K1", "I1", "N1",
         "CV2", "SINU")
# Nombre en el almacén -> sigla de la tesis (feedback de siglas, RAE).
SIGLA = {"Udenar": "Udenar", "Mariana": "Unimar", "UCC": "UCC",
         "HUDN": "HUDN", "Cesmag": "Unicesmag"}
INSTITUCIONES = ("Udenar", "Mariana", "UCC", "HUDN", "Cesmag")
# Placa de cada planta (kWp): la misma en las cinco (informe 4 del proyecto;
# nota de la tabla anx_b_instituciones de la tesis).
PLACA_KWP = 17.55
HORAS_HORIZONTE = 6144


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


@lru_cache(maxsize=1)
def _huellas() -> dict:
    """{ruta absoluta normalizada: (grupo, sha256, bytes)} de HUELLAS.csv.

    Raíz por grupo, como en verificar_canon_2026-09.py: los grupos de la
    matriz (almacen/, outputs/, ...) llevan la ruta relativa a la entrega del
    19 de septiembre; los e1/ y gsa*, a SALIDAS_SERVIDOR/; los */logs y los
    registros, a la raíz del repositorio. Solo se resuelven los que se usan
    aquí; un grupo desconocido no se adivina.
    """
    if not HUELLAS.is_file():
        raise FileNotFoundError(f"falta {HUELLAS}")
    out = {}
    with open(HUELLAS, encoding="utf-8", newline="") as f:
        for fila in csv.DictReader(f):
            g, ruta = fila["grupo"], fila["ruta"]
            if g.startswith(("almacen/", "outputs/")):
                base = ENTREGA
            elif g.startswith("e1/"):
                base = SALIDAS
            elif g.endswith("/logs"):
                base = RAIZ
            else:
                continue
            p = (base / ruta).resolve()
            out[str(p).lower()] = (g, fila["sha256"], int(fila["bytes"]))
    return out


def huella_canon(p: Path):
    """(grupo, sha256) registrados para `p`, o None si no tiene huella."""
    r = _huellas().get(str(Path(p).resolve()).lower())
    return None if r is None else (r[0], r[1])


def lee_verificado(p: Path, *, exige_huella: bool = True) -> Path:
    """Devuelve `p` tras comprobar su sha256 contra HUELLAS.csv."""
    p = Path(p)
    if not p.is_file():
        raise FileNotFoundError(f"falta {p}")
    reg = huella_canon(p)
    if reg is None:
        if exige_huella:
            raise ValueError(f"{p} no tiene huella en HUELLAS.csv; no se lee")
        return p
    real = sha256(p)
    if real != reg[1]:
        raise ValueError(f"HUELLA DISTINTA en {p}: {real} frente a {reg[1]} "
                         f"(grupo {reg[0]}); se detiene")
    return p


_VERIFICADAS: list = []


def tabla_almacen(caso: str, tabla: str) -> pd.DataFrame:
    """La tabla `tabla` del almacén m1 del caso, con la huella de cada parte."""
    d = MATRIZ / caso / "almacen" / "m1" / tabla
    partes = sorted(d.glob("parte_*.parquet"))
    if not partes:
        raise FileNotFoundError(f"sin partes en {d}")
    dfs = []
    for p in partes:
        lee_verificado(p)
        _VERIFICADAS.append(str(p.relative_to(RAIZ)).replace("\\", "/"))
        dfs.append(pd.read_parquet(p))
    return pd.concat(dfs, ignore_index=True)


def verificadas() -> list:
    """Las partes leídas con la huella comprobada, en orden de lectura."""
    return list(dict.fromkeys(_VERIFICADAS))


def b_tesis(nombres) -> np.ndarray:
    """El b_j de la tesis (COP/kWh), el mismo que entra a la matriz."""
    from data.xm_prices import calibrate_b_parameters
    return np.asarray(calibrate_b_parameters(list(nombres)), dtype=float)


def entorno() -> dict:
    import scipy
    return {"python": platform.python_version(), "numpy": np.__version__,
            "scipy": scipy.__version__, "pandas": pd.__version__,
            "plataforma": platform.platform()}


def exige_finito(nombre: str, x) -> None:
    a = np.asarray(x, dtype=float)
    if not np.all(np.isfinite(a)):
        raise ValueError(f"{nombre}: {int((~np.isfinite(a)).sum())} valores "
                         f"no finitos")


def escribe_cifras(prueba: str, filas: list) -> Path:
    """cifras_<prueba>.csv con columnas clave, valor, unidad, definicion."""
    OUT.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(filas, columns=["clave", "valor", "unidad",
                                      "definicion"])
    if df.clave.duplicated().any():
        raise ValueError(f"claves repetidas en {prueba}: "
                         f"{df.clave[df.clave.duplicated()].tolist()}")
    for v, k in zip(df.valor, df.clave):
        if isinstance(v, float) and not np.isfinite(v):
            raise ValueError(f"cifra no finita: {k}")
    p = OUT / f"cifras_{prueba}.csv"
    df.to_csv(p, index=False, encoding="utf-8")
    return p


def escribe_json(nombre: str, obj) -> Path:
    p = OUT / nombre
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1,
                            default=float), encoding="utf-8")
    return p
