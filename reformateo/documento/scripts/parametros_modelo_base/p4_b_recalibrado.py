"""P4 (N1 de la auditoría del objetivo 1): b_j recalibrado con la producción
medida de cada institución.

Actividad 1.2 («relacionar los parámetros con el sistema real: número de
paneles, irradiancia y perfiles de consumo»). Hallazgo N1 de
`reformateo/documento/revision_tesis_2026-10-24/auditoria_objetivo1.md`.

La fórmula. Ni la tesis ni `reformateo/documento/PARAMETROS.md` escriben un
costo nivelado con CAPEX, O&M y tasa (búsqueda de «CAPEX», «O&M», «tasa de
descuento», «LCOE» y «recuperación de capital»: ninguna en la tesis, los
anexos ni PARAMETROS.md). La única relación escrita es la del código (CAL-6,
`data/xm_prices.calibrate_b_parameters`):

    b_j = B_CALIBRATED[inversor_j] · 4,5 / H,

con B_CALIBRATED = 225 (Fronius) y 210 (Unicesmag, «inversor distinto»), 4,5
(kWh/m²/día) la irradiancia de referencia y H = 4,2 (kWh/m²/día) SUPUESTA para
Pasto. Es el costo nivelado LCOE = (FRC·CAPEX + O&M)/Y con el numerador fijado
por la literatura a la irradiancia de referencia y el rendimiento Y
proporcional a la irradiancia. Con la misma placa (17,55 kWp) y el mismo
fabricante en las cinco, el numerador por kWp es el mismo y el LCOE de cada
planta es inversamente proporcional a su rendimiento. Tres variantes, todas con
lo medido:

  A. La fórmula de CAL-6 con la irradiancia MEDIDA en la estación de cada
     institución, H_j, en lugar de la supuesta: b_j = B_CAL_j · 4,5 / H_j.
     A0: igual, con 225 en las cinco (sin el 210 de Unicesmag, que la
     auditoría señala como contrario al dato).
  B. El rendimiento específico MEDIDO, Y_j = generación / (17,55 kWp · 6 144
     h) · 8 760 (kWh/kWp/año), del almacén canónico de E0 (el factor de
     capacidad de la tabla anx_b_instituciones, CANON §14.17): b_j = K / Y_j,
     con K tal que el costo total de la comunidad, sum_j b_j E_j, sea el de
     hoy. Es la recomendada: el LCOE es costo por energía ENTREGADA, y Y_j
     incluye el recurso y el desempeño de cada planta.
  C. Ilustrativa, no citable: el único CAPEX del proyecto, 5 millones de COP
     por 5 kWp a 25 años, sin O&M ni tasa (memoria de calibración; es el que
     da c_j = 22 COP/h): b_j = 10⁶ / (25 Y_j). Sirve para ver que ese CAPEX no
     es el que produce los 241 COP/kWh de la tesis.

La irradiancia de las estaciones (MedicionesMTE_v3/<inst>/weatherstation, o
MTE_ROOT), con la limpieza declarada ANTES de calcular:
  1. ventana del horizonte, 2025-04-04 00:00 a 2025-12-15 23:59, hora local
     (el perfil medio tiene su máximo entre las 11 y las 12: no es UTC);
  2. fuera las muestras negativas o > 1 500 W/m² (por encima de la constante
     solar con el realce por nubes; contraste con 1 361 W/m²);
  3. FUERA EL DÍA ENTERO si su noche (0:00 a 4:59 y 20:00 a 23:59) no está a
     oscuras: percentil 90 de las muestras nocturnas > 20 W/m². La noche de
     muchos días trae cientos de W/m² (sensor averiado o valor pegado); con
     ellos la media diaria sale inflada. El cálculo exploratorio de la
     auditoría (4,19 a 6,34 kWh/m²/día) no hizo esta limpieza;
  4. media horaria de las 5:00 a las 19:59 con al menos la mitad de las
     muestras esperadas (paso mediano de la estación); día válido si tiene
     todas las horas de 6:00 a 18:59;
  5. irradiación diaria H = sum de las medias horarias (Wh/m²) / 1 000; la
     media del horizonte se da cruda y ESTACIONAL (media de cada mes pesada por
     los días del horizonte en ese mes), para que los días perdidos no
     sesguen la estación.
  Comprobación cruzada: el cociente de desempeño PR_j = (generación diaria /
  17,55) / H en los días válidos. Un PR fuera de 0,6 a 0,9 dice que la
  estación y el inversor no miden lo mismo (o que la placa efectiva no es la
  nominal).

Salida (solo en SALIDAS_SERVIDOR/parametros_modelo_base_2026-10-24/):
  P4_irradiancia_estaciones.csv, P4_irradiancia_mensual.csv,
  P4_b_recalibrado.csv, b_recalibrado.json, cifras_P4.csv.

Uso:  .venv/Scripts/python.exe -u reformateo/documento/scripts/parametros_modelo_base/p4_b_recalibrado.py
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

INICIO, FIN = pd.Timestamp("2025-04-04 00:00"), pd.Timestamp("2025-12-16 00:00")
TOPE_WM2 = 1500.0
TOPE_CONTRASTE = 1361.0
NOCHE_P90_MAX = 20.0
HORAS_SOL = range(5, 20)          # 5:00 a 19:59
HORAS_OBLIGADAS = range(6, 19)    # 6:00 a 18:59
IRR_REF, IRR_SUPUESTA = 4.5, 4.2  # CAL-6
CAPEX_COP_KWP, VIDA_ANOS = 1e6, 25  # memoria de calibración: 5e6 COP / 5 kWp
CARPETA_ESTACION = {"Udenar": "Udenar", "Mariana": "Mariana", "UCC": "UCC",
                    "HUDN": "HUDN", "Cesmag": "Cesmag"}


def mte_root() -> Path:
    r = os.environ.get("MTE_ROOT")
    p = Path(r) if r else comun.RAIZ / "MedicionesMTE_v3"
    if not p.is_dir():
        raise FileNotFoundError(f"sin la carpeta de mediciones {p}")
    return p


def fichero_estacion(inst: str) -> Path:
    d = mte_root() / CARPETA_ESTACION[inst]
    fs = [f for f in d.rglob("*.csv") if "eather" in str(f.parent)]
    if len(fs) != 1:
        raise ValueError(f"{inst}: {len(fs)} ficheros de estación en {d}")
    return fs[0]


def irradiacion(inst: str, tope: float) -> tuple:
    """(resumen dict, serie diaria H por día válido, conteos de limpieza)."""
    f = fichero_estacion(inst)
    d = pd.read_csv(f, usecols=["date", "irradiance"])
    d["date"] = pd.to_datetime(d.date)
    comun.exige_finito(f"{inst}/irradiance", d.irradiance)
    d = d[(d.date >= INICIO) & (d.date < FIN)].copy()
    n_total = len(d)
    paso = float(d.date.sort_values().diff().dt.total_seconds().median())
    esperadas = 3600.0 / paso
    malas = (d.irradiance < 0) | (d.irradiance > tope)
    n_picos = int(malas.sum())
    d = d[~malas]
    d["dia"] = d.date.dt.normalize()
    d["h"] = d.date.dt.hour
    noche = d[(d.h <= 4) | (d.h >= 20)]
    p90 = noche.groupby("dia").irradiance.quantile(0.9)
    oscuros = set(p90.index[p90 <= NOCHE_P90_MAX])
    sin_noche = set(d.dia.unique()) - set(p90.index)
    dias_noche_mala = int((p90 > NOCHE_P90_MAX).sum())
    sol = d[d.h.isin(list(HORAS_SOL)) & d.dia.isin(oscuros)]
    hm = sol.groupby(["dia", "h"]).irradiance.agg(["mean", "count"])
    hm = hm[hm["count"] >= 0.5 * esperadas]["mean"].unstack("h")
    completos = hm[list(HORAS_OBLIGADAS)].notna().all(axis=1)
    hm = hm[completos].fillna(0.0)
    H = hm.sum(axis=1) / 1000.0
    H.index = pd.DatetimeIndex(H.index)
    dias_horizonte = pd.date_range(INICIO, FIN - pd.Timedelta(days=1))
    por_mes = H.groupby(H.index.to_period("M")).mean()
    pesos = pd.Series(1, index=dias_horizonte).groupby(
        dias_horizonte.to_period("M")).sum()
    comunes = por_mes.index.intersection(pesos.index)
    estacional = (float((por_mes[comunes] * pesos[comunes]).sum()
                        / pesos[comunes].sum()) if len(comunes) else np.nan)
    res = dict(institucion=comun.SIGLA[inst], fichero=str(f.relative_to(
                   mte_root().parent)).replace("\\", "/"),
               paso_s=paso, muestras_ventana=n_total, muestras_fuera_tope=n_picos,
               dias_con_datos=int(d.dia.nunique()),
               dias_noche_no_oscura=dias_noche_mala,
               dias_sin_muestras_nocturnas=len(sin_noche),
               dias_validos=int(len(H)),
               meses_con_dias_validos=int(len(por_mes)),
               H_media=float(H.mean()) if len(H) else np.nan,
               H_mediana=float(H.median()) if len(H) else np.nan,
               H_estacional=estacional, tope_wm2=tope)
    return res, H, por_mes


def main() -> int:
    t0 = time.time()
    print(f"P4: b_j recalibrado; entorno {comun.entorno()}", flush=True)
    # ── la generación canónica de E0 y el rendimiento específico ──────────
    a = comun.tabla_almacen("E0", "agentes")
    gen = a.groupby("agente").generacion.apply(
        lambda s: float(s.astype(np.float64).sum()))
    a["dia"] = a.fecha.dt.normalize()
    gen_dia = a.groupby(["agente", "dia"]).generacion.sum().unstack(0)
    cif_datos = pd.read_csv(comun.lee_verificado(
        comun.SALIDAS / "cifras_datos_2026-09-28" / "cifras.csv"))
    cd = dict(zip(cif_datos.clave, cif_datos.valor))
    nombres = list(comun.INSTITUCIONES)
    fc = {n: gen[n] / (comun.PLACA_KWP * comun.HORAS_HORIZONTE) for n in nombres}
    for n in nombres:
        if abs(fc[n] - float(cd[f"factor_capacidad__{n}"])) > 5e-4:
            raise ValueError(f"{n}: factor de capacidad {fc[n]:.4f} frente al "
                             f"canon {cd[f'factor_capacidad__{n}']}")
    print("  compuerta: factores de capacidad iguales a los del canon "
          "(cifras_datos_2026-09-28, §14.17)", flush=True)
    Y = {n: fc[n] * 8760.0 for n in nombres}          # kWh/kWp/año
    E = {n: gen[n] for n in nombres}

    # ── la irradiancia de las estaciones ──────────────────────────────────
    est, H_dia, mensual = [], {}, []
    for n in nombres:
        r, H, pm = irradiacion(n, TOPE_WM2)
        rc, _, _ = irradiacion(n, TOPE_CONTRASTE)
        r["H_estacional_tope_1361"] = rc["H_estacional"]
        # PR en los días válidos con generación.
        g = gen_dia[n].reindex(H.index)
        ok = g.notna() & (g > 0) & (H > 0.5)
        pr = (g[ok] / comun.PLACA_KWP) / H[ok]
        r["PR_mediana"] = float(pr.median()) if ok.any() else np.nan
        r["PR_p10"] = float(pr.quantile(0.1)) if ok.any() else np.nan
        r["PR_p90"] = float(pr.quantile(0.9)) if ok.any() else np.nan
        r["dias_PR"] = int(ok.sum())
        est.append(r)
        H_dia[n] = H
        for mes, v in pm.items():
            mensual.append(dict(institucion=comun.SIGLA[n], mes=str(mes),
                                H_media=float(v),
                                dias_validos=int((H.index.to_period("M")
                                                  == mes).sum())))
        print(f"  {comun.SIGLA[n]:9} días válidos {r['dias_validos']:3d} de "
              f"{r['dias_con_datos']:3d} (noche no oscura: "
              f"{r['dias_noche_no_oscura']}); H media {r['H_media']:.2f}, "
              f"mediana {r['H_mediana']:.2f}, estacional "
              f"{r['H_estacional']:.2f} kWh/m²/día (tope 1361: "
              f"{r['H_estacional_tope_1361']:.2f}); PR mediana "
              f"{r['PR_mediana']:.2f} en {r['dias_PR']} días", flush=True)
    est = pd.DataFrame(est)
    est.to_csv(comun.OUT / "P4_irradiancia_estaciones.csv", index=False)
    pd.DataFrame(mensual).to_csv(comun.OUT / "P4_irradiancia_mensual.csv",
                                 index=False)

    # ── las variantes de b ────────────────────────────────────────────────
    from data.xm_prices import B_CALIBRATED, INVERTER_BY_AGENT
    b_hoy = dict(zip(nombres, comun.b_tesis(nombres)))
    Hm = dict(zip(nombres, est.H_estacional))
    filas = []
    K = float(np.mean([b_hoy[n] * Y[n] for n in nombres]))
    costo_hoy = sum(b_hoy[n] * E[n] for n in nombres)
    for n in nombres:
        bcal = float(B_CALIBRATED[INVERTER_BY_AGENT[n]])
        filas.append(dict(
            institucion=comun.SIGLA[n], b_tesis=b_hoy[n],
            factor_capacidad=fc[n], rendimiento_kWh_kWp_ano=Y[n],
            H_estacional=Hm[n],
            b_A_irradiancia_medida=bcal * IRR_REF / Hm[n],
            b_A0_irradiancia_medida_225=225.0 * IRR_REF / Hm[n],
            b_B_rendimiento_medido=K / Y[n],
            b_auditoria_media_241=241.0714285714 * np.mean(list(Y.values()))
            / Y[n],
            b_C_capex_proyecto=CAPEX_COP_KWP / (VIDA_ANOS * Y[n])))
    br = pd.DataFrame(filas)
    costo_B = float(sum(br.b_B_rendimiento_medido[i] * E[n]
                        for i, n in enumerate(nombres)))
    if abs(costo_B - costo_hoy) > 1e-6 * costo_hoy:
        raise ValueError("la variante B no conserva el costo de la comunidad")
    br.to_csv(comun.OUT / "P4_b_recalibrado.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(br.round(2).to_string(index=False), flush=True)
    comun.escribe_json("b_recalibrado.json", {
        "orden": nombres,
        "b_tesis": [b_hoy[n] for n in nombres],
        "A": br.b_A_irradiancia_medida.tolist(),
        "A0": br.b_A0_irradiancia_medida_225.tolist(),
        "B": br.b_B_rendimiento_medido.tolist(),
        "nota": "B es la recomendada (rendimiento medido, costo de la "
                "comunidad conservado); A y A0 usan la irradiancia de las "
                "estaciones limpiada; ver RESULTADOS.md"})

    cif = []
    for i, n in enumerate(nombres):
        s = comun.SIGLA[n]
        r = est.iloc[i]
        b = br.iloc[i]
        cif += [
            (f"P4__{s}__dias_validos_estacion", int(r.dias_validos), "días",
             "días con noche oscura y horas de 6 a 18 completas"),
            (f"P4__{s}__dias_noche_no_oscura", int(r.dias_noche_no_oscura),
             "días", "días descartados por la noche con irradiancia (p90 > 20 W/m²)"),
            (f"P4__{s}__H_estacional", float(r.H_estacional), "kWh/m²/día",
             "irradiación diaria media estacional, limpia"),
            (f"P4__{s}__H_mediana", float(r.H_mediana), "kWh/m²/día",
             "mediana de la irradiación diaria, limpia"),
            (f"P4__{s}__PR_mediana", float(r.PR_mediana), "adimensional",
             "cociente de desempeño mediano (generación/17,55)/H"),
            (f"P4__{s}__rendimiento", float(b.rendimiento_kWh_kWp_ano),
             "kWh/kWp/año", "factor de capacidad del canon × 8 760"),
            (f"P4__{s}__b_tesis", float(b.b_tesis), "COP/kWh",
             "b_j de la tesis (CAL-6, irradiancia supuesta 4,2)"),
            (f"P4__{s}__b_A", float(b.b_A_irradiancia_medida), "COP/kWh",
             "CAL-6 con la irradiancia medida"),
            (f"P4__{s}__b_A0", float(b.b_A0_irradiancia_medida_225), "COP/kWh",
             "CAL-6 con la irradiancia medida y 225 en las cinco"),
            (f"P4__{s}__b_B", float(b.b_B_rendimiento_medido), "COP/kWh",
             "b_j ∝ 1/rendimiento medido, costo de la comunidad conservado (recomendada)"),
            (f"P4__{s}__b_C_ilustrativa", float(b.b_C_capex_proyecto), "COP/kWh",
             "CAPEX del proyecto (10⁶ COP/kWp, 25 años, sin O&M ni tasa); no citable"),
        ]
    cif.append(("P4__K_B", K, "COP/kWp/año",
                "numerador común de la variante B, media de b_j·Y_j de hoy"))
    comun.escribe_cifras("P4", cif)
    print(f"P4 terminado en {time.time() - t0:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
