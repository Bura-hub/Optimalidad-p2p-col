"""P5 (N4 de la auditoría del objetivo 1): el despacho de contraste por costo
nivelado con el b_j recalibrado.

Actividades 1.1 y 1.2. La tesis dice que despachar por costo nivelado
(«costo», D52) o por niveles («llenado») en lugar de por el piso («piso», D64,
la regla de la matriz) baja «hasta un 13 %» la ventaja del mercado P2P sobre
C1, sin cambiar la energía ni el signo de ninguna brecha (CANON §14.5;
tesis_entrega.tex l. 842; anexo G l. 472 y 660). Esa cifra salió con el b_j de
hoy, casi homogéneo (241,07 en cuatro, 225 en Unicesmag). Con el b_j de P4
el orden de mérito cambia (Unicesmag pasa al final).

Qué hace, con el evaluador del GSA (`gsa_directo/evaluador.py`, el mismo de
`reformateo/documento/scripts/peso_regla_despacho.py`, que reproduce la hoja
`Resumen` del canon al peso), por caso:
  1. «piso» con el b de hoy: tiene que reproducir el `Resumen` del libro
     canónico (huella comprobada) a 0,5 COP;
  2. «costo» con el b de hoy: tiene que reproducir `mecanismos.csv` de
     `peso_regla_despacho_2026-09-27` (grupo e1/C1, huella comprobada);
  3. «costo» con b_A, b_A0 y b_B de P4 (`b_recalibrado.json`);
  4. «piso» con b_B: tiene que dar los mismos siete beneficios AL BIT que el
     paso 1. Es la invariancia de P1 llevada a la liquidación mensual entera
     de los mecanismos;
  y da el cambio de P2P - C1 y de P2P - C4 frente a «piso», en % y en COP,
  frente a la cifra impresa.

Salida (solo en SALIDAS_SERVIDOR/parametros_modelo_base_2026-10-24/):
  P5_despacho_contraste.csv, cifras_P5.csv.

Uso:  .venv/Scripts/python.exe -u reformateo/documento/scripts/parametros_modelo_base/p5_despacho_contraste.py [CASO ...]
      (sin casos, E0)
"""
from __future__ import annotations

import dataclasses
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from gsa_directo import comun as gcomun, evaluador  # noqa: E402

MECANISMOS = ("P2P", "P2P_colectivo", "C1", "C2", "C3", "C4", "C5")
TOL_PESO = 0.5
PESO = comun.SALIDAS / "peso_regla_despacho_2026-09-27" / "mecanismos.csv"


def resumen_canon(caso: str) -> dict:
    libro = comun.MATRIZ / caso / "outputs" / "resultados_comparacion.xlsx"
    comun.lee_verificado(libro)
    res = pd.read_excel(libro, sheet_name="Resumen")
    return {str(e): float(v) for e, v in
            zip(res["Escenario"], res["Ganancia_neta_COP"])}


