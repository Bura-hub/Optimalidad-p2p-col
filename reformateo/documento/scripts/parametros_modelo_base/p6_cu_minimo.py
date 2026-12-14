"""P6 (N5 de la auditoría del objetivo 1): el CU mínimo de cada institución
frente a su b_j, y la fracción de horas-vendedor con el piso bajo b_j.

Actividad 1.2. La tesis dice que b_j «solo entra en un límite de generación
que no recorta, porque la tarifa lo supera en todos los meses» (anexo G l.
318-322), sin cifra. Y el argumento del costo hundido (auditoría del objetivo
1, §2.4) necesita saber cuántas horas venden los vendedores por debajo de b_j.

Qué hace, con el almacén `agentes` de la matriz canónica (huella comprobada):
  1. el techo de cada institución (su CU mensual, el que entra al juego y a la
     liquidación) en las 6 144 horas de E0: mínimo, mes del mínimo y máximo;
  2. el margen CU mínimo - b_j con el b de la tesis y con los de P4 (A, A0, B);
     un margen negativo querría decir que la ec. (1) recorta (P1,
     `test_b_sobre_el_techo_anula_la_generacion`);
  3. en los 13 casos, la fracción de horas-vendedor (sobrante > 0) y de la
     energía sobrante con el piso del vendedor por debajo de su b_j, con el b
     de la tesis y con b_B, y el piso medio de esas horas.

Salida (solo en SALIDAS_SERVIDOR/parametros_modelo_base_2026-10-24/):
  P6_cu_minimo.csv, P6_piso_bajo_b.csv, cifras_P6.csv.

Uso:  .venv/Scripts/python.exe -u reformateo/documento/scripts/parametros_modelo_base/p6_cu_minimo.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


def main() -> int:
    t0 = time.time()
    print(f"P6: CU mínimo frente a b_j; entorno {comun.entorno()}", flush=True)
    br = json.loads((comun.OUT / "b_recalibrado.json").read_text("utf-8"))
    orden = br["orden"]
    bv = {v: dict(zip(orden, br[k])) for v, k in
          (("tesis", "b_tesis"), ("A", "A"), ("A0", "A0"), ("B", "B"))}
    a = comun.tabla_almacen("E0", "agentes")
    comun.exige_finito("E0/techo", a.techo)
    filas = []
    for n in orden:
        g = a[a.agente == n]
        t = g.techo.astype(np.float64)
        k = int(t.values.argmin())
        fila = dict(institucion=comun.SIGLA[n], cu_min=float(t.min()),
                    mes_cu_min=str(g.mes.iloc[k]), cu_max=float(t.max()),
                    cu_medio=float(t.mean()))
        for v in bv:
            fila[f"b_{v}"] = bv[v][n]
            fila[f"margen_{v}"] = fila["cu_min"] - bv[v][n]
            fila[f"cociente_{v}"] = bv[v][n] / fila["cu_min"]
        filas.append(fila)
    cu = pd.DataFrame(filas)
    for v in bv:
        if (cu[f"margen_{v}"] <= 0).any():
            print(f"  AVISO: con b_{v} algún CU mínimo queda bajo b_j: la ec. "
                  f"(1) recortaría la generación", flush=True)
    cu.to_csv(comun.OUT / "P6_cu_minimo.csv", index=False)
    with pd.option_context("display.width", 220, "display.max_columns", 30):
        print(cu.round(2).to_string(index=False), flush=True)

    pb = []
    for caso in comun.CASOS:
        ag = comun.tabla_almacen(caso, "agentes")
        v = ag[ag.sobrante > 0].copy()
        for nb in ("tesis", "B"):
            v["b"] = v.agente.map(bv[nb])
            if v.b.isna().any():
                raise ValueError(f"{caso}: agente sin b")
            bajo = v.piso.astype(np.float64) < v.b
            s = v.sobrante.astype(np.float64)
            pb.append(dict(
                caso=caso, b=nb, horas_vendedor=int(len(v)),
                horas_piso_bajo_b=int(bajo.sum()),
                pct_horas_piso_bajo_b=100.0 * float(bajo.mean()),
                pct_sobrante_piso_bajo_b=100.0 * float(s[bajo].sum() / s.sum()),
                piso_medio_bajo_b=(float(v.piso[bajo].astype(np.float64).mean())
                                   if bajo.any() else float("nan"))))
    pbd = pd.DataFrame(pb)
    pbd.to_csv(comun.OUT / "P6_piso_bajo_b.csv", index=False)
    print(pbd.round(2).to_string(index=False), flush=True)

    cif = []
    for _, r in cu.iterrows():
        s = r.institucion
        cif += [(f"P6__{s}__cu_min", r.cu_min, "COP/kWh",
                 f"CU (techo) mínimo del horizonte, mes {r.mes_cu_min}"),
                (f"P6__{s}__margen_tesis", r.margen_tesis, "COP/kWh",
                 "CU mínimo - b_j de la tesis"),
                (f"P6__{s}__margen_B", r.margen_B, "COP/kWh",
                 "CU mínimo - b_B (P4)"),
                (f"P6__{s}__cociente_B", r.cociente_B, "adimensional",
                 "b_B / CU mínimo")]
    cif.append(("P6__cu_min_comunidad", float(cu.cu_min.min()), "COP/kWh",
                "menor CU mínimo de las cinco"))
    cif.append(("P6__b_max_B", float(cu.b_B.max()), "COP/kWh",
                "mayor b_B de las cinco"))
    for _, r in pbd.iterrows():
        pre = f"P6__{r.caso}__b_{r.b}"
        cif += [(f"{pre}__pct_horas_vendedor_piso_bajo_b",
                 r.pct_horas_piso_bajo_b, "%",
                 "horas-vendedor con el piso del vendedor < b_j"),
                (f"{pre}__pct_sobrante_piso_bajo_b",
                 r.pct_sobrante_piso_bajo_b, "%",
                 "sobrante de esas horas sobre el sobrante total"),
                (f"{pre}__piso_medio_bajo_b",
                 ("" if np.isnan(r.piso_medio_bajo_b) else r.piso_medio_bajo_b),
                 "COP/kWh", "piso medio de esas horas")]
    comun.escribe_cifras("P6", cif)
    print(f"P6 terminado en {time.time() - t0:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
