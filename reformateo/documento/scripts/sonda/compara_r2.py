"""
R2 frente a la matriz canonica, hora a hora (20-dic-2026). Act 1.1.

La medicion de R2 (las condiciones exactas de estado del paso 4b,
`condiciones_estado="exactas"` de `core/reposo_mercado.py`) corre los trece
casos de la matriz con R2 encendida. Este guion compara cada caso con la
matriz canonica (`SALIDAS_SERVIDOR/entrega_matriz_reposo_2026-09-19/
SALIDAS_SERVIDOR/matriz_reposo`) hora a hora.

`compara_matriz_reposo.py --por-hora` no basta: mira solo el regimen y los
kWh por pareja, y R2 puede mover precios sin mover energia (en E0 2025-07-23
13:00 el reparto queda igual y cambian los precios). Aqui una hora CAMBIA si
difiere, al bit del almacen (float32), en alguna de estas cosas:

  regimen             la tabla de horas
  volumen             (kWh) la tabla de horas
  kwh por comprador   (kWh) suma de `kwh` de los flujos por comprador
  precio del reposo   (COP/kWh) `precio_reposo` de los flujos, por comprador
  pago por comprador  (COP) suma de `valor` de los flujos por comprador
  precio uniforme     (COP/kWh) la tabla de horas
  beneficio P2P       (COP) la tabla `escenarios`, escenario «P2P», de la hora

Antes, como en `compara_matriz_reposo.horas_distintas`, se apartan las horas
con alguna ENTRADA distinta (sobrante, faltante, techo, piso o papel de algun
agente): esas no son comparables por R2 y se cuentan aparte. Si hay alguna,
la diferencia no es de R2 sino del codigo o de los datos (por eso la accion
`matriz_r2` corre tambien un control con R2 apagada).

Escribe en --salida:
  r2_horas.csv     una fila por (caso, hora) que cambia, con los valores de
                   las dos corridas y sus diferencias (r2 - canon);
  r2_resumen.csv   una fila por caso: horas comparables, horas con otra
                   entrada, horas que cambian (y de ellas, con otro regimen,
                   con otra energia y solo con otros precios), la energia, el
                   pago y el beneficio P2P de las dos y su diferencia, y las
                   transiciones de regimen.
Las brechas de comunidad frente a C1 a C4 las da `compara_matriz_reposo.py`
(la accion la corre con --vieja la canonica y --nueva la de R2).

NO FINITOS. Se exige que sean finitos `volumen` y `precio_uniforme` de las
horas resueltas (columna `resuelta`), `kwh`, `valor` y `precio_reposo` de los flujos y `valor` de
los escenarios; si no, sale con 2 y dice donde. Sale con 2 si un caso no tiene
almacen en alguna de las dos raices. Es una MEDICION: con todo leido, sale
con 0 cambie lo que cambie.

Uso, desde la raiz del repositorio:
    python -u reformateo/documento/scripts/sonda/compara_r2.py \
        --canon SALIDAS_SERVIDOR/entrega_matriz_reposo_2026-09-19/SALIDAS_SERVIDOR/matriz_reposo \
        --r2 SALIDAS_SERVIDOR/r2_2026-12 --salida SALIDAS_SERVIDOR/r2_2026-12/compara
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
for p in (RAIZ, AQUI):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import compara_matriz_reposo as CMR  # noqa: E402

CASOS = ("E0", "E1", "E2", "E3", "E4", "E5", "P1", "P2", "K1", "I1", "N1",
         "CV2", "SINU")


class DatosNoFinitos(ValueError):
    """Un almacen trae valores no finitos en lo que se compara."""


def _exige_finito(nombre: str, serie: pd.Series) -> pd.Series:
    x = pd.to_numeric(serie, errors="raise").astype(float)
    malos = ~np.isfinite(x.to_numpy())
    if malos.any():
        raise DatosNoFinitos(f"{nombre}: {int(malos.sum())} valores no "
                             f"finitos")
    return x


def _dif(a: float, b: float) -> float:
    """b - a, con las horas sin mercado (volumen y precio vacios en la tabla
    de horas) bien contadas: vacio en las dos es 0; vacio en una sola es una
    diferencia, infinita."""
    na, nb = np.isnan(a), np.isnan(b)
    if na and nb:
        return 0.0
    if na or nb:
        return float("inf")
    return float(b - a)


def por_hora(t: dict, etiqueta: str) -> tuple:
    """(horas, compradores, p2p): las magnitudes de la corrida por hora, por
    (hora, comprador) y el beneficio P2P por hora."""
    h = t["horas"].copy()
    h["regimen"] = h["regimen"].where(h["regimen"].notna(), "").astype(str)
    # Solo las horas resueltas tienen volumen y precios; las demas (sin
    # mercado, tambien las del regimen «sin_mercado») los traen vacios.
    resuelta = h["resuelta"].astype(bool)
    for c in ("volumen", "precio_uniforme"):
        h[c] = pd.to_numeric(h[c], errors="raise").astype(float)
        _exige_finito(f"{etiqueta} horas.{c}", h.loc[resuelta, c])
    horas = h.set_index("hora")[["fecha", "regimen", "volumen",
                                 "precio_uniforme"]]
    f = t["flujos"].copy()
    for c in ("kwh", "valor", "precio_reposo"):
        f[c] = _exige_finito(f"{etiqueta} flujos.{c}", f[c])
    f["comprador"] = f["comprador"].astype(str)
    g = f.groupby(["hora", "comprador"])
    comp = pd.DataFrame(dict(kwh=g["kwh"].sum(), pago=g["valor"].sum(),
                             precio_reposo=g["precio_reposo"].max(),
                             precio_reposo_min=g["precio_reposo"].min()))
    # Un comprador tiene un solo precio del reposo en la hora; si sus flujos
    # traen dos, el almacen no es el que se espera y se dice.
    if (comp["precio_reposo"] != comp["precio_reposo_min"]).any():
        raise ValueError(f"{etiqueta}: algun comprador tiene dos precios del "
                         f"reposo en la misma hora")
    comp = comp.drop(columns="precio_reposo_min")
    e = t["escenarios"]
    e = e[e["escenario"].astype(str) == "P2P"].copy()
    e["valor"] = _exige_finito(f"{etiqueta} escenarios.valor (P2P)",
                               e["valor"])
    p2p = e.groupby("hora")["valor"].sum()
    return horas, comp, p2p


def compara_caso(caso: str, canon: dict, r2: dict) -> tuple:
    """(filas por hora que cambia, fila de resumen) de un caso."""
    entradas, _ = CMR.horas_distintas(canon, r2)
    otra_entrada = set(int(x) for x in entradas["hora"])
    hc, cc, pc = por_hora(canon, f"{caso} canon")
    hr, cr, pr = por_hora(r2, f"{caso} r2")
    if set(hc.index) != set(hr.index):
        raise ValueError(f"{caso}: las dos corridas no tienen las mismas "
                         f"horas ({len(hc)} frente a {len(hr)})")
    comp = cc.join(cr, how="outer", lsuffix="_c", rsuffix="_r")
    # Un comprador sin flujo en un lado recibio 0 y pago 0; su precio del
    # reposo no esta en el almacen y no se compara (queda NaN en los dos o en
    # uno: se marca aparte, no se rellena).
    for c in ("kwh", "pago"):
        comp[f"{c}_c"] = comp[f"{c}_c"].fillna(0.0)
        comp[f"{c}_r"] = comp[f"{c}_r"].fillna(0.0)
    comp["d_kwh"] = comp["kwh_r"] - comp["kwh_c"]
    comp["d_pago"] = comp["pago_r"] - comp["pago_c"]
    solo_un_lado = comp["precio_reposo_c"].isna() != comp["precio_reposo_r"].isna()
    comp["d_precio"] = (comp["precio_reposo_r"] - comp["precio_reposo_c"]) \
        .where(~(comp["precio_reposo_c"].isna() & comp["precio_reposo_r"].isna()),
               0.0)
    gh = comp.groupby(level="hora")
    agg = pd.DataFrame(dict(
        kwh_movida=0.5 * gh["d_kwh"].apply(lambda s: float(np.abs(s).sum())),
        max_dif_kwh_comprador=gh["d_kwh"].apply(
            lambda s: float(np.abs(s).max())),
        max_dif_precio_reposo=gh["d_precio"].apply(
            lambda s: float(np.nanmax(np.abs(s))) if s.notna().any() else 0.0),
        precio_solo_en_un_lado=solo_un_lado.groupby(level="hora").any(),
        pago_canon=gh["pago_c"].sum(), pago_r2=gh["pago_r"].sum(),
        max_dif_pago_comprador=gh["d_pago"].apply(
            lambda s: float(np.abs(s).max()))))
    filas = []
    horas = sorted(hc.index)
    cuenta = dict(cambian=0, otro_regimen=0, otra_energia=0, solo_precios=0)
    trans = {}
    for h in horas:
        if int(h) in otra_entrada:
            continue
        a, b = hc.loc[h], hr.loc[h]
        ag = agg.loc[h] if h in agg.index else None
        p_c = float(pc.get(h, 0.0))
        p_r = float(pr.get(h, 0.0))
        movida = float(ag["kwh_movida"]) if ag is not None else 0.0
        d_kwh = float(ag["max_dif_kwh_comprador"]) if ag is not None else 0.0
        d_pre = float(ag["max_dif_precio_reposo"]) if ag is not None else 0.0
        un_lado = bool(ag["precio_solo_en_un_lado"]) if ag is not None else False
        d_pago = (float(ag["max_dif_pago_comprador"]) if ag is not None
                  else 0.0)
        d_vol = _dif(float(a["volumen"]), float(b["volumen"]))
        d_pu = _dif(float(a["precio_uniforme"]), float(b["precio_uniforme"]))
        otro_reg = a["regimen"] != b["regimen"]
        otra_e = d_vol != 0.0 or d_kwh != 0.0
        otros_p = d_pre != 0.0 or un_lado or d_pu != 0.0 or d_pago != 0.0 \
            or p_r != p_c
        if not (otro_reg or otra_e or otros_p):
            continue
        cuenta["cambian"] += 1
        cuenta["otro_regimen"] += int(otro_reg)
        cuenta["otra_energia"] += int(otra_e)
        cuenta["solo_precios"] += int(otros_p and not otra_e
                                      and not otro_reg)
        clave = f"{a['regimen']}->{b['regimen']}"
        trans[clave] = trans.get(clave, 0) + 1
        filas.append(dict(
            caso=caso, hora=int(h), fecha=str(a["fecha"]),
            regimen_canon=a["regimen"], regimen_r2=b["regimen"],
            volumen_canon=float(a["volumen"]), volumen_r2=float(b["volumen"]),
            dif_volumen=d_vol, kwh_movida=movida,
            max_dif_kwh_comprador=d_kwh,
            max_dif_precio_reposo=d_pre, precio_solo_en_un_lado=un_lado,
            precio_uniforme_canon=float(a["precio_uniforme"]),
            precio_uniforme_r2=float(b["precio_uniforme"]),
            dif_precio_uniforme=d_pu,
            pago_canon=float(ag["pago_canon"]) if ag is not None else 0.0,
            pago_r2=float(ag["pago_r2"]) if ag is not None else 0.0,
            max_dif_pago_comprador=d_pago,
            beneficio_P2P_canon=p_c, beneficio_P2P_r2=p_r,
            dif_beneficio_P2P=p_r - p_c))
    resumen = dict(
        caso=caso, horas=len(horas),
        horas_otra_entrada=len(otra_entrada),
        horas_comparables=len(horas) - len(otra_entrada),
        **{f"horas_{k}": v for k, v in cuenta.items()},
        kwh_canon=float(hc["volumen"].sum()),
        kwh_r2=float(hr["volumen"].sum()),
        pago_canon=float(cc["pago"].sum()), pago_r2=float(cr["pago"].sum()),
        beneficio_P2P_canon=float(pc.sum()),
        beneficio_P2P_r2=float(pr.sum()),
        transiciones="; ".join(f"{k}: {v}" for k, v in sorted(trans.items())))
    resumen["dif_kwh"] = resumen["kwh_r2"] - resumen["kwh_canon"]
    resumen["dif_pago"] = resumen["pago_r2"] - resumen["pago_canon"]
    resumen["dif_beneficio_P2P"] = (resumen["beneficio_P2P_r2"]
                                    - resumen["beneficio_P2P_canon"])
    return filas, resumen


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="R2 frente a la matriz "
                                             "canonica, hora a hora.")
    ap.add_argument("--canon", required=True,
                    help="raiz de la matriz canonica (una carpeta por caso)")
    ap.add_argument("--r2", required=True,
                    help="raiz de la matriz con R2 (una carpeta por caso)")
    ap.add_argument("--salida", required=True, help="carpeta de salida")
    ap.add_argument("--casos", nargs="*", default=list(CASOS))
    ap.add_argument("--cobertura", default="m1")
    a = ap.parse_args(argv)
    faltan = [f"{raiz}/{c}" for c in a.casos for raiz in (a.canon, a.r2)
              if not (CMR.carpeta(raiz, c) / a.cobertura).is_dir()]
    if faltan:
        print(f"  falta el almacen de: {faltan}", file=sys.stderr)
        return 2
    todas, resumenes = [], []
    try:
        for c in a.casos:
            filas, res = compara_caso(c, CMR.carga(a.canon, c, a.cobertura),
                                      CMR.carga(a.r2, c, a.cobertura))
            todas.extend(filas)
            resumenes.append(res)
            print(f"  {c}: {res['horas_cambian']} horas cambian de "
                  f"{res['horas_comparables']} comparables "
                  f"({res['horas_otra_entrada']} con otra entrada); "
                  f"otro regimen {res['horas_otro_regimen']}, otra energia "
                  f"{res['horas_otra_energia']}, solo precios "
                  f"{res['horas_solo_precios']}; dif. energia "
                  f"{res['dif_kwh']:.6g} kWh, pago {res['dif_pago']:.6g} COP, "
                  f"beneficio P2P {res['dif_beneficio_P2P']:.6g} COP; "
                  f"{res['transiciones'] or 'sin transiciones'}", flush=True)
    except DatosNoFinitos as e:
        print(f"  NO FINITOS: {e}", file=sys.stderr)
        return 2
    sal = Path(a.salida)
    sal.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(todas).to_csv(sal / "r2_horas.csv", index=False)
    pd.DataFrame(resumenes).to_csv(sal / "r2_resumen.csv", index=False)
    print(f"  escrito: {sal / 'r2_horas.csv'} ({len(todas)} filas) y "
          f"{sal / 'r2_resumen.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
