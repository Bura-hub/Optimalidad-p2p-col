"""
m15_escala_fotovoltaica.py — M15: el mercado a lo largo de la escala de la generación
===============================================================================
Comentario C-7 de la revisión r1 (niveles de penetración fotovoltaica) y reunión
con los asesores (2026-11-26, el «punto dulce»). No simula. Los seis casos de la
matriz canónica que escalan solo la generación, E0 (×1), E1 (×3), E2 (×4), E3
(×5,6), E4 (×7) y E5 (×10), y P1 (la demanda ÷7, el patrón de energía de E4
con las plantas en el numeral 1), leídos de artefactos con huella:

  - `compara_matriz_reposo.csv` (grupo `comparacion`, fila `comunidad`): la
    energía transada y las brechas P2P − C1 y P2P − C4 de la matriz del 19;
  - la tabla `flujos` del almacén de cada caso (grupos `almacen/<caso>`): las
    horas en que algo se transa.

Compuertas: cada caso con su fila; las brechas iguales a las de la hoja
`Resumen` de CANON §6, que son diferencias de niveles redondeados (a 0,01 MCOP); la energía de los flujos igual a
la de la comparación (10⁻² kWh: el almacén guarda float32); P1 × 7 con la energía de E4 (0,1 kWh).

    PYTHONUNBUFFERED=1 .venv/Scripts/python.exe -u \\
        reformateo/documento/scripts/articulo_r1/m15_escala_fotovoltaica.py
"""
from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

import ar1_comun as A1

AS, Medicion, RAIZ, M = A1.AS, A1.Medicion, A1.RAIZ, A1.M
A1.SALIDA = RAIZ / "SALIDAS_SERVIDOR" / "articulo_r1_extremos_2026-11-26"
ESCALA = {"E0": 1.0, "E1": 3.0, "E2": 4.0, "E3": 5.6, "E4": 7.0, "E5": 10.0}
ENTREGA = RAIZ / "SALIDAS_SERVIDOR" / "entrega_matriz_reposo_2026-09-19"
F_COMP = "compara_matriz_reposo.csv"
# CANON §6, hoja Resumen (MCOP, dos decimales): P2P − C1 y P2P − C4.
CANON6 = {"E0": (0.30, 2.01), "E1": (2.57, 18.71), "E2": (4.85, 29.29), "E3": (6.77, 35.85),
          "E4": (6.17, 3.56), "E5": (3.24, 2.85), "P1": (0.77, 5.30)}


def main() -> int:
    med = Medicion("m15", "el mercado a lo largo de la escala de la generación")
    fila = AS._H[(AS._H.grupo == "comparacion") & (AS._H.ruta == F_COMP)]
    med.exige(len(fila) == 1, "compara_matriz_reposo.csv sin su fila en HUELLAS.csv")
    datos = (ENTREGA / F_COMP).read_bytes()
    med.exige(len(datos) == int(fila.iloc[0].bytes)
              and hashlib.sha256(datos).hexdigest() == fila.iloc[0].sha256,
              "compara_matriz_reposo.csv distinto de su huella")
    AS.LEIDOS.append(("comparacion", F_COMP))
    comp = pd.read_csv(ENTREGA / F_COMP, comment="#")
    comp = comp[comp.institucion == "comunidad"].set_index("caso")
    casos = list(ESCALA) + ["P1"]
    med.exige(all(c in comp.index for c in casos), "falta algún caso en la comparación")

    filas = []
    for c in casos:
        r = comp.loc[c]
        fl = AS.almacen(c, "flujos")
        horas = int((fl.groupby("hora").kwh.sum() > 1e-9).sum())
        e_fl = float(fl.kwh.sum())
        med.exige(abs(e_fl - float(r.kwh_transada_nueva)) <= 1e-2,  # el almacén guarda float32
                  f"{c}: energía de los flujos {e_fl} frente a {r.kwh_transada_nueva}")
        d1, d4 = float(r.P2P_menos_C1_nueva) / M, float(r.P2P_menos_C4_nueva) / M
        med.exige(abs(d1 - CANON6[c][0]) <= 0.0101 and abs(d4 - CANON6[c][1]) <= 0.0101,
                  f"{c}: brechas {d1:.4f} y {d4:.4f} frente a CANON §6 {CANON6[c]}")
        filas.append(dict(caso=c, escala_generacion=ESCALA.get(c, np.nan), horas_con_intercambio=horas,
                          energia_kWh=float(r.kwh_transada_nueva), P2P_menos_C1_MCOP=d1,
                          P2P_menos_C4_MCOP=d4))
    t = pd.DataFrame(filas)
    med.ok("energía de los flujos = energía de la comparación en los siete casos; brechas = CANON §6")
    p1, e4 = t.set_index("caso").loc["P1"], t.set_index("caso").loc["E4"]
    med.exige(abs(7 * p1.energia_kWh - e4.energia_kWh) <= 0.1, "P1 × 7 no tiene la energía de E4")
    med.ok("P1 × 7 tiene la energía transada de E4 (el mismo patrón, en el numeral 1)")
    med.tabla(t, "m15_escala.csv")

    esc = t[t.caso.isin(ESCALA)].set_index("caso")
    for col, clave in (("horas_con_intercambio", "horas"), ("energia_kWh", "energia"),
                       ("P2P_menos_C1_MCOP", "p2p_c1"), ("P2P_menos_C4_MCOP", "p2p_c4")):
        cmax = esc[col].idxmax()
        med.pon(f"m15__max_{clave}__caso", cmax, "caso", "m15_escala.csv")
        med.pon(f"m15__max_{clave}__escala", float(ESCALA[cmax]), "×", "m15_escala.csv")
        med.di(f"  máximo de {col}: {cmax} (×{ESCALA[cmax]:g}) = {esc[col].max():.3f}")
    for c, r in t.set_index("caso").iterrows():
        for col in ("horas_con_intercambio", "energia_kWh", "P2P_menos_C1_MCOP", "P2P_menos_C4_MCOP"):
            med.pon(f"m15__{c}__{col}", r[col], col.rsplit("_", 1)[-1], "m15_escala.csv")
    med.pon("m15__P1_por_7__P2P_menos_C1_MCOP", 7 * float(p1.P2P_menos_C1_MCOP), "MCOP", "m15_escala.csv")
    med.cierra()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
