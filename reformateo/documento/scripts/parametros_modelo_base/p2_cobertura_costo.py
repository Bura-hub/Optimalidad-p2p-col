"""P2 (T2 de la auditoría del modelo original): censo de la cobertura del costo.

Actividades 1.1 y 1.2. Hallazgo N1 de
`reformateo/documento/revision_tesis_2026-10-24/auditoria_modelo_original.md`:
la forma cerrada no impone la ecuación (16) del documento extenso de Chacón,
la cobertura del costo del vendedor,

    H_j = a_j S_j² + b_j S_j + c_j  <=  sum_i pi_i P_ji,

porque garantiza a cada vendedor su piso (su alternativa), no su costo.

Qué mide, en los 13 casos y las 6 144 horas de la matriz canónica del 19 de
septiembre (almacén `flujos`, con la huella de cada parte comprobada contra
HUELLAS.csv), con a_j = 0, el b_j de la tesis (241,07 COP/kWh en los cuatro
Fronius, 225 en Unicesmag; data/xm_prices.py) y c_j en {0; 22; 77} COP/h
(22 por 5 kWp y unos 77 por 17,55 kWp, memoria de calibración):

  - por pareja vendedor-hora con venta, ingreso R_jk = sum_i p_ik q_jik frente
    al costo H_jk = b_j S_jk + c_j;
  - la energía de las parejas con R < H («pagada bajo su costo», definición
    por pareja vendedor-hora, la de la auditoría) y la de los flujos con
    precio < b_j (definición por flujo; con c = 0 coinciden porque el precio
    es uniforme entre los compradores servidos, salvo los topados);
  - el déficit de cobertura, sum max(0, H - R) (COP): lo que el vendedor
    tendría que recibir de más para que la ec. (16) se cumpla. Es la cota
    superior de lo que movería imponerla subiendo el precio de esas horas
    hasta b_j; no mueve la energía, porque b_j < techo en todas (P6);
  - su efecto en la parte del vendedor publicable (la del almacén, prima
    contra el piso del vendedor en el juego, regla 2 de CLAUDE.md):
    parte = sum (p - piso_j) q / sum (techo_i - piso_j) q, antes y con el
    déficit sumado a la prima;
  - por caso y por mes.

Salida (solo en SALIDAS_SERVIDOR/parametros_modelo_base_2026-10-24/):
  P2_cobertura_por_caso.csv, P2_cobertura_por_mes.csv, cifras_P2.csv.

Uso:  .venv/Scripts/python.exe -u reformateo/documento/scripts/parametros_modelo_base/p2_cobertura_costo.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

C_FIJOS = (0.0, 22.0, 77.0)
TOL_COP = 1e-6          # COP: holgura del redondeo de float32 en R frente a H


def censo(caso: str) -> tuple:
    f = comun.tabla_almacen(caso, "flujos")
    for col in ("kwh", "precio", "techo_comprador", "piso_vendedor"):
        comun.exige_finito(f"{caso}/{col}", f[col])
    f = f[f.kwh > 0].copy()
    nombres = sorted(f.vendedor.unique())
    b_map = dict(zip(nombres, comun.b_tesis(nombres)))
    f["b"] = f.vendedor.map(b_map)
    kwh = f.kwh.to_numpy(np.float64)
    p = f.precio.to_numpy(np.float64)
    f["ingreso"] = kwh * p
    f["prima"] = (p - f.piso_vendedor.to_numpy(np.float64)) * kwh
    f["excedente"] = (f.techo_comprador.to_numpy(np.float64)
                      - f.piso_vendedor.to_numpy(np.float64)) * kwh
    f["bajo_b_flujo"] = p < f.b.to_numpy() - 1e-9
    vh = f.groupby(["hora", "mes", "vendedor"], as_index=False).agg(
        S=("kwh", "sum"), R=("ingreso", "sum"), b=("b", "first"),
        piso=("piso_vendedor", "max"))
    vh["S"] = vh.S.astype(np.float64)
    E = float(f.kwh.astype(np.float64).sum())
    prima = float(f.prima.sum())
    exc = float(f.excedente.sum())
    filas, meses = [], []
    for c in C_FIJOS:
        H = vh.b * vh.S + c
        bajo = (vh.R < H - TOL_COP)
        deficit = np.maximum(0.0, H - vh.R)[bajo]
        fila = dict(
            caso=caso, c_COP_h=c, energia_kwh=E,
            n_parejas_vendedor_hora=int(len(vh)),
            n_parejas_bajo_costo=int(bajo.sum()),
            n_horas_bajo_costo=int(vh.hora[bajo].nunique()),
            energia_bajo_costo_kwh=float(vh.S[bajo].sum()),
            pct_energia_bajo_costo=100.0 * float(vh.S[bajo].sum()) / E,
            deficit_COP=float(deficit.sum()),
            mayor_piso_bajo_costo=(float(vh.piso[bajo].max()) if bajo.any()
                                   else float("nan")),
            energia_flujos_precio_bajo_b_kwh=(float(f.kwh[f.bajo_b_flujo]
                                                    .astype(np.float64).sum())
                                              if c == 0.0 else float("nan")),
            prima_vendedores_COP=prima, excedente_COP=exc,
            parte_vendedor=prima / exc,
            parte_vendedor_con_16=(prima + float(deficit.sum())) / exc,
        )
        fila["delta_parte_vendedor"] = (fila["parte_vendedor_con_16"]
                                        - fila["parte_vendedor"])
        fila["deficit_sobre_prima_pct"] = 100.0 * fila["deficit_COP"] / prima
        filas.append(fila)
        vh2 = vh.assign(bajo=bajo, deficit=np.where(bajo, H - vh.R, 0.0))
        for mes, g in vh2.groupby("mes"):
            meses.append(dict(
                caso=caso, c_COP_h=c, mes=mes,
                energia_kwh=float(g.S.sum()),
                energia_bajo_costo_kwh=float(g.S[g.bajo].sum()),
                pct_energia_bajo_costo=(100.0 * float(g.S[g.bajo].sum())
                                        / float(g.S.sum())
                                        if g.S.sum() > 0 else 0.0),
                n_parejas_bajo_costo=int(g.bajo.sum()),
                deficit_COP=float(g.deficit.sum())))
    return filas, meses


def main() -> int:
    t0 = time.time()
    print(f"P2: censo de la ec. (16); entorno {comun.entorno()}", flush=True)
    filas, meses = [], []
    for caso in comun.CASOS:
        fc, fm = censo(caso)
        filas += fc
        meses += fm
        r0 = fc[0]
        print(f"  {caso:5} E = {r0['energia_kwh']:10.1f} kWh   bajo b: "
              f"{r0['energia_bajo_costo_kwh']:8.1f} kWh "
              f"({r0['pct_energia_bajo_costo']:6.2f} %), "
              f"{r0['n_parejas_bajo_costo']:5d} parejas en "
              f"{r0['n_horas_bajo_costo']:4d} h, déficit "
              f"{r0['deficit_COP']:10.0f} COP, parte vendedor "
              f"{r0['parte_vendedor']:.4f} -> {r0['parte_vendedor_con_16']:.4f}"
              f"   | c=22: {fc[1]['n_parejas_bajo_costo']} parejas, "
              f"c=77: {fc[2]['n_parejas_bajo_costo']} de "
              f"{r0['n_parejas_vendedor_hora']}", flush=True)
    df = pd.DataFrame(filas)
    dm = pd.DataFrame(meses)
    # Compuertas: la parte del vendedor de E0 es la del canon (0,542, regla 2
    # de CLAUDE.md) y la energía de cada caso, la de la matriz.
    e0 = df[(df.caso == "E0") & (df.c_COP_h == 0)].iloc[0]
    if abs(e0.parte_vendedor - 0.542) > 5e-4:
        raise ValueError(f"la parte del vendedor de E0 da "
                         f"{e0.parte_vendedor:.5f}, no la del canon (0,542)")
    print(f"  compuerta: parte del vendedor de E0 = {e0.parte_vendedor:.4f} "
          f"(canon 0,542)", flush=True)
    # Con c = 0 y precio uniforme, la definición por pareja y la por flujo
    # coinciden salvo flujos de topados; se informa la diferencia.
    d0 = df[df.c_COP_h == 0]
    dif = (d0.energia_bajo_costo_kwh - d0.energia_flujos_precio_bajo_b_kwh)
    print(f"  diferencia entre las dos definiciones (c = 0): máx "
          f"{dif.abs().max():.4f} kWh", flush=True)
    df.to_csv(comun.OUT / "P2_cobertura_por_caso.csv", index=False)
    dm.to_csv(comun.OUT / "P2_cobertura_por_mes.csv", index=False)

    cif = []
    for _, r in df.iterrows():
        cc = int(r.c_COP_h)
        pre = f"P2__{r.caso}__c{cc}"
        cif += [
            (f"{pre}__pct_energia_bajo_costo", r.pct_energia_bajo_costo, "%",
             "energía transada en parejas vendedor-hora con ingreso < b_j S + c_j"),
            (f"{pre}__energia_bajo_costo_kwh", r.energia_bajo_costo_kwh, "kWh",
             "energía de esas parejas"),
            (f"{pre}__n_parejas_bajo_costo", r.n_parejas_bajo_costo, "parejas",
             "parejas vendedor-hora con ingreso < costo"),
            (f"{pre}__deficit_COP", r.deficit_COP, "COP",
             "sum max(0, b_j S + c_j - ingreso): lo que movería imponer la ec. (16)"),
            (f"{pre}__delta_parte_vendedor", r.delta_parte_vendedor, "fracción",
             "aumento de la parte del vendedor (almacén) si se impone la ec. (16)"),
        ]
        if cc == 0:
            cif += [
                (f"P2__{r.caso}__energia_kwh", r.energia_kwh, "kWh",
                 "energía transada en el almacén"),
                (f"P2__{r.caso}__n_parejas_vendedor_hora",
                 r.n_parejas_vendedor_hora, "parejas", "parejas con venta"),
                (f"P2__{r.caso}__n_horas_bajo_costo", r.n_horas_bajo_costo,
                 "h", "horas con alguna pareja bajo costo (c = 0)"),
                (f"P2__{r.caso}__parte_vendedor", r.parte_vendedor, "fracción",
                 "parte del vendedor publicable (almacén)"),
                (f"P2__{r.caso}__mayor_piso_bajo_costo",
                 r.mayor_piso_bajo_costo, "COP/kWh",
                 "mayor piso entre las parejas bajo costo (c = 0)"),
            ]
    # Sin pareja bajo costo, el mayor piso no existe: celda vacía, no NaN.
    comun.escribe_cifras("P2", [(k, ("" if (isinstance(v, float) and np.isnan(v))
                                     else v), u, d) for k, v, u, d in cif])
    print(f"  partes leídas con huella: {len(comun.verificadas())}")
    print(f"P2 terminado en {time.time() - t0:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
