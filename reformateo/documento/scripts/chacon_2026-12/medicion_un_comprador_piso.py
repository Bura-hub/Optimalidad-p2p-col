"""Vuelve a correr las horas de un comprador de M-A3 con el costo del vendedor
igual a su piso (b_vend = "PISO", la variante V4a de corre_mediciones).

Por que: en M-A3 la dinamica cobra al vendedor el costo lineal de Chacon
(b_j = 241,07 COP/kWh, 225 en Cesmag) y la forma cerrada usa el piso del juego.
En las 62 horas de un comprador con piso < b_marg ninguna quedo dentro
(diagnostico de forma_cerrada, 15-dic-2026). Si con el costo igual al piso la
dinamica llega a la forma cerrada, la diferencia era de modelo y no de la regla.

Lee las especificaciones de M-A3 (mismo juego, misma hora, misma aceleracion,
mismos cortes y tope) y solo cambia var["b_vend"] = "PISO". La lista de horas
esta en horas_un_comprador_piso.json: 62 objetivo y 15 de control (horas de un
comprador que ya estaban dentro con piso >= b_marg).

Uso, desde la raiz del repositorio:
  python -u reformateo/documento/scripts/chacon_2026-12/medicion_un_comprador_piso.py \
      --m-a3 SALIDAS_SERVIDOR/chacon_2026-12/horizonte/m_a3_2026-12-15_032545.json \
      --salida SALIDAS_SERVIDOR/chacon_2026-12/un_comprador_piso --procesos 16 [--seco]

Mas tiempo (17-dic-2026): si una hora de la lista trae "teq_max", sus cortes se
alargan doblando el ultimo despues de 0,16 hasta ese tiempo equivalente, y la
medicion se llama M-A3-PISO-LARGA. El estado sigue juzgandose en los tiempos
equivalentes 80 y 160 del criterio fijado; los puntos nuevos quedan en la traza
para reportar aparte la hora dentro con mas tiempo. --tope-hora cambia el tope
de cada hora. Lista: horas_mas_tiempo.json (35 cortadas por el tope, 27 lentas y
5 que oscilan y cuestan segundos), ordenada de mayor a menor costo estimado.

Verificaciones (18-dic-2026): --nivel cambia el arranque de los precios. El
que se mide es "reparto" (`preparacion.precios_reparto`): los precios de la
forma cerrada con el reparto entre compradores movido y la misma suma, para ver
si la dinamica vuelve a la forma cerrada; con un comprador arranca en "alto"
(90 % de la banda). Un arranque con otra suma ("alto" o "bajo" con varios
compradores) no puede llegar por construccion, porque la dinamica casi
conserva la suma de los precios; --sin-recorte deja en el
juego a todos los vendedores con inyeccion y a todos los compradores con
demanda (recorta_vendedores = recorta_compradores = False), para ver si la
dinamica encuentra sola a los agentes que la forma cerrada elige. --medicion
pone el nombre de la medicion. Lista: horas_verificacion.json o
horas_sin_recorte.json (arma_listas_verificacion.py). Cada variante va a su
propia --salida, porque la retoma se hace por plan_indice.
"""
import argparse
import copy
import json
import os
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
CONS = RAIZ / "reformateo" / "documento" / "scripts" / "sonda" / "consenso"
sys.path.insert(0, str(CONS))
sys.path.insert(0, str(RAIZ))


def cortes_hasta(cortes: list, teq_max: float, k: float) -> list:
    """Los cortes de M-A3 y, despues de 0,16, el doble del ultimo hasta teq_max.
    Los tiempos equivalentes 80 y 160 del criterio fijado no cambian."""
    c = list(cortes)
    while c[-1] * k < teq_max - 1e-9:
        c.append(round(c[-1] * 2, 10))
    if abs(c[-1] * k - teq_max) > 1e-6:
        raise ValueError(f"teq_max {teq_max} no es 160 por una potencia de 2")
    return c


