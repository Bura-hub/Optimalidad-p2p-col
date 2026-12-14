"""P8a (T3 de la auditoría del modelo original): las condiciones de reposo con
kappa.

Actividad 1.1. Hallazgo N3 de
`reformateo/documento/revision_tesis_2026-10-24/auditoria_modelo_original.md`:
las condiciones de reposo de la forma cerrada comparan lo que recibe cada
comprador, q_i (`core/reposo_mercado._estados_reposo`, l. 683-689: los de T no
reciben más que los de N y los de F no menos), cuando la aptitud exacta de la
dinámica con sigma~ = 0 es F_i = -q_i·kappa_i, con

    kappa_i = phi* / (pi_i + 1) + beta_ef,

phi* el piso del juego (el coeficiente del término de pago), pi_i el precio del
comprador en el estado y beta_ef el de la forma de la competencia: beta en
«aggregate» (el defecto de la tesis) y (I - 1)·beta en «matlab» (la línea
activa de JoinFinal.m). Las condiciones exactas son q_T kappa_T <= q_N kappa_N
y q_F kappa_F >= q_N kappa_N.

Qué hace. En las 6 144 horas de los 13 casos (almacén `agentes`, huella
comprobada), reconstruye las entradas de cada hora (sobrante, faltante, techo,
piso y el b de la tesis), comprueba que `resuelve_reposo` da la energía, el
régimen y los precios del almacén (`horas`), y enumera los estados (T, N, F)
con las dos condiciones: la de la forma cerrada y la de kappa, con beta en
{0; 0,1; 1} y las dos formas. Cuenta las horas en que cambia el conjunto de
reposos y las que cambian el estado publicado (precios o reparto; la energía
no puede cambiar: la fija el paso 1), y cruza con las 22 horas fuera de M-A2
(P3_horas.csv). Usa las funciones privadas del núcleo SOLO PARA LEER
(`_sirve`, `_elige_paso3`, `_regla_saturacion`, `_llenado_por_niveles`,
`_mismo_estado`, `despacho_competitivo`, `presupuesto_precios`); no cambia el
núcleo. Las horas «cuantal» se juzgan con su familia cerrada (μ = 0).

Salida (solo en SALIDAS_SERVIDOR/parametros_modelo_base_2026-10-24/):
  P8a_kappa_por_caso.csv, P8a_kappa_horas_cambian.csv, cifras_P8a.csv.

Uso:  .venv/Scripts/python.exe -u reformateo/documento/scripts/parametros_modelo_base/p8_kappa_reposo.py
"""
from __future__ import annotations

import itertools
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from core import reposo_mercado as rm  # noqa: E402

BETAS = (0.0, 0.1, 1.0)
FORMAS = ("aggregate", "matlab")


def estados(E, d, techo, piso, S, *, q_fijo, beta_ef=None):
    """Como `rm._estados_reposo`; con `beta_ef` None, las condiciones de la
    forma cerrada; con un número, las de kappa."""
    I = d.size
    tol_q = rm.TOL_ENERGIA_REL * max(1.0, E)
    hallados = []
    for asignacion in itertools.product((0, 1, 2), repeat=I):
        a = np.array(asignacion)
        N = np.flatnonzero(a == 1)
        F = np.flatnonzero(a == 2)
        if N.size == 0:
            continue
        T = np.flatnonzero(a == 0)
        ell = (S - float(techo[T].sum()) - F.size * piso) / N.size
        tope = float(techo[N].min())
        if ell < piso - rm.TOL_PRECIO or ell > tope + rm.TOL_PRECIO:
            continue
        ell = min(max(ell, piso), tope)
        z = techo.copy()
        z[N] = ell
        z[F] = piso
        q = rm._sirve(E, d, z) if q_fijo is None else q_fijo
        qN = q[N]
        if float(qN.max() - qN.min()) > tol_q:
            continue
        nivel = float(qN.min())
        if beta_ef is None:
            if T.size and np.any(q[T] > nivel + tol_q):
                continue
            if F.size and np.any(q[F] < nivel - tol_q):
                continue
        else:
            kap = piso / (z + 1.0) + beta_ef
            kN = float(kap[N[0]])
            if T.size and np.any(q[T] * kap[T] > nivel * kN + tol_q * kN):
                continue
            if F.size and np.any(q[F] * kap[F] < nivel * kN - tol_q * kN):
                continue
        est = dict(T=T, N=N, F=F, ell=float(ell), z=z, q=q.copy())
        for k, h in enumerate(hallados):
            if rm._mismo_estado(est, h, tol_q):
                if h["F"].size and not F.size:
                    hallados[k] = est
                break
        else:
            hallados.append(est)
    return hallados


