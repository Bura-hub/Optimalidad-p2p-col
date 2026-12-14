"""P8a, cruce: las horas fuera de M-A2 que cambian con kappa, frente a la
dinámica.

Actividad 1.1. Complemento de `p8_kappa_reposo.py`. Para cada hora fuera de
M-A2 (P3_horas.csv) que cambia con kappa (P8a_kappa_horas_cambian.csv), da el
estado publicado con las condiciones de la forma cerrada y con kappa (beta =
0,1, «aggregate», el defecto de la tesis y de la dinámica de M-A2), y el estado
de la dinámica en teq 160 (o el último punto de control) de
`validacion_ampliada_2026-10-06/m_a2.json` (huella comprobada). Dice si kappa
acerca la forma cerrada a la dinámica.

Salida: P8a_kappa_cruce.csv y cifras_P8a_cruce.csv.

Uso:  .venv/Scripts/python.exe -u reformateo/documento/scripts/parametros_modelo_base/p8_kappa_cruce.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402
import p8_kappa_reposo as K  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from core import reposo_mercado as rm  # noqa: E402

BETA, FORMA = 0.1, "aggregate"


def main() -> int:
    va = comun.SALIDAS / "validacion_ampliada_2026-10-06" / "m_a2.json"
    comun.lee_verificado(va)
    corr = {(x["spec"]["caso"], x["spec"]["fecha"]): x
            for x in json.loads(va.read_text("utf-8")) if x.get("veredicto")}
    dc = pd.read_csv(comun.OUT / "P8a_kappa_horas_cambian.csv")
    dc = dc[dc.fuera_MA2 & (dc.beta == BETA) & (dc.forma == FORMA)]
    filas = []
    for r in dc.itertuples():
        x = corr[(r.caso, r.fecha)]
        e_s = np.asarray(x["gn"], float)
        e_d = np.asarray(x["dn"], float)
        techo = np.asarray(x["techo"], float)
        piso_j = np.asarray(x["piso_j"], float)
        p1 = rm.despacho_competitivo(e_s, e_d, techo, piso_j, "piso")
        dentro = np.asarray(p1.dentro, int)
        pueden = np.asarray(p1.pueden_vender, int)
        piso = p1.piso
        da, ta = e_d[dentro], techo[dentro]
        sa = e_s[pueden]
        E = float(min(sa.sum(), da.sum()))
        S = rm.presupuesto_precios(ta, piso, modo="sigma")
        cortos = sa.sum() > da.sum()
        qf = da.copy() if cortos else None
        e0 = K.estados(E, da, ta, piso, S, q_fijo=qf)
        ek = K.estados(E, da, ta, piso, S, q_fijo=qf,
                       beta_ef=BETA if FORMA == "aggregate"
                       else (dentro.size - 1) * BETA)
        z0, q0, rama, _ = K.publicado(E, da, ta, piso, S, e0, cortos)
        zk, qk, _, dk = K.publicado(E, da, ta, piso, S, ek, cortos)
        fin = x["filas"][-1]
        pd_ = np.asarray(fin["p"], float)[dentro]
        qd = np.asarray(fin["q"], float)[dentro]
        # ¿Es el estado de la dinámica uno de los reposos? Con la tolerancia
        # floja de M-A2 (0,5 COP/kWh y 1 % de E, CANON §14.33).
        tol_p, tol_q = 0.5, 0.01 * E

        def esta(lista):
            return any(np.max(np.abs(h["z"] - pd_)) <= tol_p
                       and np.max(np.abs(h["q"] - qd)) <= tol_q for h in lista)
        filas.append(dict(
            caso=r.caso, fecha=r.fecha, regimen=r.regimen, rama=rama, E=E,
            teq_dinamica=fin["teq"], n_reposos=len(e0), n_reposos_kappa=len(ek),
            regla_en_reposos_kappa=dk,
            dinamica_es_reposo_cerrada=esta(e0),
            dinamica_es_reposo_kappa=esta(ek),
            p_cerrada=np.round(z0, 3).tolist(), p_kappa=np.round(zk, 3).tolist(),
            p_dinamica=np.round(pd_, 3).tolist(),
            q_cerrada=np.round(q0, 5).tolist(), q_kappa=np.round(qk, 5).tolist(),
            q_dinamica=np.round(qd, 5).tolist(),
            dp_cerrada_dinamica=float(np.max(np.abs(z0 - pd_))),
            dp_kappa_dinamica=float(np.max(np.abs(zk - pd_))),
            dq_cerrada_dinamica=float(np.max(np.abs(q0 - qd))),
            dq_kappa_dinamica=float(np.max(np.abs(qk - qd)))))
    df = pd.DataFrame(filas)
    df.to_csv(comun.OUT / "P8a_kappa_cruce.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30,
                           "display.max_colwidth", 60):
        print(df.to_string(index=False), flush=True)
    cif = []
    for r in df.itertuples():
        k = f"P8a_cruce__{r.caso}__{r.fecha.replace(' ', '_')}"
        cif += [(f"{k}__dinamica_es_reposo_kappa", int(r.dinamica_es_reposo_kappa),
                 "0/1", "el estado de la dinámica es uno de los reposos con kappa"),
                (f"{k}__dinamica_es_reposo_cerrada", int(r.dinamica_es_reposo_cerrada),
                 "0/1", "el estado de la dinámica es uno de los reposos de la forma cerrada"),
                (f"{k}__dp_cerrada_dinamica", r.dp_cerrada_dinamica, "COP/kWh",
                 "max|p cerrada - p dinámica| en el último punto"),
                (f"{k}__dp_kappa_dinamica", r.dp_kappa_dinamica, "COP/kWh",
                 "max|p con kappa - p dinámica|"),
                (f"{k}__dq_cerrada_dinamica", r.dq_cerrada_dinamica, "kWh",
                 "max|q cerrada - q dinámica|"),
                (f"{k}__dq_kappa_dinamica", r.dq_kappa_dinamica, "kWh",
                 "max|q con kappa - q dinámica|")]
    comun.escribe_cifras("P8a_cruce", cif)
    return 0


if __name__ == "__main__":
    sys.exit(main())