def especificaciones(m_a3: Path, lista: Path, tope_hora: float = 0.0,
                     nivel: str = "", sin_recorte: bool = False,
                     medicion: str = "") -> list:
    corridas = json.loads(m_a3.read_text(encoding="utf-8"))
    por_indice = {int(r["plan_indice"]): r for r in corridas}
    sel = json.loads(lista.read_text(encoding="utf-8"))
    fuera = []
    for k, h in enumerate(sel):
        r = por_indice[int(h["plan_indice"])]
        sp = copy.deepcopy(r["spec"])
        if (sp["caso"], sp["fecha"]) != (h["caso"], h["fecha"]):
            raise ValueError(f"la lista no coincide con M-A3 en {h}")
        sp["var"] = dict(sp.get("var") or {}, b_vend="PISO")
        sp["familia"] = "V4a piso (costo del vendedor = piso)"
        sp["etq"] = sp.get("etq", "") + " PISO"
        sp["medicion"] = "M-A3-PISO"
        if "teq_max" in h:
            kl = float(sp["var"].get("k_lento", 1.0))
            sp["cortes"] = cortes_hasta(sp["cortes"], float(h["teq_max"]), kl)
            sp["medicion"] = "M-A3-PISO-LARGA"
            sp["etq"] += f" LARGA teq {float(h['teq_max']):g}"
        if tope_hora > 0:
            sp["tope"] = float(tope_hora)
        if nivel:
            sp["nivel"] = nivel
            sp["etq"] += f" arranque {nivel}"
        if sin_recorte:
            sp["recorta_vendedores"] = False
            sp["recorta_compradores"] = False
            sp["etq"] += " sin recorte"
        if medicion:
            sp["medicion"] = medicion
        sp["grupo_piso"] = h["grupo"]
        sp["plan_indice_m_a3"] = int(h["plan_indice"])
        fuera.append((k, sp))
    return fuera


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--m-a3", required=True)
    ap.add_argument("--lista", default=str(AQUI / "horas_un_comprador_piso.json"))
    ap.add_argument("--salida", required=True)
    ap.add_argument("--procesos", type=int, default=16)
    ap.add_argument("--tope-total", type=float, default=0.0)
    ap.add_argument("--tope-hora", type=float, default=0.0,
                    help="(s) tope de cada hora; 0 = el de M-A3")
    ap.add_argument("--nivel", default="", choices=["", "alto", "bajo", "medio", "reparto"],
                    help="arranque de los precios; vacio = el de M-A3 (sigma)")
    ap.add_argument("--sin-recorte", action="store_true",
                    help="todos los vendedores y compradores en el juego")
    ap.add_argument("--medicion", default="", help="nombre de la medicion")
    ap.add_argument("--seco", action="store_true")
    a = ap.parse_args()
    pend = especificaciones(Path(a.m_a3), Path(a.lista), a.tope_hora,
                            a.nivel, a.sin_recorte, a.medicion)
    grupos = {}
    for _k, s in pend:
        grupos[s["grupo_piso"]] = grupos.get(s["grupo_piso"], 0) + 1
    print(f"{pend[0][1]['medicion'] if pend else 'M-A3-PISO'}: {len(pend)} horas "
          f"{grupos}; b_vend = PISO; {a.procesos} procesos", flush=True)
    if a.seco:
        for k, s in pend:
            print(f"  [SECO] {k}: {s['caso']} {s['fecha']} {s['grupo']} {s['grupo_piso']} "
                  f"var={s['var']} nivel={s.get('nivel')} "
                  f"recorta={s.get('recorta_vendedores', True)}/{s.get('recorta_compradores', True)} "
                  f"cortes={s['cortes']} tope={s['tope']}", flush=True)
        return 0
    import corre_mediciones as CM
    import medicion_horizonte as MH
    prov = MH.procedencia()
    for _k, s in pend:
        s["commit"] = prov["commit"]
    salida = Path(a.salida).resolve()
    salida.mkdir(parents=True, exist_ok=True)
    # Retoma: salta las horas que ya tienen resultado en un m_a3_piso_*.json
    # previo de la misma salida (por ejemplo, si el servidor se reinicio).
    hechas = set()
    for previo in sorted(salida.glob("m_a3_piso_*.json")):
        for res in json.loads(previo.read_text(encoding="utf-8")):
            if res.get("estado") and "plan_indice_m_a3" in res.get("spec", {}):
                hechas.add(int(res["spec"]["plan_indice_m_a3"]))
    total = len(pend)
    pend = [(k, s) for k, s in pend if s["plan_indice_m_a3"] not in hechas]
    print(f"  ya hechas en esta salida: {total - len(pend)}; por correr: {len(pend)}",
          flush=True)
    if not pend:
        print("  PLAN COMPLETO", flush=True)
        return 0
    sello = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    destino = salida / f"m_a3_piso_{sello}.json"
    (salida / f"procedencia_{sello}.json").write_text(json.dumps(prov, indent=1),
                                                      encoding="utf-8")
    r = CM.corre_plan(pend, len(pend), a.procesos, destino,
                      tope_total=a.tope_total, trabajo_fn=MH.trabajo_con_traza)
    for res in r["resultados"]:
        if "estado" not in res:
            res["estado"], res["causa"] = MH.estado_de(res)
    tmp = destino.with_name(destino.name + ".tmp")
    tmp.write_text(json.dumps(CM.limpia(r["resultados"])), encoding="utf-8")
    os.replace(tmp, destino)
    cuenta = {}
    for res in r["resultados"]:
        g = res["spec"].get("grupo_piso", "?")
        cuenta[(g, res["estado"])] = cuenta.get((g, res["estado"]), 0) + 1
    for (g, e), n in sorted(cuenta.items()):
        print(f"  {g:9s} {e:22s} {n}", flush=True)
    print(f"  JSON en {destino}", flush=True)
    return 0 if len(r["hechos"]) == len(pend) else 4


if __name__ == "__main__":
    sys.exit(main())
