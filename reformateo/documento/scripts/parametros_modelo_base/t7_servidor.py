"""T7 de la auditoría del modelo original, PARA EL SERVIDOR: mu fuera del
contraste determinista.

Actividades 1.1 y 3.3. La tesis cubre la sensibilidad a mu de la rama cuantal
(D71) solo con el contraste determinista mu = 0,5 y 2 (CANON §13.6; regla 6 de
CLAUDE.md). Esta medición la amplía a mu en {0,1; 0,25; 5; 10} (y mu = 1, la
base, para comparar), en los 13 casos, con el evaluador del GSA
(`gsa_directo/evaluador.py`, el que reproduce la hoja `Resumen` del canon al
peso), por la vía del reposo y sin tocar ninguna salida canónica.

Qué mide, por caso y mu: las horas cuantales, la energía transada, la energía
que cambia de manos frente a mu = 1 (sum_h sum |P_mu - P_1| / 2, por pareja),
la parte del vendedor, las brechas de comunidad del evaluador
(`gsa_directo.comun.BRECHAS`) y si alguna cambia de signo frente a mu = 1. Los
resultados horarios se capturan sin tocar el motor: se envuelve
`EMSP2P.run` para quedarse con lo que devuelve (como `arnes.captura_motor`
hace con `solve_ivp`). Predicción: cambian las horas frágiles y su reparto,
no la energía ni el signo de ninguna brecha.

Costo: unos 5 s por evaluación en la máquina de trabajo; 13 casos por 5
valores son 65 evaluaciones, unos 6 min en un proceso, más la carga del dato
(unos 20 s). Un proceso, sin pool.

Salida: SALIDAS_SERVIDOR/parametros_modelo_base_2026-10-24/t7_mu.csv. Con
--seco imprime el plan y no evalúa nada.

Uso (en bunnygirl, con el prefijo de contención; ver ORDENES_SERVIDOR.md):
    .venv/bin/python -u reformateo/documento/scripts/parametros_modelo_base/t7_servidor.py
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

MUS = (1.0, 0.1, 0.25, 5.0, 10.0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--casos", nargs="*", default=list(comun.CASOS))
    ap.add_argument("--mus", nargs="*", type=float, default=list(MUS),
                    help="el primero tiene que ser 1 (la base)")
    ap.add_argument("--salida", default=str(comun.OUT / "t7_mu.csv"))
    ap.add_argument("--seco", action="store_true")
    a = ap.parse_args()
    mus = tuple(a.mus)
    if not mus or mus[0] != 1.0:
        raise SystemExit("el primer mu tiene que ser 1, la base")
    print(f"T7: mu en {mus} y casos {a.casos}; entorno {comun.entorno()}",
          flush=True)
    if a.seco:
        print("SECO: no se evalúa nada", flush=True)
        return 0
    import core.ems_p2p as ems
    from gsa_directo import comun as gcomun, evaluador
    # Las brechas de comunidad del evaluador (las del GSA: P2P - C1, - C4,
    # - C5, P2P colectivo - C1, C4 - C1 y las de los mecanismos nuevos).
    BRECHAS = tuple(gcomun.BRECHAS)
    captura = {}
    run0 = ems.EMSP2P.run

    def run_capturado(self, D, G, verbose_dr=False):
        out = run0(self, D, G, verbose_dr=verbose_dr)
        captura["res"] = out[0]
        return out
    ems.EMSP2P.run = run_capturado
    t0 = time.time()
    datos = evaluador.carga_mte(gcomun.mte_root_defecto(), None)
    filas, bre = [], []
    try:
        for caso in a.casos:
            ins = evaluador.prepara_caso(caso, datos)
            P1 = None
            base = None
            for mu in mus:
                t1 = time.time()
                out = evaluador.evalua(ins, gcomun.PUNTO_BASE, mu=mu)
                res = captura.pop("res")
                P = {r.k: (np.asarray(r.P_star, float), tuple(r.seller_ids),
                           tuple(r.buyer_ids)) for r in res
                     if r.P_star is not None}
                if mu == 1.0:
                    P1, base = P, out
                cambia = 0.0
                for k in set(P) | set(P1):
                    x = P.get(k)
                    y = P1.get(k)
                    if x is None or y is None:
                        cambia += 0.5 * float(np.abs((x or y)[0]).sum())
                    elif x[1:] != y[1:]:
                        raise ValueError(f"{caso} hora {k}: cambian los papeles")
                    else:
                        cambia += 0.5 * float(np.abs(x[0] - y[0]).sum())
                regs = [str(getattr(r, "regimen", "") or "") for r in res]
                fila = dict(caso=caso, mu=mu, energia_kwh=out["energia"],
                            energia_cambia_manos_kwh=cambia,
                            n_cuantal=sum(g == "cuantal" for g in regs),
                            parte_vendedor=out["parte_vendedor"],
                            seg=time.time() - t1)
                for b in BRECHAS:
                    fila[b] = out[b]
                    fila[f"signo_cambia_{b}"] = bool(np.sign(out[b])
                                                     != np.sign(base[b]))
                filas.append(fila)
                print(f"  {caso:5} mu={mu:<5g} E {out['energia']:11.3f} kWh, "
                      f"cuantales {fila['n_cuantal']:3d}, cambian de manos "
                      f"{cambia:9.3f} kWh, parte {out['parte_vendedor']:.4f}, "
                      f"signos que cambian "
                      f"{sum(fila[f'signo_cambia_{b}'] for b in BRECHAS)} "
                      f"[{fila['seg']:.1f} s]", flush=True)
    finally:
        ems.EMSP2P.run = run0
    df = pd.DataFrame(filas)
    df.to_csv(a.salida, index=False)
    dE = df.groupby("caso").energia_kwh.agg(lambda s: s.max() - s.min())
    print(f"\nmayor diferencia de energía entre mu: {dE.max():.3e} kWh; "
          f"brechas que cambian de signo: "
          f"{int(df[[f'signo_cambia_{b}' for b in BRECHAS]].to_numpy().sum())}; "
          f"{time.time() - t0:.0f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
