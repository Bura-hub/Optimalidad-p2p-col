"""T1 (b) de la auditoría del modelo original, PARA EL SERVIDOR: la ec. (16)
explica las horas «un comprador» fuera de la validación.

Actividades 1.1 y 4.2. Hallazgo N2. P3 (local) mostró que, en las 38 horas de
un comprador de M-A2 y M-A2X que llegan a teq 160, las 10 fuera son
exactamente las 10 con el piso del juego bajo el b_j de los que despachan
(Fisher p = 2,1e-9), y que en las 141 horas de M-A2 las 9 con la cobertura del
costo violada en la forma cerrada están todas fuera. Falta la prueba causal:
integrar esas horas con el costo del vendedor de la ec. (16) igual a su piso
(la rama V4a del arnés, `b_vend = "PISO"`, que es el costo de oportunidad que
usa la forma cerrada) en lugar del costo nivelado.

  - Las 10 horas fuera con `b_vend = "PISO"`. Predicción: quedan dentro.
  - Contraprueba: 5 de las 28 horas dentro (las más rápidas en M-A2 y M-A2X)
    con b_vend = piso_j + 100 COP/kWh. Predicción: el precio sube (al techo o
    al menos a piso + 100) y quedan fuera.

Todo lo demás es la especificación EXACTA de cada corrida en `m_a2.json` o
`m_a2x.json` (V3a, k = 1 000, mu = 1, nivel sigma, piso marginal, cortes hasta
teq 160, los factores de precio de M-A2X), con tope de 10 800 s por corrida;
la ejecuta `corre_mediciones.corre_plan` (pool que sobrevive a un trabajador
muerto, memoria por proceso, escritura atómica). rtol = atol = 1e-6 (H-51).

Costo esperado: en M-A2 y M-A2X esas 15 horas tardaron de 0 a 1 783 s; con
15 procesos, de 30 min a 3 h de reloj como mucho (el tope). Memoria: unos 1 GB
por proceso.

Salida: SALIDAS_SERVIDOR/parametros_modelo_base_2026-10-24/t1_servidor.json y
t1_servidor_lectura.csv. Con --seco imprime el plan y no integra nada.

Uso (en bunnygirl, con el prefijo de contención; ver ORDENES_SERVIDOR.md):
    .venv/bin/python -u reformateo/documento/scripts/parametros_modelo_base/t1_servidor.py --procesos 15
"""
from __future__ import annotations

import argparse
import json
import multiprocessing
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

CONSENSO = comun.RAIZ / "reformateo" / "documento" / "scripts" / "sonda" / "consenso"
for _p in (CONSENSO.parent, CONSENSO):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

VA = comun.SALIDAS / "validacion_ampliada_2026-10-06" / "m_a2.json"
DX = comun.SALIDAS / "dinamica_extrema_2026-10-07" / "m_a2x.json"
SALIDA = comun.OUT / "t1_servidor.json"
LECTURA = comun.OUT / "t1_servidor_lectura.csv"
# Las 10 horas de un comprador fuera (P3, tabla de M-A2 + M-A2X).
FUERA = (("M-A2", "E1", "2025-06-30 13:00"), ("M-A2", "E4", "2025-06-15 07:00"),
         ("M-A2", "E3", "2025-04-28 10:00"), ("M-A2", "P1", "2025-04-26 14:00"),
         ("M-A2", "E3", "2025-07-16 10:00"), ("M-A2X", "E5", "2025-09-09 08:00"),
         ("M-A2X", "E4", "2025-06-09 09:00"), ("M-A2X", "E4", "2025-12-14 09:00"),
         ("M-A2X", "E3", "2025-10-05 16:00"), ("M-A2X", "E0", "2025-10-19 13:00"))
# Contraprueba: 5 de las 28 dentro, las más rápidas.
CONTRA = (("M-A2", "E0", "2025-06-29 13:00"), ("M-A2X", "P1", "2025-10-30 07:00"),
          ("M-A2X", "E1", "2025-12-14 14:00"), ("M-A2", "E4", "2025-05-08 12:00"),
          ("M-A2", "I1", "2025-04-13 12:00"))