def main(casos) -> int:
    t0 = time.time()
    print(f"P5: despacho de contraste con b recalibrado; casos {casos}; "
          f"entorno {comun.entorno()}", flush=True)
    br = json.loads((comun.OUT / "b_recalibrado.json").read_text("utf-8"))
    peso = pd.read_csv(comun.lee_verificado(PESO))
    mte_root = gcomun.mte_root_defecto()
    t1 = time.time()
    datos = evaluador.carga_mte(mte_root, None)
    print(f"  carga del dato: {time.time() - t1:.1f} s", flush=True)
    filas = []
    for caso in casos:
        ins = evaluador.prepara_caso(caso, datos)
        nombres = list(ins.nombres)
        orden = br["orden"]
        b_hoy = np.asarray(ins.b, float)
        if not np.allclose(b_hoy, comun.b_tesis(nombres), rtol=0, atol=1e-12):
            raise ValueError(f"{caso}: el b del evaluador no es el de la tesis")
        variantes = {"tesis": b_hoy}
        for v in ("A", "A0", "B"):
            m = dict(zip(orden, br[v]))
            variantes[v] = np.array([m[n] for n in nombres], float)
        canon = resumen_canon(caso)
        # μ = 1 es la producción (D71). Con «costo» y un b heterogéneo la rama
        # cuantal no está definida en las horas en que despacharía a un
        # vendedor sobre el piso del juego, y el núcleo lo dice en voz alta
        # (PARAMETROS.md, «La temperatura del reparto cuantal»: «compare por
        # costo con mu_cuantal=0.0»). Por eso cada contraste se da también con
        # la rama apagada, μ = 0, frente a «piso» con μ = 0.
        corridas = [(1.0, "piso", "tesis"), (1.0, "costo", "tesis"),
                    (1.0, "costo", "A"), (1.0, "costo", "A0"),
                    (1.0, "costo", "B"), (1.0, "piso", "B"),
                    (0.0, "piso", "tesis"), (0.0, "costo", "tesis"),
                    (0.0, "costo", "A"), (0.0, "costo", "A0"),
                    (0.0, "costo", "B")]
        bases = {}
        for mu, regla, vb in corridas:
            t2 = time.time()
            ins_v = dataclasses.replace(ins, b=variantes[vb].copy())
            try:
                out, cr = evaluador.evalua_comparacion(
                    ins_v, gcomun.PUNTO_BASE, mu=mu, despacho=regla)
            except ValueError as e:
                # Solo el límite declarado de D71 con «costo»; cualquier otro
                # error sube.
                if regla != "costo" or "D71 con despacho 'costo'" not in str(e):
                    raise
                print(f"  {caso:5} {regla:6} b={vb:5} mu={mu:g}: NO DEFINIDA "
                      f"con la rama cuantal: {str(e)[:160]}", flush=True)
                filas.append(dict(caso=caso, mu=mu, regla=regla, b=vb,
                                  fallo=str(e)[:300]))
                continue
            nb = {e: float(cr.net_benefit[e]) for e in MECANISMOS}
            comun.exige_finito(f"{caso}/{regla}/{vb}", list(nb.values()))
            if regla == "piso" and vb == "tesis":
                bases[mu] = nb
            base = bases[mu]
            if (mu, regla, vb) == (1.0, "piso", "tesis"):
                fuera = {e: (nb[e], canon[e]) for e in MECANISMOS
                         if abs(nb[e] - canon[e]) > TOL_PESO}
                if fuera:
                    raise ValueError(f"{caso}: «piso» no reproduce el canon: "
                                     f"{fuera}")
            if (mu, regla, vb) == (1.0, "costo", "tesis"):
                ref = peso[(peso.caso == caso) & (peso.regla == "costo")]
                if len(ref) != 1:
                    raise ValueError(f"{caso}: sin fila «costo» en {PESO}")
                ref = ref.iloc[0]
                fuera = {e: (nb[e], float(ref[e])) for e in MECANISMOS
                         if abs(nb[e] - float(ref[e])) > TOL_PESO}
                if fuera:
                    raise ValueError(f"{caso}: «costo» no reproduce "
                                     f"peso_regla_despacho: {fuera}")
            if (mu, regla, vb) == (1.0, "piso", "B"):
                distintos = {e: nb[e] - base[e] for e in MECANISMOS
                             if nb[e] != base[e]}
                if distintos:
                    raise ValueError(f"{caso}: «piso» con b_B no es igual al "
                                     f"bit: {distintos}")
            d1 = (nb["P2P"] - nb["C1"]) - (base["P2P"] - base["C1"])
            d4 = (nb["P2P"] - nb["C4"]) - (base["P2P"] - base["C4"])
            fila = dict(
                caso=caso, mu=mu, regla=regla, b=vb, fallo="",
                energia_kwh=out["energia"],
                parte_vendedor=out["parte_vendedor"], **nb,
                P2P_menos_C1=nb["P2P"] - nb["C1"],
                P2P_menos_C4=nb["P2P"] - nb["C4"],
                cambio_P2P_menos_C1=d1,
                cambio_P2P_menos_C1_pct=100.0 * d1 / (base["P2P"] - base["C1"]),
                cambio_P2P_menos_C4=d4,
                cambio_P2P_menos_C4_pct=100.0 * d4 / (base["P2P"] - base["C4"]),
                signo_C1_cambia=bool(np.sign(nb["P2P"] - nb["C1"])
                                     != np.sign(base["P2P"] - base["C1"])),
                signo_C4_cambia=bool(np.sign(nb["P2P"] - nb["C4"])
                                     != np.sign(base["P2P"] - base["C4"])),
                b_vector=";".join(f"{comun.SIGLA[n]}={x:.2f}"
                                  for n, x in zip(nombres, variantes[vb])))
            filas.append(fila)
            print(f"  {caso:5} {regla:6} b={vb:5} mu={mu:g} "
                  f"E {out['energia']:10.3f} kWh "
                  f"P2P-C1 {fila['P2P_menos_C1']:14,.0f} "
                  f"({fila['cambio_P2P_menos_C1_pct']:+7.2f} %)  "
                  f"P2P-C4 ({fila['cambio_P2P_menos_C4_pct']:+6.2f} %)  "
                  f"[{time.time() - t2:.1f} s]", flush=True)
        print(f"  {caso}: compuertas «piso» = canon, «costo» con el b de hoy = "
              f"peso_regla_despacho, «piso» con b_B = «piso» al bit", flush=True)
    sufijo = "_" + "_".join(casos)
    df = pd.DataFrame(filas)
    df.to_csv(comun.OUT / f"P5_despacho_contraste{sufijo}.csv", index=False)
    cif = []
    for _, r in df.iterrows():
        m = f"mu{int(r.mu)}"
        if r.fallo:
            cif.append((f"P5__{r.caso}__{m}__{r.regla}__b_{r.b}__no_definida",
                        r.fallo.split(" horas")[0], "h",
                        "horas que la rama cuantal no define con «costo»"))
            continue
        if r.regla == "piso" and r.b == "tesis":
            cif.append((f"P5__{r.caso}__{m}__piso__P2P_menos_C1",
                        r.P2P_menos_C1, "COP",
                        "margen del mercado sobre C1 con la regla de la matriz"))
            continue
        if r.regla == "piso":
            continue
        pre = f"P5__{r.caso}__{m}__{r.regla}__b_{r.b}"
        cif += [
            (f"{pre}__cambio_P2P_menos_C1_pct", r.cambio_P2P_menos_C1_pct, "%",
             "cambio de P2P - C1 frente a «piso»"),
            (f"{pre}__cambio_P2P_menos_C4_pct", r.cambio_P2P_menos_C4_pct, "%",
             "cambio de P2P - C4 frente a «piso»"),
            (f"{pre}__energia_kwh", r.energia_kwh, "kWh", "energía transada"),
        ]
    comun.escribe_cifras("P5" + sufijo, cif)
    print(f"P5 terminado en {time.time() - t0:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["E0"]))
