"""P3 (T1 local de la auditoría del modelo original): piso frente a b_j en la
validación ampliada.

Actividades 1.1 y 4.2. Hallazgo N2 de
`reformateo/documento/revision_tesis_2026-10-24/auditoria_modelo_original.md`:
en las horas «un comprador» la dinámica sale de la forma cerrada si y solo si
el piso del juego queda bajo el b_j de los vendedores que despachan, porque el
arnés de la validación usa el costo nivelado en la ec. (16) (cobertura del
costo) y la forma cerrada no la impone (N1). CANON §14.33 dice que el
mecanismo «no se midió aparte» (VA-2).

Qué hace. Lee `validacion_ampliada_2026-10-06/m_a2.json` (grupo e1/VA de
HUELLAS.csv, huella comprobada) y toma las 141 horas con veredicto. Para cada
una:
  - «dentro» con el criterio fijado de antemano (CANON §14.33): en teq 80 Y en
    teq 160, max|q - q_cerrada| <= 1 % de E y max|p - p_cerrada| <= 0,5
    COP/kWh. «No llega» (sin teq 160) cuenta como no dentro. Se comprueba que
    salen 99 dentro, 22 fuera y 20 sin llegar, y el desglose por régimen de la
    tabla 1 de §14.33;
  - los vendedores que despachan en la forma cerrada (sj > 0) y su b_j (el de
    la tesis, el mismo que usa el arnés: `get_b_for_real_data`);
  - clase A, la de la auditoría: piso del juego < max b_j de los que
    despachan («bajo b»); se marcan aparte las horas con min b <= piso < max b;
  - clase B, la de la ec. (16) en la forma cerrada: algún vendedor despachado
    cobra en promedio menos que su b_j (precio medio liquidado de la hora,
    sum_i min(p_u, techo_i) q_i / E, que con el emparejamiento de rango uno es
    el de todos los vendedores);
  - la tabla de contingencia de cada clase frente a «dentro» y su prueba
    exacta de Fisher (bilateral), en las 141 horas, sin las 20 que no llegan,
    por régimen y en el subconjunto de un comprador;
  - como contraste, las horas de un comprador de M-A2 y de M-A2X
    (`dinamica_extrema_2026-10-07/m_a2x.json`, grupo e1/DX), con el mismo
    criterio, que es la tabla 3.4 de la auditoría.

Salida (solo en SALIDAS_SERVIDOR/parametros_modelo_base_2026-10-24/):
  P3_horas.csv (una fila por hora), P3_contingencia.csv, cifras_P3.csv.

Uso:  .venv/Scripts/python.exe -u reformateo/documento/scripts/parametros_modelo_base/p3_validacion_piso_b.py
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
from scipy.stats import fisher_exact  # noqa: E402

VA = comun.SALIDAS / "validacion_ampliada_2026-10-06" / "m_a2.json"
DX = comun.SALIDAS / "dinamica_extrema_2026-10-07" / "m_a2x.json"
TOL_SJ = 1e-9          # kWh: vendedor que despacha en la forma cerrada
TOL_P = 1e-6           # COP/kWh: holgura de redondeo en la comparación con b

# Tabla 1 de CANON §14.33: (hechas, dentro, no llegan, fuera) por régimen.
TABLA1 = {"cuantal": (27, 23, 0, 4), "compradores_cortos": (20, 12, 6, 2),
          "excluidos": (16, 13, 0, 3), "un_comprador": (17, 12, 0, 5),
          "suma_no_cabe": (11, 4, 6, 1), "interiores": (40, 31, 3, 6),
          "topados": (10, 4, 5, 1)}


def _dentro(v: dict, corte: str):
    d = v.get(corte) or {}
    if not d.get("hay"):
        return None
    return bool(d.get("dentro"))


def horas(ruta: Path, medicion: str) -> pd.DataFrame:
    comun.lee_verificado(ruta)
    corridas = json.loads(ruta.read_text(encoding="utf-8"))
    filas = []
    for x in corridas:
        ver = x.get("veredicto") or {}
        if not ver:
            continue
        v = ver["cerrada"]
        d80, d160 = _dentro(v, "teq80"), _dentro(v, "teq160")
        cer = x["cerrada"]["cerrada"]
        vend = list(x["vend"])
        sj = np.asarray(cer["sj"], float)
        q = np.asarray(cer["q"], float)
        techo = np.asarray(x["techo"], float)
        E = float(cer["E"])
        b = comun.b_tesis(vend)
        desp = sj > TOL_SJ
        if not desp.any():
            raise ValueError(f"{x['spec']['caso']} {x['spec']['fecha']}: "
                             f"ningún vendedor despacha en la forma cerrada")
        piso = float(cer["piso"])
        p_u = float(cer["p_u"])
        p_liq = np.minimum(p_u, techo)
        p_medio = float(np.dot(p_liq, q) / E)
        bmax, bmin = float(b[desp].max()), float(b[desp].min())
        filas.append(dict(
            medicion=medicion, caso=x["spec"]["caso"], fecha=x["spec"]["fecha"],
            regimen=x["spec"]["grupo"], E=E, piso_juego=piso, p_u=p_u,
            p_medio_vendedor=p_medio, n_despachan=int(desp.sum()),
            despachan=";".join(comun.SIGLA[n] for n, s in zip(vend, desp) if s),
            b_min_despachan=bmin, b_max_despachan=bmax,
            piso_bajo_b=piso < bmax - TOL_P,
            piso_entre_b=(bmin - TOL_P <= piso < bmax - TOL_P),
            cobertura_violada=bool(np.any(p_medio < b[desp] - TOL_P)),
            llega=d160 is not None, dentro80=d80, dentro160=d160,
            dentro=bool(d80 and d160),
            dp160=(v.get("teq160") or {}).get("dp"),
            dq160=(v.get("teq160") or {}).get("dq")))
    return pd.DataFrame(filas)


def contingencia(df: pd.DataFrame, clase: str, nombre: str) -> dict:
    a = int(((df[clase]) & (df.dentro)).sum())
    b_ = int(((df[clase]) & (~df.dentro)).sum())
    c = int(((~df[clase]) & (df.dentro)).sum())
    d = int(((~df[clase]) & (~df.dentro)).sum())
    if (a + b_) and (c + d):
        orr, p = fisher_exact([[a, b_], [c, d]], alternative="two-sided")
    else:
        orr, p = float("nan"), float("nan")
    return dict(conjunto=nombre, clase=clase, n=len(df),
                clase_dentro=a, clase_no_dentro=b_,
                resto_dentro=c, resto_no_dentro=d,
                odds_ratio=float(orr), p_fisher=float(p))


def main() -> int:
    t0 = time.time()
    print(f"P3: piso frente a b_j en M-A2; entorno {comun.entorno()}", flush=True)
    va = horas(VA, "M-A2")
    # Compuertas de §14.33.
    if len(va) != 141:
        raise ValueError(f"{len(va)} horas con veredicto, no 141")
    tot = (int(va.dentro.sum()), int((~va.llega).sum()),
           int((va.llega & ~va.dentro).sum()))
    if tot != (99, 20, 22):
        raise ValueError(f"dentro, no llegan, fuera = {tot}, no (99, 20, 22)")
    for reg, (h, de, nl, fu) in TABLA1.items():
        g = va[va.regimen == reg]
        got = (len(g), int(g.dentro.sum()), int((~g.llega).sum()),
               int((g.llega & ~g.dentro).sum()))
        if got != (h, de, nl, fu):
            raise ValueError(f"{reg}: {got} frente a la tabla 1 {h, de, nl, fu}")
    print("  compuerta: 141 horas, 99 dentro, 22 fuera, 20 sin llegar, y la "
          "tabla 1 de §14.33 por régimen", flush=True)

    conj = []
    llegan = va[va.llega]
    for clase in ("piso_bajo_b", "cobertura_violada"):
        conj.append(contingencia(va, clase, "M-A2, 141 horas"))
        conj.append(contingencia(llegan, clase, "M-A2, 121 que llegan a teq 160"))
        for reg in TABLA1:
            g = va[va.regimen == reg]
            conj.append(contingencia(g, clase, f"M-A2, {reg}"))
        resto = va[va.regimen != "un_comprador"]
        conj.append(contingencia(resto, clase, "M-A2, sin un comprador"))
    dx = horas(DX, "M-A2X")
    uno = pd.concat([va[va.regimen == "un_comprador"],
                     dx[(dx.regimen == "un_comprador") & dx.llega]],
                    ignore_index=True)
    for clase in ("piso_bajo_b", "cobertura_violada"):
        conj.append(contingencia(uno, clase,
                                 "un comprador, M-A2 + M-A2X que llegan"))
    ct = pd.DataFrame(conj)
    pd.concat([va, dx], ignore_index=True).to_csv(comun.OUT / "P3_horas.csv",
                                                  index=False)
    ct.to_csv(comun.OUT / "P3_contingencia.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(ct.to_string(index=False), flush=True)
    print(f"\n  horas con min b <= piso < max b (ambiguas): "
          f"{int(va.piso_entre_b.sum())}", flush=True)
    print("\n  piso del juego por clase y veredicto (M-A2):")
    print(va.groupby(["piso_bajo_b", "dentro"]).piso_juego
          .agg(["count", "min", "max"]).round(2).to_string(), flush=True)
    print("\n  un comprador, M-A2 + M-A2X, ordenadas por piso:")
    print(uno.sort_values("piso_juego")[["medicion", "caso", "fecha",
                                         "piso_juego", "b_max_despachan",
                                         "despachan", "dentro", "dp160"]]
          .to_string(index=False), flush=True)
    print("\n  M-A2 por régimen y clase A:")
    print(pd.crosstab([va.regimen, va.piso_bajo_b], va.dentro).to_string(),
          flush=True)

    cif = []
    for _, r in ct.iterrows():
        k = (r.conjunto.replace(", ", "__").replace(" ", "_")
             .replace("+", "y").replace("-", ""))
        pre = f"P3__{r.clase}__{k}"
        cif += [
            (f"{pre}__clase_dentro", r.clase_dentro, "h",
             f"{r.conjunto}: horas de la clase {r.clase} dentro"),
            (f"{pre}__clase_no_dentro", r.clase_no_dentro, "h",
             "horas de la clase no dentro (fuera o sin llegar)"),
            (f"{pre}__resto_dentro", r.resto_dentro, "h", "resto dentro"),
            (f"{pre}__resto_no_dentro", r.resto_no_dentro, "h",
             "resto no dentro"),
            (f"{pre}__p_fisher", ("" if np.isnan(r.p_fisher) else r.p_fisher),
             "p", "prueba exacta de Fisher bilateral"),
        ]
    cif.append(("P3__M-A2__n_ambiguas_min_b_piso_max_b",
                int(va.piso_entre_b.sum()), "h",
                "horas con min b_j <= piso < max b_j de los que despachan"))
    comun.escribe_cifras("P3", cif)
    print(f"P3 terminado en {time.time() - t0:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
