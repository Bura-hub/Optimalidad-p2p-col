"""Arma las listas de horas de las verificaciones del 18-dic-2026.

Se reparte por costo de integracion, no por tipo de hora, porque un pequeno
grupo de horas (las que el tope cortaba) cuesta de 1 a 6 horas de CPU cada una
y el resto minutos:
1. horas_verificacion.json (arranque distinto, alto y bajo): todas las horas de
   la muestra M-A3 con costo medido menor que 1 800 s y 10 de las de costo
   mayor, sorteadas con la semilla 20261218: 3 de sobra oferta y 2 de la suma
   no cabe (casi todas sus horas son caras) y 5 de las demas.
2. horas_sin_recorte.json: las mismas baratas y 5 caras (2 de sobra oferta,
   1 de la suma no cabe y 2 de las demas).
La submuestra de las caras queda dicha en el resultado: esas horas estan
subrepresentadas.

Las horas lentas de M-A3-PISO-LARGA llevan su teq_max, para que puedan llegar.
El costo estimado es la mayor duracion medida de la hora (M-A3, con el costo
igual al piso o con mas tiempo); cada lista va de mayor a menor costo.

Uso, desde la raiz del repositorio:
  python reformateo/documento/scripts/chacon_2026-12/arma_listas_verificacion.py
"""
import glob
import json
import random
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
CH = RAIZ / "SALIDAS_SERVIDOR" / "chacon_2026-12"
SEMILLA = 20261218
UMBRAL_S = 1800.0
N_CARAS = 10
N_CARAS_SIN_RECORTE = 5


def main() -> None:
    a3 = json.loads((CH / "horizonte" / "m_a3_2026-12-15_032545.json").read_text(encoding="utf-8"))
    costo = {int(e["plan_indice"]): float(e.get("seg") or 0.0) for e in a3}
    otras = glob.glob(str(CH / "*_piso" / "m_a3_piso_*.json")) + \
        glob.glob(str(CH / "mas_tiempo" / "m_a3_piso_*.json"))
    for p in otras:
        for e in json.loads(Path(p).read_text(encoding="utf-8")):
            i = int(e["spec"]["plan_indice_m_a3"])
            costo[i] = max(costo.get(i, 0.0), float(e.get("seg") or 0.0))
    teq_max = {int(h["plan_indice"]): h["teq_max"]
               for h in json.loads((AQUI / "horas_mas_tiempo.json").read_text(encoding="utf-8"))
               if float(h["teq_max"]) > 160}
    rng = random.Random(SEMILLA)
    orden = sorted(a3, key=lambda e: int(e["plan_indice"]))
    baratas = [e for e in orden if costo.get(int(e["plan_indice"]), 0.0) < UMBRAL_S]
    caras = [e for e in orden if costo.get(int(e["plan_indice"]), 0.0) >= UMBRAL_S]
    cc = [e for e in caras if e["spec"]["grupo"] == "compradores_cortos"]
    sn = [e for e in caras if e["spec"]["grupo"] == "suma_no_cabe"]
    resto = [e for e in caras if e["spec"]["grupo"] not in ("compradores_cortos", "suma_no_cabe")]
    a_, b_, c_ = rng.sample(cc, 3), rng.sample(sn, 2), rng.sample(resto, 5)
    # Las 5 primeras van tambien a la lista sin recorte.
    sorteo = a_[:2] + b_[:1] + c_[:2] + a_[2:] + b_[1:] + c_[2:]
    assert len(sorteo) == N_CARAS

    def fila(e, grupo):
        i = int(e["plan_indice"])
        h = dict(plan_indice=i, caso=e["spec"]["caso"], fecha=e["spec"]["fecha"],
                 grupo=grupo, tipo=e["spec"]["grupo"], costo_estimado_s=round(costo.get(i, 0.0)))
        if i in teq_max:
            h["teq_max"] = teq_max[i]
        return h

    ver = [fila(e, "barata") for e in baratas] + [fila(e, "cara_sorteada") for e in sorteo]
    sinr = [fila(e, "barata") for e in baratas] + \
        [fila(e, "cara_sorteada") for e in sorteo[:N_CARAS_SIN_RECORTE]]
    print(f"baratas {len(baratas)}, caras {len(caras)} (sorteadas {N_CARAS})")
    for nombre, lista in (("horas_verificacion.json", ver), ("horas_sin_recorte.json", sinr)):
        lista.sort(key=lambda h: -h["costo_estimado_s"])
        (AQUI / nombre).write_text(json.dumps(lista, indent=1, ensure_ascii=False), encoding="utf-8")
        cuenta = {}
        for h in lista:
            cuenta[h["tipo"]] = cuenta.get(h["tipo"], 0) + 1
        horas = sum(h["costo_estimado_s"] for h in lista) / 3600
        print(f"{nombre}: {len(lista)} horas {cuenta}; costo estimado {horas:.1f} h de CPU; "
              f"con teq_max > 160: {sum('teq_max' in h for h in lista)}")


if __name__ == "__main__":
    main()
