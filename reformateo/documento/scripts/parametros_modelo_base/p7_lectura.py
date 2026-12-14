"""P7, lectura: las corridas del código original de la autora (MATLAB), a tabla.

Actividad 1.1. Lee los `matlab_<tag>_meta.txt` que escribe `p7_caso_autora.m`
en P7_matlab/ y da, por corrida: la hora, c y beta, el horizonte alcanzado,
los precios y el reparto finales, quién paga por encima del piso (114), el
ingreso y el costo del vendedor (ec. 16). Compara con las Tablas V y VI del
documento extenso (un comprador en 380,306 con 0,576 kWh y los demás en 114;
con beta_3 alto paga el comprador 3, 402,41).

Salida: P7_caso_autora.csv y cifras_P7.csv.

Uso:  .venv/Scripts/python.exe -u reformateo/documento/scripts/parametros_modelo_base/p7_lectura.py
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

PISO = 114.0


def lista(txt: str):
    t = txt.strip()
    if t.startswith("["):
        return np.asarray(ast.literal_eval(t.replace(" ", ",")
                                           .replace(",,", ",")), float).ravel()
    return np.asarray([float(t)])


def main() -> int:
    filas = []
    for f in sorted((comun.OUT / "P7_matlab").glob("matlab_*_meta.txt")):
        d = dict(l.split("=", 1) for l in f.read_text("utf-8").splitlines()
                 if "=" in l)
        p = lista(d["pi_final"])
        q = lista(d["q_final"])
        comp = lista(d["compradores"]).astype(int)
        paga = [int(comp[i]) for i in np.flatnonzero(p > PISO + 1.0)]
        filas.append(dict(
            tag=d["tag"], hora=d["hora"], c=d["c"], etha=d["etha"],
            t_fin=float(d["t_fin"]),
            t_alcanzado=float(d.get("t_alcanzado", d["t_fin"])),
            completa=(d.get("cortada", "0").strip() == "0"),
            causa=d.get("causa", "completa"), seg=float(d["seg"]),
            compradores=d["compradores"], p_final=np.round(p, 3).tolist(),
            q_final=np.round(q, 4).tolist(), pagan_sobre_piso=paga,
            precio_de_quien_paga=(float(p[p > PISO + 1.0].max())
                                  if paga else float("nan")),
            ingreso=d["ingreso_vendedores"], costo=d["costo_vendedores"],
            E=float(d["E_final"])))
    df = pd.DataFrame(filas)
    df.to_csv(comun.OUT / "P7_caso_autora.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30,
                           "display.max_colwidth", 50):
        print(df.drop(columns=["q_final"]).to_string(index=False), flush=True)
    cif = []
    for r in df.itertuples():
        if r.hora != "22" or not r.completa:
            continue
        k = f"P7__{r.tag}"
        cif += [(f"{k}__precio_de_quien_paga", r.precio_de_quien_paga,
                 "unidades del modelo base",
                 f"precio del único comprador sobre el piso; pagan {r.pagan_sobre_piso}"),
                (f"{k}__ingreso_vendedor", float(r.ingreso), "unidades del modelo base",
                 "ingreso del vendedor (agente 4) al final"),
                (f"{k}__costo_vendedor", float(r.costo), "unidades del modelo base",
                 "b_4 S + c_4 al final (ec. 16)")]
    n14 = int(((df.hora == "14") & ~df.completa).sum())
    cif.append(("P7__h14__corridas_sin_llegar", n14, "corridas",
                "14:00: ode15s del original se detiene antes de t = 0,1 (tolerancias)"))
    comun.escribe_cifras("P7", cif)
    return 0


if __name__ == "__main__":
    sys.exit(main())