def publicado(E, da, ta, piso, S, ests, cortos):
    """El estado que publica la forma cerrada con esta lista de reposos
    (pasos 3, 5 y 6 de `resuelve_reposo`), y si la regla cae en un reposo."""
    tol_q = rm.TOL_ENERGIA_REL * max(1.0, E)
    if cortos:
        qa = da.copy()
        z, _, _ = rm._regla_saturacion(qa, ta, piso, S, tol_q)
        dentro = (not ests) or any(rm._mismo_estado(dict(z=z, q=qa), h, tol_q)
                                   for h in ests)
        return z, qa, "compradores_cortos", dentro
    p3 = [h for h in ests if not h["F"].size]
    if p3:
        el = rm._elige_paso3(p3)
        return el["z"], el["q"], "paso3", True
    llen = rm._llenado_por_niveles(da, E)
    z, _, _ = rm._regla_saturacion(llen, ta, piso, S, tol_q)
    qa = rm._sirve(E, da, z)
    dentro = (not ests) or any(rm._mismo_estado(dict(z=z, q=qa), h, tol_q)
                               for h in ests)
    return z, qa, "suma_no_cabe", dentro


def mismos(a, b, tol_q):
    if len(a) != len(b):
        return False
    return all(any(rm._mismo_estado(x, y, tol_q) for y in b) for x in a)


