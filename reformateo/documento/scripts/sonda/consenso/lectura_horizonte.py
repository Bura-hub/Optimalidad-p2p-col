"""Lee `M-A3` (`medicion_horizonte.py`): veredicto por regimen con el criterio
fijado de §14.33 y la fraccion de horas del horizonte que llegan, con su
intervalo.

    python -u reformateo/documento/scripts/sonda/consenso/lectura_horizonte.py \\
        SALIDAS_SERVIDOR/chacon_2026-12/horizonte \\
        [--salida lectura_m_a3.txt] [--csv lectura_m_a3.csv]

Lee `plan_horizonte.json` (N_h, n_h, semilla, huella) y todos los
`m_a3*.json` de la carpeta (o los que se den con --json).

EL CRITERIO NO CAMBIA. Cada hora se juzga con `veredicto.cuenta_hora` (teq 80 y
160, 1 % de E y 0,5 COP/kWh, la tolerancia de cada corrida recalculada) y el
rotulo con `veredicto.rotulo` (95 % y cinco horas como minimo).

NADA SE DESCARTA. El denominador de cada estrato son TODAS sus horas hechas:
las que no llegan a teq 160 (por el tope o porque el integrador no termino),
las que fallaron (con su traza), las de trabajador muerto, las que el arnes
vio sin mercado y las que el recorte movio cuentan como «no dentro», cada una
en su columna. Las horas del plan que no se llegaron a correr no estan en
ningun denominador, y la lectura lo dice arriba en voz alta.

LA FRACCION DEL HORIZONTE. Estimador estratificado: p = sum W_h·x_h/n_h con
W_h = N_h/N (N_h, las horas del regimen en los 13 almacenes, del plan) y
varianza sum W_h^2 (1 - n_h/N_h) p_h(1-p_h)/(n_h - 1); intervalo al 95 % con
z = 1,96. Por regimen, Wilson al 95 %. Se dan las dos lecturas: con las fallas
de la maquina (trabajador muerto) dentro del denominador, que es la que vale,
y sin ellas, solo como sensibilidad.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

Z = 1.96
ESTADOS = ("dentro", "fuera", "no_llega_tope", "no_llega_integrador", "falla",
           "trabajador_muerto", "sin_mercado", "recorte_movio")


def wilson(x: int, n: int, z: float = Z) -> tuple:
    if n <= 0:
        return (float("nan"), float("nan"))
    p = x / n
    den = 1 + z * z / n
    centro = (p + z * z / (2 * n)) / den
    medio = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centro - medio), min(1.0, centro + medio))


def estratificada(N: dict, x: dict, n: dict, z: float = Z) -> dict:
    """p, error estandar y semiancho de la fraccion estratificada. Los
    estratos sin horas hechas no entran y se listan (la fraccion queda sobre
    la poblacion de los que si)."""
    con = [h for h in N if n.get(h, 0) > 0]
    sin = [h for h in N if n.get(h, 0) <= 0 and N[h] > 0]
    Nt = sum(N[h] for h in con)
    if Nt <= 0:
        return dict(p=float("nan"), ee=float("nan"), semiancho=float("nan"),
                    bajo=float("nan"), alto=float("nan"), sin_horas=sin)
    p = sum(N[h] / Nt * x[h] / n[h] for h in con)
    v = 0.0
    for h in con:
        W = N[h] / Nt
        ph = x[h] / n[h]
        f = n[h] / N[h] if N[h] else 1.0
        if n[h] > 1:
            v += W * W * (1 - f) * ph * (1 - ph) / (n[h] - 1)
    ee = math.sqrt(v)
    return dict(p=p, ee=ee, semiancho=z * ee, bajo=max(0.0, p - z * ee),
                alto=min(1.0, p + z * ee), sin_horas=sin)


def lee(carpeta: Path, jsons=None) -> tuple:
    plan = json.loads((carpeta / "plan_horizonte.json").read_text(
        encoding="utf-8"))
    ficheros = ([Path(j) for j in jsons] if jsons
                else sorted(carpeta.glob("m_a3*.json")))
    res, duplicadas = {}, []
    for f in ficheros:
        for r in json.loads(Path(f).read_text(encoding="utf-8")):
            sp = r.get("spec", {})
            if sp.get("plan_huella") != plan["huella"]:
                raise SystemExit(f"  {f}: corrida de otro plan (huella "
                                 f"{sp.get('plan_huella')}); no se mezcla")
            i = int(r["plan_indice"])
            if i in res:
                duplicadas.append((i, Path(f).name))
                continue
            r["_fichero"] = Path(f).name
            res[i] = r
    return plan, res, [Path(f).name for f in ficheros], duplicadas


CAMBIADOS = []


def clasifica(res) -> str:
    """El estado RECALCULADO con el criterio de hoy (como NM2 de
    veredicto.py); si difiere del guardado al correr, se anota y se dice."""
    import medicion_horizonte as MH
    e = MH.estado_de(res)[0]
    if res.get("estado") and res["estado"] != e:
        CAMBIADOS.append((res["plan_indice"], res["estado"], e))
    return e


def tabla(plan, res) -> tuple:
    """Filas por regimen y el resumen."""
    import veredicto as V
    from medicion_horizonte import REGIMENES
    filas = []
    por_reg = {r: {e: 0 for e in ESTADOS} for r in REGIMENES}
    por_caso = {r: {} for r in REGIMENES}
    otros = {}
    for r in res.values():
        reg = r["spec"]["grupo"]
        e = clasifica(r)
        if e not in ESTADOS:
            otros[e] = otros.get(e, 0) + 1
            e = "falla"
        por_reg[reg][e] += 1
        c = r["spec"]["caso"]
        d = por_caso[reg].setdefault(c, [0, 0])
        d[1] += 1
        d[0] += int(e == "dentro")
    N = {r: int(plan["N"][r]) for r in REGIMENES}
    x1, n1, x2, n2 = {}, {}, {}, {}
    for reg in REGIMENES:
        k = por_reg[reg]
        hechas = sum(k.values())
        dentro = k["dentro"]
        lo, hi = wilson(dentro, hechas)
        sin_maquina = hechas - k["trabajador_muerto"]
        x1[reg], n1[reg] = dentro, hechas
        x2[reg], n2[reg] = dentro, sin_maquina
        filas.append(dict(
            regimen=reg, N_h=N[reg], plan=int(plan["n"][reg]), hechas=hechas,
            **{e: k[e] for e in ESTADOS},
            fraccion=(dentro / hechas if hechas else float("nan")),
            wilson_bajo=lo, wilson_alto=hi,
            rotulo=(V.rotulo(dentro, hechas) if hechas else "sin horas hechas"),
            por_caso=" ".join(f"{c}:{v[0]}/{v[1]}" for c, v in
                              sorted(por_caso[reg].items()))))
    return filas, estratificada(N, x1, n1), estratificada(N, x2, n2), otros


def texto(plan, res, ficheros, duplicadas, filas, est, est2, otros) -> str:
    total = int(plan["total_corridas"])
    hechas = len(res)
    L = [f"  M-A3 · lectura del horizonte (plan {plan['huella']}, semilla "
         f"{plan['semilla']}, {len(plan['casos'])} casos)",
         f"  ficheros: {', '.join(ficheros)}"]
    if hechas < total:
        L += ["", "  " + "=" * 70,
              f"  MEDICION INCOMPLETA: {hechas} de {total} corridas del plan.",
              "  Lo que sigue se lee sobre las hechas; las que faltan no estan",
              "  en ningun denominador.", "  " + "=" * 70]
    else:
        L.append(f"  plan completo: {hechas} de {total} corridas")
    if duplicadas:
        L.append(f"  AVISO: {len(duplicadas)} corridas repetidas en dos JSON; "
                 f"se uso la primera: {duplicadas[:10]}")
    if CAMBIADOS:
        L.append(f"  AVISO: {len(CAMBIADOS)} corridas con un estado recalculado "
                 f"distinto del guardado al correr (indice, guardado, hoy): "
                 f"{CAMBIADOS[:10]}")
    if otros:
        L.append(f"  AVISO: estados desconocidos contados como falla: {otros}")
    L += ["", "  Criterio de §14.33 (veredicto.py, sin cambios): dentro si en teq "
          "80 y 160 max|dq| <= 1 % de E y max|dp| <= 0,5 COP/kWh; verificado "
          "con el 95 % y n >= 5.", ""]
    cab = (f"  {'regimen':<19s} {'N_h':>6s} {'plan':>5s} {'hech':>5s} "
           f"{'dentro':>6s} {'fuera':>5s} {'tope':>5s} {'integ':>5s} "
           f"{'falla':>5s} {'muert':>5s} {'sinm':>5s} {'recor':>5s} "
           f"{'fraccion':>8s} {'Wilson 95 %':>15s}  rotulo")
    L.append(cab)
    for f in filas:
        fr = ("   -    " if f["hechas"] == 0 else f"{100 * f['fraccion']:7.1f}%")
        wi = ("       -       " if f["hechas"] == 0 else
              f"[{100 * f['wilson_bajo']:5.1f}; {100 * f['wilson_alto']:5.1f}]")
        L.append(f"  {f['regimen']:<19s} {f['N_h']:6d} {f['plan']:5d} "
                 f"{f['hechas']:5d} {f['dentro']:6d} {f['fuera']:5d} "
                 f"{f['no_llega_tope']:5d} {f['no_llega_integrador']:5d} "
                 f"{f['falla']:5d} {f['trabajador_muerto']:5d} "
                 f"{f['sin_mercado']:5d} {f['recorte_movio']:5d} {fr} {wi}  "
                 f"{f['rotulo']}")
    tot = {e: sum(f[e] for f in filas) for e in ESTADOS}
    L.append(f"  {'total':<19s} {sum(f['N_h'] for f in filas):6d} "
             f"{sum(f['plan'] for f in filas):5d} "
             f"{sum(f['hechas'] for f in filas):5d} {tot['dentro']:6d} "
             f"{tot['fuera']:5d} {tot['no_llega_tope']:5d} "
             f"{tot['no_llega_integrador']:5d} {tot['falla']:5d} "
             f"{tot['trabajador_muerto']:5d} {tot['sin_mercado']:5d} "
             f"{tot['recorte_movio']:5d}")
    L += ["",
          "  tope = no llega a teq 160 por el tope de la corrida; integ = el "
          "integrador paro sin exito (mensaje en el JSON); falla = excepcion "
          "(traza completa en el JSON); muert = trabajador muerto (fallo de la "
          "maquina); sinm = el arnes no vio mercado; recor = el recorte movio "
          "el reposo. Todas cuentan como no dentro.", ""]
    if est["sin_horas"]:
        L.append(f"  AVISO: estratos sin ninguna hora hecha, fuera de la "
                 f"fraccion: {', '.join(est['sin_horas'])}")
    L.append(f"  FRACCION PONDERADA DEL HORIZONTE (W_h = N_h/N): "
             f"{100 * est['p']:.1f} % +- {100 * est['semiancho']:.1f} puntos "
             f"(95 %: [{100 * est['bajo']:.1f}; {100 * est['alto']:.1f}]), "
             f"todas las hechas en el denominador")
    L.append(f"  sensibilidad sin los trabajadores muertos: "
             f"{100 * est2['p']:.1f} % +- {100 * est2['semiancho']:.1f} puntos")
    verif = [f["regimen"] for f in filas if f["rotulo"].startswith("reposo verificado")]
    L.append(f"  regimenes verificados con el criterio fijado: "
             f"{', '.join(verif) if verif else 'ninguno'}")
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("carpeta")
    ap.add_argument("--json", nargs="*", default=None)
    ap.add_argument("--salida", default=None)
    ap.add_argument("--csv", default=None)
    args = ap.parse_args(argv)
    carpeta = Path(args.carpeta).resolve()
    salida = Path(args.salida).resolve() if args.salida else None
    csv_p = Path(args.csv).resolve() if args.csv else None
    jsons = [str(Path(j).resolve()) for j in args.json] if args.json else None
    plan, res, ficheros, dup = lee(carpeta, jsons)
    if not res:
        print("  NINGUNA CORRIDA HECHA: no hay nada que leer")
        return 3
    filas, est, est2, otros = tabla(plan, res)
    t = texto(plan, res, ficheros, dup, filas, est, est2, otros)
    print(t)
    if salida:
        salida.write_text(t, encoding="utf-8")
        print(f"  escrito {salida}")
    if csv_p:
        with open(csv_p, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(filas[0]) + [
                "fraccion_ponderada", "semiancho", "ic_bajo", "ic_alto"])
            w.writeheader()
            for f in filas:
                w.writerow(dict(f, fraccion_ponderada=est["p"],
                                semiancho=est["semiancho"], ic_bajo=est["bajo"],
                                ic_alto=est["alto"]))
        print(f"  escrito {csv_p}")
    return 4 if len(res) < int(plan["total_corridas"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
