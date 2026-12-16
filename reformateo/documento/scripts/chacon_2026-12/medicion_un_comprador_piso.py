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


def especificaciones(m_a3: Path, lista: Path) -> list:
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
    ap.add_argument("--seco", action="store_true")
    a = ap.parse_args()
    pend = especificaciones(Path(a.m_a3), Path(a.lista))
    n_obj = sum(1 for _k, s in pend if s["grupo_piso"] == "objetivo")
    print(f"M-A3-PISO: {len(pend)} horas ({n_obj} objetivo, {len(pend) - n_obj} "
          f"control); b_vend = PISO; {a.procesos} procesos", flush=True)
    if a.seco:
        for k, s in pend[:3]:
            print(f"  [SECO] {k}: {s['caso']} {s['fecha']} {s['grupo']} "
                  f"var={s['var']} tope={s['tope']}", flush=True)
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
