"""EQS (K-11, 14-dic-2026): la equidad del mercado P2P frente a C4 según σ.

Actividades 3.2 y 4.1. Rehace la salvedad de equidad de C-390 («8 de 13 en
equidad lleva la salvedad de P2 y CV2 y de σ», CORRECCIONES.md), cuyo guion
(N1 a N8 de §14.39) se perdió. Solo lee; no simula.

Entradas, cada una con su sha256 comprobada contra HUELLAS.csv antes de leer:
  - la hoja `PoF_Fairness` de los 13 libros canónicos
    (entrega_matriz_reposo_2026-09-19/.../matriz_reposo/<caso>/outputs/
    resultados_comparacion.xlsx, grupos outputs/<caso>), σ del canon,
    (I − 1)/I;
  - la misma hoja de los 39 libros del barrido de σ (grupo e1/B1,
    entrega_barrido_sigma_2026-09-27/.../matriz_reposo/<caso>_sigma{0,05,1}/
    outputs/resultados_comparacion.xlsx).

Clase, la de CANON §14.6: «P2P domina» si el beneficio total del mercado P2P
es mayor que el de C4 y su Gini menor; «intercambio» si C4 es más equitativo
(Gini menor) y menos eficiente; precio de la justicia (W_P2P − W_C4)/W_P2P.

Compuertas (fallan en voz alta):
  1. con el σ del canon, la clase y los dos Gini a tres decimales reproducen la
     tabla de CANON §14.6, y el precio de la justicia a un decimal;
  2. el beneficio de C4 no cambia con σ (diferencia relativa ≤ 1e-12);
  3. el beneficio del mercado P2P cambia como mucho un 0,16 % (CANON §14.4).

Salida (en comun.OUT): EQS_equidad_sigma.csv (una fila por caso y σ),
EQS_resumen.csv (casos en que domina, por σ) y cifras_EQS.csv.

Uso:  .venv/Scripts/python.exe -u corre_local.py SALIDA equidad_por_sigma.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

import pandas as pd  # noqa: E402

BARRIDO = (comun.SALIDAS / "entrega_barrido_sigma_2026-09-27" / "SALIDAS_SERVIDOR"
           / "matriz_reposo")
SIGMAS = (("canon", None), ("0", "sigma0"), ("0.5", "sigma05"), ("1", "sigma1"))
# CANON §14.6 (l. 2706-2720): clase, precio de la justicia (%), Gini P2P, Gini C4.
TABLA_14_6 = {
    "E0": ("intercambio", 4.3, 0.121, 0.115),
    "E1": ("P2P domina", 13.9, 0.121, 0.143),
    "E2": ("P2P domina", 17.0, 0.122, 0.161),
    "E3": ("P2P domina", 16.9, 0.157, 0.184),
    "E4": ("P2P domina", 1.8, 0.188, 0.194),
    "E5": ("intercambio", 1.2, 0.196, 0.189),
    "P1": ("P2P domina", 15.7, 0.181, 0.194),
    "P2": ("P2P domina", 3.4, 0.115, 0.115),
    "K1": ("intercambio", 2.9, 0.121, 0.107),
    "I1": ("intercambio", 5.6, 0.499, 0.350),
    "N1": ("intercambio", 13.6, 0.240, 0.227),
    "CV2": ("P2P domina", 5.0, 0.119, 0.119),
    "SINU": ("P2P domina", 1.1, 0.125, 0.127),
}


def libro(caso: str, suf) -> Path:
    if suf is None:
        return comun.MATRIZ / caso / "outputs" / "resultados_comparacion.xlsx"
    return BARRIDO / f"{caso}_{suf}" / "outputs" / "resultados_comparacion.xlsx"


def clase(w_p, w_c, g_p, g_c) -> str:
    if w_p > w_c and g_p < g_c:
        return "P2P domina"
    if w_p > w_c and g_p >= g_c:
        return "intercambio"
    if w_p <= w_c and g_p < g_c:
        return "C4 menos eficiente y menos equitativo"
    return "C4 domina"


def main() -> int:
    t0 = time.time()
    print(f"EQS: equidad frente a C4 según sigma; entorno {comun.entorno()}",
          flush=True)
    filas, leidos = [], []
    for caso in comun.CASOS:
        for etq, suf in SIGMAS:
            p = libro(caso, suf)
            comun.lee_verificado(p)
            leidos.append(str(p.relative_to(comun.RAIZ)).replace("\\", "/"))
            x = pd.read_excel(p, sheet_name="PoF_Fairness").set_index("escenario")
            g_p, g_c = float(x.loc["P2P", "gini"]), float(x.loc["C4", "gini"])
            w_p = float(x.loc["P2P", "beneficio_total"])
            w_c = float(x.loc["C4", "beneficio_total"])
            comun.exige_finito(f"{caso}/{etq}", [g_p, g_c, w_p, w_c])
            filas.append(dict(
                caso=caso, sigma=etq, gini_P2P=g_p, gini_C4=g_c,
                dif_gini_C4_menos_P2P=g_c - g_p, W_P2P_COP=w_p, W_C4_COP=w_c,
                precio_justicia_pct=100.0 * (w_p - w_c) / w_p,
                clase=clase(w_p, w_c, g_p, g_c), libro=leidos[-1]))
    df = pd.DataFrame(filas)

    # Compuerta 1: el canon reproduce CANON §14.6.
    can = df[df.sigma == "canon"].set_index("caso")
    for caso, (cl, pj, gp, gc) in TABLA_14_6.items():
        r = can.loc[caso]
        got = (r.clase, round(r.precio_justicia_pct, 1), round(r.gini_P2P, 3),
               round(r.gini_C4, 3))
        if got != (cl, pj, gp, gc):
            raise ValueError(f"{caso}: {got} frente a CANON §14.6 {cl, pj, gp, gc}")
    print("  compuerta 1: con el sigma del canon, clase, precio de la justicia "
          "y Gini reproducen CANON §14.6 en los 13 casos", flush=True)
    # Compuertas 2 y 3: C4 no cambia con sigma; el P2P cambia <= 0,16 %.
    peor_c4, peor_p = 0.0, (0.0, "")
    for caso, g in df.groupby("caso"):
        b = g[g.sigma == "canon"].iloc[0]
        for _, r in g.iterrows():
            peor_c4 = max(peor_c4, abs(r.W_C4_COP - b.W_C4_COP) / abs(b.W_C4_COP))
            d = abs(r.W_P2P_COP - b.W_P2P_COP) / abs(b.W_P2P_COP)
            if d > peor_p[0]:
                peor_p = (d, f"{caso}, sigma {r.sigma}")
    if peor_c4 > 1e-12:
        raise ValueError(f"el beneficio de C4 cambia con sigma: {peor_c4:.3e}")
    if peor_p[0] > 0.0016 + 5e-6:
        raise ValueError(f"el beneficio P2P cambia {100 * peor_p[0]:.3f} % "
                         f"({peor_p[1]}), más que el 0,16 % de CANON §14.4")
    print(f"  compuerta 2: el beneficio de C4 no cambia con sigma (máx. "
          f"{peor_c4:.1e}); compuerta 3: el del P2P, como mucho "
          f"{100 * peor_p[0]:.3f} % ({peor_p[1]})", flush=True)

    res = []
    base = set(can.index[can.clase == "P2P domina"])
    for etq, _ in SIGMAS:
        g = df[df.sigma == etq]
        dom = set(g.caso[g.clase == "P2P domina"])
        res.append(dict(sigma=etq, n_domina=len(dom), n_casos=len(g),
                        casos_domina=";".join(c for c in comun.CASOS if c in dom),
                        dejan_de_dominar=";".join(c for c in comun.CASOS
                                                  if c in base - dom),
                        pasan_a_dominar=";".join(c for c in comun.CASOS
                                                 if c in dom - base)))
    rs = pd.DataFrame(res)
    print(rs.to_string(index=False), flush=True)
    piv = df.pivot(index="caso", columns="sigma", values="dif_gini_C4_menos_P2P")
    print("\n  Gini de C4 menos Gini del P2P (positivo: el mercado es más "
          "equitativo):")
    print(piv.loc[list(comun.CASOS), [s for s, _ in SIGMAS]].round(4).to_string(),
          flush=True)
    df.to_csv(comun.OUT / "EQS_equidad_sigma.csv", index=False)
    rs.to_csv(comun.OUT / "EQS_resumen.csv", index=False)

    cif = []
    for _, r in rs.iterrows():
        s = r.sigma.replace(".", "")
        cif += [(f"EQS__sigma_{s}__n_domina", r.n_domina, "casos",
                 "casos en que el mercado P2P domina a C4 (más beneficio y "
                 "menos Gini)"),
                (f"EQS__sigma_{s}__dejan_de_dominar", r.dejan_de_dominar or "-",
                 "casos", "casos que dominan con el sigma del canon y no con este")]
    for _, r in df.iterrows():
        s = r.sigma.replace(".", "")
        pre = f"EQS__{r.caso}__sigma_{s}"
        cif += [(f"{pre}__gini_P2P", r.gini_P2P, "Gini", "Gini del mercado P2P"),
                (f"{pre}__gini_C4", r.gini_C4, "Gini", "Gini de C4"),
                (f"{pre}__clase", r.clase, "clase", "clase de CANON §14.6")]
    comun.escribe_cifras("EQS", cif)
    print(f"  libros leídos con huella: {len(leidos)}")
    print(f"EQS terminado en {time.time() - t0:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
