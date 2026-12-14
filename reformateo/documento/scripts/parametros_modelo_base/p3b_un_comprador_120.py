"""P3b (K-11, 14-dic-2026): la corrección de C-389 a P3, con las 120 corridas.

Actividades 1.1 y 4.2. El guion recuperado `p3_validacion_piso_b.py` lee solo
`dinamica_extrema_2026-10-07/m_a2x.json` (81 corridas), y da el borrador de
C-389 (un comprador: 0 de 10 y 28 de 28, p = 2,1·10⁻⁹). C-389
(CORRECCIONES.md) corrigió el borrador con las 120 corridas del plan de M-A2X:
47 horas de un comprador, 0 de 13 y 34 de 34, p = 7,1·10⁻¹². El guion de esa
corrección no está entre los recuperados; este la rehace sin tocar P3:

  - usa `p3_validacion_piso_b.horas` tal cual (mismas clases, mismo b_j, mismo
    criterio fijado de antemano) sobre m_a2.json, m_a2x.json y
    m_a2x_desde71.json, los tres con la huella comprobada;
  - une las dos de M-A2X por `plan_indice` (81 + 49 = 130, 10 repetidas;
    el verificador del canon ya exige que las repetidas sean iguales), con la
    reanudación encima, como `E1_DX_JSON` del verificador: 120 corridas;
  - tabla de contingencia y Fisher bilateral en las horas de un comprador de
    M-A2 (17) y de M-A2X (120 corridas) que llegan a teq 160.

Salida (en comun.OUT): P3b_un_comprador_120.csv y cifras_P3b.csv.

Uso:  .venv/Scripts/python.exe -u corre_local.py SALIDA p3b_un_comprador_120.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402
import p3_validacion_piso_b as p3  # noqa: E402

import pandas as pd  # noqa: E402

DX2 = comun.SALIDAS / "dinamica_extrema_2026-10-07" / "m_a2x_desde71.json"


def con_indice(ruta: Path, medicion: str) -> pd.DataFrame:
    df = p3.horas(ruta, medicion)
    corr = [x for x in json.loads(ruta.read_text(encoding="utf-8"))
            if x.get("veredicto")]
    if len(corr) != len(df):
        raise ValueError(f"{ruta.name}: {len(corr)} corridas, {len(df)} filas")
    df["plan_indice"] = [int(x["plan_indice"]) for x in corr]
    df["familia_precio"] = [x["spec"]["familia_precio"] for x in corr]
    return df


def main() -> int:
    t0 = time.time()
    va = p3.horas(p3.VA, "M-A2")
    a = con_indice(p3.DX, "M-A2X")
    b = con_indice(DX2, "M-A2X")
    rep = sorted(set(a.plan_indice) & set(b.plan_indice))
    dx = pd.concat([a[~a.plan_indice.isin(b.plan_indice)], b],
                   ignore_index=True).sort_values("plan_indice")
    if sorted(dx.plan_indice) != list(range(120)):
        raise ValueError("M-A2X unida no es el plan de 120 corridas")
    print(f"P3b: M-A2X {len(a)} + {len(b)} corridas, {len(rep)} repetidas "
          f"({rep[0]} a {rep[-1]}); unidas {len(dx)}", flush=True)
    uno = pd.concat([va[va.regimen == "un_comprador"],
                     dx[(dx.regimen == "un_comprador") & dx.llega]],
                    ignore_index=True)
    n_va = int((va.regimen == "un_comprador").sum())
    n_dx_tot = int((dx.regimen == "un_comprador").sum())
    print(f"  un comprador: M-A2 {n_va}, M-A2X {n_dx_tot} "
          f"(llegan {len(uno) - n_va}); total {len(uno)}", flush=True)
    filas, cif = [], []
    for clase in ("piso_bajo_b", "cobertura_violada"):
        c = p3.contingencia(uno, clase, "un comprador, M-A2 + M-A2X 120 que llegan")
        filas.append(c)
        print(f"  {clase}: clase dentro {c['clase_dentro']} de "
              f"{c['clase_dentro'] + c['clase_no_dentro']}; resto dentro "
              f"{c['resto_dentro']} de {c['resto_dentro'] + c['resto_no_dentro']}"
              f"; p = {c['p_fisher']:.3e}", flush=True)
        pre = f"P3b__{clase}__un_comprador_120"
        cif += [(f"{pre}__n", c["n"], "h", "horas de un comprador que llegan"),
                (f"{pre}__clase_dentro", c["clase_dentro"], "h", "clase dentro"),
                (f"{pre}__clase_no_dentro", c["clase_no_dentro"], "h",
                 "clase no dentro"),
                (f"{pre}__resto_dentro", c["resto_dentro"], "h", "resto dentro"),
                (f"{pre}__resto_no_dentro", c["resto_no_dentro"], "h",
                 "resto no dentro"),
                (f"{pre}__p_fisher", c["p_fisher"], "p",
                 "Fisher exacta bilateral")]
    pd.DataFrame(filas).to_csv(comun.OUT / "P3b_un_comprador_120.csv",
                               index=False)
    uno.to_csv(comun.OUT / "P3b_horas_un_comprador.csv", index=False)
    comun.escribe_cifras("P3b", cif)
    print(f"P3b terminado en {time.time() - t0:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