def main() -> int:
    t0 = time.time()
    print(f"P8a: reposos con kappa; entorno {comun.entorno()}", flush=True)
    fuera = pd.read_csv(comun.OUT / "P3_horas.csv")
    fuera = fuera[(fuera.medicion == "M-A2") & fuera.llega & ~fuera.dentro]
    fuera_set = {(r.caso, r.fecha) for r in fuera.itertuples()}
    if len(fuera_set) != 22:
        raise ValueError(f"{len(fuera_set)} horas fuera de M-A2, no 22")
    filas, cambian = [], []
    for caso in comun.CASOS:
        ag = comun.tabla_almacen(caso, "agentes")
        hs = comun.tabla_almacen(caso, "horas").set_index("hora")
        nombres = list(dict.fromkeys(ag.agente))
        b = comun.b_tesis(nombres)

        def mat(col):
            return ag.pivot(index="agente", columns="hora",
                            values=col).loc[nombres].to_numpy(np.float64)
        S_, D_, T_, P_ = mat("sobrante"), mat("faltante"), mat("techo"), mat("piso")
        fechas = ag.drop_duplicates("hora").set_index("hora").fecha
        cuenta = {(beta, forma): dict(conjunto=0, publicado=0, regla_fuera=0,
                                      dq_max=0.0, dp_max=0.0)
                  for beta in BETAS for forma in FORMAS}
        n_eval = n_rep = 0
        for k in range(S_.shape[1]):
            s, d = S_[:, k], D_[:, k]
            if not (s > 0).any() or not (d > 0).any():
                continue
            rep = rm.resuelve_reposo(s, d, b, T_[:, k], P_[:, k],
                                     mu_cuantal=1.0)
            h = hs.loc[k]
            if rep.regimen != h.regimen:
                raise ValueError(f"{caso} hora {k}: régimen {rep.regimen} "
                                 f"frente al almacén {h.regimen}")
            if rep.regimen in ("sin_mercado", "sin_ganancia"):
                continue
            if abs(rep.E - float(h.volumen)) > 1e-4 * max(1.0, rep.E):
                raise ValueError(f"{caso} hora {k}: E {rep.E} frente a "
                                 f"{h.volumen}")
            n_rep += 1
            p1 = rm.despacho_competitivo(s, d, T_[:, k], P_[:, k], "piso")
            dentro = np.asarray(p1.dentro, int)
            pueden = np.asarray(p1.pueden_vender, int)
            if dentro.size < 2:
                continue
            piso = p1.piso
            da, ta = d[dentro], T_[dentro, k]
            sa = s[pueden]
            E = float(min(sa.sum(), da.sum()))
            S = rm.presupuesto_precios(ta, piso, modo="sigma")
            cortos = sa.sum() > da.sum()
            qf = da.copy() if cortos else None
            tol_q = rm.TOL_ENERGIA_REL * max(1.0, E)
            e0 = estados(E, da, ta, piso, S, q_fijo=qf)
            z0, q0, rama, _ = publicado(E, da, ta, piso, S, e0, cortos)
            # Con la rama cuantal apagada, el publicado de la forma cerrada
            # es el de `resuelve_reposo` con mu = 0: se comprueba.
            r0 = rm.resuelve_reposo(s, d, b, T_[:, k], P_[:, k],
                                    mu_cuantal=0.0)
            if (np.max(np.abs(r0.pi_reposo[dentro] - z0)) > 1e-6
                    or np.max(np.abs(r0.q[dentro] - q0)) > 1e-6 * max(1, E)):
                raise ValueError(f"{caso} hora {k}: la réplica de la "
                                 f"enumeración no da el estado del núcleo")
            n_eval += 1
            fecha = pd.Timestamp(fechas.loc[k]).strftime("%Y-%m-%d %H:%M")
            for beta in BETAS:
                for forma in FORMAS:
                    bef = beta if forma == "aggregate" else (dentro.size - 1) * beta
                    ek = estados(E, da, ta, piso, S, q_fijo=qf, beta_ef=bef)
                    zk, qk, _, dentro_k = publicado(E, da, ta, piso, S, ek, cortos)
                    c = cuenta[(beta, forma)]
                    cambia_conj = not mismos(e0, ek, tol_q)
                    dq = float(np.max(np.abs(qk - q0)))
                    dp = float(np.max(np.abs(zk - z0)))
                    cambia_pub = dq > tol_q or dp > 10 * rm.TOL_PRECIO
                    c["conjunto"] += cambia_conj
                    c["publicado"] += cambia_pub
                    c["regla_fuera"] += (not dentro_k)
                    c["dq_max"] = max(c["dq_max"], dq / E)
                    c["dp_max"] = max(c["dp_max"], dp)
                    if cambia_conj or cambia_pub or not dentro_k:
                        cambian.append(dict(
                            caso=caso, hora=k, fecha=fecha, regimen=h.regimen,
                            regimen_cerrado=h.regimen_cerrado, rama=rama,
                            beta=beta, forma=forma, n_reposos=len(e0),
                            n_reposos_kappa=len(ek), cambia_conjunto=cambia_conj,
                            cambia_publicado=cambia_pub,
                            regla_fuera_de_reposos_kappa=not dentro_k,
                            dq_rel=dq / E, dp=dp, E=E,
                            fuera_MA2=(caso, fecha) in fuera_set))
        for (beta, forma), c in cuenta.items():
            filas.append(dict(caso=caso, beta=beta, forma=forma,
                              horas_con_mercado=n_rep,
                              horas_varios_compradores=n_eval, **c))
        print(f"  {caso:5} {n_rep} horas con mercado, {n_eval} con dos o más "
              f"compradores; cambia el publicado (beta 0,1 aggregate / matlab): "
              f"{cuenta[(0.1, 'aggregate')]['publicado']} / "
              f"{cuenta[(0.1, 'matlab')]['publicado']}; con beta 0: "
              f"{cuenta[(0.0, 'aggregate')]['publicado']}", flush=True)
    df = pd.DataFrame(filas)
    dc = pd.DataFrame(cambian)
    df.to_csv(comun.OUT / "P8a_kappa_por_caso.csv", index=False)
    dc.to_csv(comun.OUT / "P8a_kappa_horas_cambian.csv", index=False)
    tot = df.groupby(["beta", "forma"])[["horas_varios_compradores", "conjunto",
                                         "publicado", "regla_fuera"]].sum()
    tot["dq_max"] = df.groupby(["beta", "forma"]).dq_max.max()
    tot["dp_max"] = df.groupby(["beta", "forma"]).dp_max.max()
    print(tot.to_string(), flush=True)
    if len(dc):
        print("\n  horas que cambian, por régimen (beta 0,1, aggregate):")
        x = dc[(dc.beta == 0.1) & (dc.forma == "aggregate")]
        print(x.groupby("regimen")[["cambia_conjunto", "cambia_publicado",
                                    "regla_fuera_de_reposos_kappa"]].sum()
              .to_string(), flush=True)
        print(f"\n  cruce con las 22 fuera de M-A2: "
              f"{sorted(set(map(tuple, dc[dc.fuera_MA2][['caso', 'fecha', 'beta', 'forma']].values.tolist())))}",
              flush=True)
    cif = []
    for (beta, forma), r in tot.iterrows():
        pre = f"P8a__beta{beta:g}__{forma}"
        cif += [(f"{pre}__horas_varios_compradores", int(r.horas_varios_compradores),
                 "h", "horas con mercado y dos o más compradores, 13 casos"),
                (f"{pre}__horas_cambia_conjunto", int(r.conjunto), "h",
                 "horas en que cambia el conjunto de reposos con kappa"),
                (f"{pre}__horas_cambia_publicado", int(r.publicado), "h",
                 "horas en que cambia el estado publicado"),
                (f"{pre}__horas_regla_fuera", int(r.regla_fuera), "h",
                 "horas con la regla declarada fuera de los reposos con kappa"),
                (f"{pre}__dq_rel_max", float(r.dq_max), "fracción de E",
                 "mayor cambio del reparto"),
                (f"{pre}__dp_max", float(r.dp_max), "COP/kWh",
                 "mayor cambio de precio")]
    cif.append(("P8a__cruce_fuera_MA2", int(dc.fuera_MA2.sum()) if len(dc) else 0,
                "filas", "filas (hora, beta, forma) que cambian y están entre las 22 fuera de M-A2"))
    comun.escribe_cifras("P8a", cif)
    print(f"P8a terminado en {time.time() - t0:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