SOBRE_PISO = 100.0


def plan() -> list:
    corr = {}
    for ruta, med in ((VA, "M-A2"), (DX, "M-A2X")):
        comun.lee_verificado(ruta)
        for x in json.loads(ruta.read_text("utf-8")):
            if x.get("veredicto") and x["spec"]["grupo"] == "un_comprador":
                corr[(med, x["spec"]["caso"], x["spec"]["fecha"])] = x
    specs = []
    for clave in FUERA:
        x = corr[clave]
        sp = json.loads(json.dumps(x["spec"]))
        sp["var"] = dict(sp["var"], b_vend="PISO")
        sp.update(medicion="T1-PMB", etq=sp["etq"] + " b=PISO",
                  origen=clave[0], prediccion="dentro")
        specs.append(sp)
    for clave in CONTRA:
        x = corr[clave]
        sp = json.loads(json.dumps(x["spec"]))
        b = (np.asarray(x["piso_j"], float) + SOBRE_PISO).tolist()
        sp["var"] = dict(sp["var"], b_vend=b)
        sp.update(medicion="T1-PMB", etq=sp["etq"] + " b=piso+100",
                  origen=clave[0], prediccion="fuera")
        specs.append(sp)
    return specs


def lectura(resultados) -> pd.DataFrame:
    filas = []
    for r in resultados:
        sp = r["spec"]
        v = (r.get("veredicto") or {}).get("cerrada", {})
        fin = r["filas"][-1] if r.get("filas") else {}
        d80, d160 = v.get("teq80", {}), v.get("teq160", {})
        filas.append(dict(
            origen=sp.get("origen"), caso=sp["caso"], fecha=sp["fecha"],
            etq=sp["etq"], prediccion=sp.get("prediccion"), msg=r.get("msg"),
            teq=r.get("teq_alcanzado"), seg=r.get("seg"),
            dentro=bool(d80.get("hay") and d80.get("dentro")
                        and d160.get("hay") and d160.get("dentro")),
            dp160=d160.get("dp"), dq160=d160.get("dq"),
            piso_juego=r.get("piso_juego"),
            p_final=(np.round(fin.get("p", []), 3).tolist() if fin else None),
            techo=r.get("techo")))
    df = pd.DataFrame(filas)
    df["cumple_prediccion"] = np.where(df.prediccion == "dentro", df.dentro,
                                       ~df.dentro)
    return df


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--procesos", type=int, default=15)
    ap.add_argument("--tope-total", type=float, default=4 * 3600.0,
                    help="s de reloj para todo el plan (defecto 4 h)")
    ap.add_argument("--seco", action="store_true")
    a = ap.parse_args()
    if a.procesos > 16:
        raise SystemExit("como mucho 16 procesos: el servidor es compartido")
    specs = plan()
    print(f"T1-PMB: {len(specs)} corridas; entorno {comun.entorno()}", flush=True)
    for n, sp in enumerate(specs):
        print(f"  [{n}] {sp['origen']:5} {sp['caso']:4} {sp['fecha']} "
              f"{sp['etq']} (tope {sp['tope']:.0f} s; predicción "
              f"{sp['prediccion']})", flush=True)
    if a.seco:
        print("SECO: no se integra nada", flush=True)
        return 0
    import corre_mediciones as CM
    t0 = time.time()
    out = CM.corre_plan(list(enumerate(specs)), len(specs), a.procesos, SALIDA,
                        tope_total=a.tope_total)
    df = lectura(out["resultados"])
    df.to_csv(LECTURA, index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(df.to_string(index=False), flush=True)
    print(f"T1-PMB: {int(df.cumple_prediccion.sum())} de {len(df)} cumplen la "
          f"predicción; {time.time() - t0:.0f} s", flush=True)
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
