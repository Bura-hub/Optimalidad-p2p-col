"""Informe de todo lo que no termino en las corridas de Chacon (A y B) y en
K-5, y por que, con lo que difiere de `Documentos/copy/JoinFinal.m`.

Requisito del autor (14-dic-2026): poder replicar, y si algo falla,
determinarlo con precision y reportarlo; lo que no se pueda arreglar se
reporta en detalle, para que se sepa por que no pudo ejecutarse como lo
determinaba Chacon.

    python -u reformateo/documento/scripts/chacon_2026-12/informe_fallos.py \\
        --horizonte SALIDAS_SERVIDOR/chacon_2026-12/horizonte \\
        --completo SALIDAS_SERVIDOR/chacon_2026-12/completo \\
        --completo SALIDAS_SERVIDOR/chacon_2026-12/completo_iguales \\
        --reposo SALIDAS_SERVIDOR/matriz_reposo \\
        --k5 SALIDAS_SERVIDOR/chacon_2026-12/k5 \\
        --salida SALIDAS_SERVIDOR/chacon_2026-12/INFORME_FALLOS.md

Cada parte es opcional: el informe dice que no se leyo lo que no se le dio
y que falta lo que se le dio y no esta. Solo LEE las salidas y escribe el
informe (un .md y, con --csv, la lista de horas no terminadas).

QUE CUENTA COMO NO TERMINADO.
  A (M-A3): toda corrida cuyo estado no es «dentro»: fuera de tolerancia, no
     llega a teq 160 (por el tope o el integrador), falla con traza,
     trabajador muerto, sin mercado en el arnes, recorte que mueve el reposo.
  B (acoplado): toda hora del almacen con `resuelta` falsa y un motivo que no
     es «sin mercado esa hora» (vencida por el plazo, excepcion, integrador
     sin exito, solucion o trayectoria no finita), mas las horas en que el
     reposo del canon tiene mercado y el acoplado dice que no (otra lectura
     de la hora), y los casos sin almacen o sin la linea [D38].
  K-5: toda evaluacion con motivo (falla) y los controles en rojo.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
CONS = RAIZ / "reformateo" / "documento" / "scripts" / "sonda" / "consenso"
for _p in (RAIZ, CONS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

CASOS = ("E0", "E1", "E2", "E3", "E4", "E5", "P1", "P2", "K1", "I1", "N1",
         "CV2", "SINU")
SIN_MERCADO = "sin mercado esa hora"

# Lo que hace JoinFinal.m (Documentos/copy/JoinFinal.m, lineas citadas) frente
# a lo que hace cada corrida. Fuentes de la columna de la tesis:
# core/coupled_ode_convergence.py, main_simulation.py (opciones) y
# reformateo/documento/scripts/sonda/consenso/{arnes,medicion_horizonte}.py.
DIFERENCIAS = [
    ("Integrador",
     "ode15s (l. 139), RelTol = AbsTol = 1e-6 (l. 136)",
     "LSODA, rtol = atol = 1e-6 (arnes._avanza_tramo; H-51)",
     "LSODA de solve_ivp, rtol = atol = 1e-6 (coupled_ode_convergence, l. 444-464 y 1046)",
     "ode15s es de MATLAB y no esta en scipy; LSODA es el rigido automatico mas cercano. Las tolerancias son las mismas"),
    ("Horizonte t",
     "t_span = [0; 0,01] con 500 puntos (l. 128-129)",
     "hasta t = 0,16 con k = 1 000, es decir teq 160 (cortes en teq 0 a 160)",
     "t = 0,05 (--t-span-acoplado, defecto), 500 puntos",
     "A busca el reposo, que en las horas rigidas no llega en 0,01; B usa el horizonte corto como la autora, 5 veces el de JoinFinal.m (CAL-48)"),
    ("Aceleracion k",
     "1 (no existe)",
     "1 000 en precios, gamma y replicador del vendedor (arnes, docstring)",
     "1",
     "Solo A. Un resultado de A dice que la dinamica ACELERADA llega, no la del modelo base a su velocidad (CANON l. 4725)"),
    ("Termino entropico mu",
     "0 (no existe)",
     "1 COP/kWh (D49)",
     "0",
     "Solo A: regulariza las horas con varios repartos optimos"),
    ("Arranque de cantidades",
     "a partes iguales: D_i/J o G_j/I (l. 75-97)",
     "factible: en proporcion al deficit (defecto de arnes.construye, D45)",
     "factible (defecto, D45); en E0 tambien 'iguales' (--arranque-acoplado iguales), el de JoinFinal.m",
     "Con 'iguales' la dinamica cae en horas simetricas de las que no sale (H-85, H-86); por eso E0 se corre con los dos"),
    ("Arranque de precios",
     "pii0 = Pgs·I/(I + 1) para todos (l. 101-103)",
     "presupuesto sigma: piso + (I-1)/I·(techo - piso) (D50)",
     "c136 (defecto, --nivel-acoplado)",
     "Los precios de B no se comparan uno a uno con la forma cerrada (s2 §1.1)"),
    ("Piso del vendedor",
     "un escalar de los datos de la prueba",
     "el del vendedor marginal (D63)",
     "el menor de la hora (--piso-juego minimo, H-49)",
     "En A es la palanca de M-A; en B, el de siempre"),
    ("Filtros tau y tau3",
     "tau = 0,001, tau3 = 0,01 (l. 132-133)",
     "los del motor (copia de _rhs)",
     "los del motor, que reproducen l. 132-133 (coupled_ode_convergence, l. 627-628)",
     "Iguales"),
    ("Datos",
     "una hora de prueba de 6 prosumidores (Prueba3Prosumidores6)",
     "horas reales del MTE de los 13 casos (muestra estratificada)",
     "las 6 144 horas de cada caso",
     "Es lo que se quiere medir"),
    ("Tope de tiempo",
     "ninguno",
     "10 800 s por hora; la cortada cuenta como no llega",
     "15 min por hora (--plazo-hora 15, D24); la vencida queda sin mercado y se cuenta",
     "Sin tope una hora rigida puede tardar dias (H-51)"),
]


def md_tabla(cab, filas) -> list:
    out = ["| " + " | ".join(cab) + " |", "|" + "---|" * len(cab)]
    for f in filas:
        out.append("| " + " | ".join(str(x).replace("|", "/").replace("\n", " ")
                                     for x in f) + " |")
    return out


# ── A ──────────────────────────────────────────────────────────────────────
def parte_a(carpeta: Path, filas_csv: list) -> list:
    L = ["## Corrida A · M-A3 (fraccion de horas que llegan)", ""]
    if not carpeta.is_dir():
        return L + [f"**No esta la carpeta** `{carpeta}`: no se leyo nada de A.", ""]
    plan_p = carpeta / "plan_horizonte.json"
    if not plan_p.is_file():
        return L + [f"**Falta** `{plan_p.name}` en `{carpeta}`.", ""]
    import medicion_horizonte as MH
    plan = json.loads(plan_p.read_text(encoding="utf-8"))
    res = {}
    ficheros = sorted(carpeta.glob("m_a3*.json"))
    for f in ficheros:
        for r in json.loads(f.read_text(encoding="utf-8")):
            r["_fichero"] = f.name
            res.setdefault(int(r["plan_indice"]), r)
    prov = sorted(carpeta.glob("procedencia_*.json"))
    L += [f"- Plan `{plan['huella']}`, semilla {plan['semilla']}, "
          f"{plan['total_corridas']} corridas; hechas {len(res)} en "
          f"{len(ficheros)} JSON; tope por corrida {plan['tope_s']:g} s.",
          f"- Orden para rehacer el plan: `{plan.get('orden', '?')}`."]
    for p in prov:
        d = json.loads(p.read_text(encoding="utf-8"))
        L.append(f"- Noche `{p.stem}`: commit `{d.get('commit')}`, Python "
                 f"{d.get('python')}, numpy {d.get('numpy')}, scipy "
                 f"{d.get('scipy')}, pandas {d.get('pandas')}, host "
                 f"{d.get('host')}; cambios sin commit: "
                 f"{(d.get('cambios_sin_commit') or 'ninguno').replace(chr(10), '; ')}.")
    faltan = [i for i in range(int(plan["total_corridas"])) if i not in res]
    if faltan:
        L.append(f"- **Sin correr: {len(faltan)} corridas del plan** "
                 f"(primeros indices {faltan[:20]}). No estan en ningun "
                 f"denominador.")
    L.append("")
    cuenta = {}
    no_ok = []
    for i, r in sorted(res.items()):
        e, causa = MH.estado_de(r)
        sp = r["spec"]
        cuenta.setdefault((sp["caso"], sp["grupo"]), {}).setdefault(e, 0)
        cuenta[(sp["caso"], sp["grupo"])][e] += 1
        if e != "dentro":
            no_ok.append((i, r, e, causa))
    estados = sorted({e for d in cuenta.values() for e in d})
    L += ["### Estados por caso y regimen", ""]
    filas = []
    for (c, g), d in sorted(cuenta.items()):
        filas.append([c, g] + [d.get(e, 0) for e in estados])
    L += md_tabla(["caso", "regimen"] + estados, filas) + [""]
    L += [f"### Las {len(no_ok)} corridas que no quedaron dentro", ""]
    for i, r, e, causa in no_ok:
        sp = r["spec"]
        up = r.get("ultimo_punto") or {}
        ent = r.get("entorno") or {}
        L.append(f"- **[{i}] {sp['caso']} {sp['fecha']} · {sp['grupo']} · "
                 f"{e}**. {causa.splitlines()[0] if causa else ''}")
        L.append(f"  - teq alcanzado {r.get('teq_alcanzado', 0):g}; ultimo "
                 f"punto {up}; segundos {r.get('seg', 0):.0f}; mensaje del "
                 f"integrador `{r.get('msg', '')}`; fichero {r['_fichero']}; "
                 f"semilla {sp.get('semilla')}; commit {sp.get('commit')}; "
                 f"entorno {ent}.")
        if r.get("avisos_python"):
            L.append(f"  - avisos de Python ({r.get('avisos_python_total')}): "
                     + "; ".join(r["avisos_python"][:5]))
        if r.get("traza"):
            L += ["  - traza:", "", "```", r["traza"].rstrip(), "```", ""]
        filas_csv.append(dict(corrida="A", caso=sp["caso"], fecha=sp["fecha"],
                              regimen=sp["grupo"], estado=e,
                              causa=(causa or "").splitlines()[0][:300],
                              teq=r.get("teq_alcanzado", ""),
                              segundos=r.get("seg", "")))
    L.append("")
    return L


# ── B ──────────────────────────────────────────────────────────────────────
def lee_regimen_reposo(reposo: Path | None, caso: str) -> dict:
    if reposo is None:
        return {}
    alm = reposo / caso / "almacen"
    if not alm.is_dir():
        return {}
    from core.almacen import lee
    d = lee(alm, "m1", "horas")
    return {str(f)[:16]: (r if isinstance(r, str) else "", bool(res))
            for f, r, res in
            zip(d["fecha"].astype(str), d["regimen"], d["resuelta"])}


def clase_motivo(m: str) -> str:
    m = str(m or "")
    if m.startswith("vencio el plazo"):
        return "vencida por el plazo (D24)"
    if m.startswith("excepcion"):
        return "excepcion (C-190)"
    if m.startswith("integrador sin exito"):
        return "integrador sin exito (D37)"
    if "no finita" in m:
        return "solucion o trayectoria no finita (C-160)"
    if m == SIN_MERCADO:
        return "sin mercado"
    return f"otro: {m[:60]}"


def parte_b(carpeta: Path, reposo: Path | None, filas_csv: list) -> list:
    L = [f"## Corrida B · acoplado completo · `{carpeta.name}`", ""]
    if not carpeta.is_dir():
        return L + [f"**No esta la carpeta** `{carpeta}`: no se leyo nada.", ""]
    from core.almacen import lee
    resumen = carpeta / "RESUMEN_B.txt"
    lineas_res = (resumen.read_text(encoding="utf-8").splitlines()
                  if resumen.is_file() else [])
    filas, detalle = [], []
    for caso in CASOS:
        cdir = carpeta / caso
        if not cdir.is_dir():
            continue
        alm = cdir / "almacen"
        log = sorted(cdir.glob("*.log"))
        d38 = ""
        for lg in log:
            for ln in lg.read_text(encoding="utf-8", errors="replace").splitlines():
                if "[D38]" in ln:
                    d38 = ln.strip()
        salio = [ln for ln in lineas_res if re.search(rf"\b{caso}\b.*salio", ln)]
        if not alm.is_dir():
            filas.append([caso, "-", "-", "-", "-", "SIN ALMACEN",
                          salio[-1] if salio else "", d38 or "sin [D38]"])
            continue
        try:
            h = lee(alm, "m1", "horas")
        except Exception as exc:                              # noqa: BLE001
            filas.append([caso, "-", "-", "-", "-",
                          f"almacen ilegible: {type(exc).__name__}: {exc}",
                          salio[-1] if salio else "", d38])
            continue
        reg = lee_regimen_reposo(reposo, caso)
        n = len(h)
        resu = int(h["resuelta"].fillna(False).astype(bool).sum())
        clases = {}
        distinto = 0
        for f, ok, m in zip(h["fecha"].astype(str), h["resuelta"], h["motivo"]):
            if bool(ok):
                continue
            k = clase_motivo(m)
            r_rep, ok_rep = reg.get(str(f)[:16], ("", False))
            if k == "sin mercado":
                if ok_rep and r_rep not in ("", "sin_mercado", "sin_ganancia"):
                    distinto += 1
                    detalle.append((caso, str(f)[:16], r_rep,
                                    "el reposo del canon tiene mercado y el acoplado no",
                                    str(m)))
                continue
            clases[k] = clases.get(k, 0) + 1
            detalle.append((caso, str(f)[:16], r_rep or "?", k, str(m)))
        filas.append([caso, n, resu, sum(clases.values()), distinto,
                      "; ".join(f"{k}: {v}" for k, v in sorted(clases.items()))
                      or "ninguna", salio[-1] if salio else "",
                      d38 or "sin [D38] en el registro"])
    L += md_tabla(["caso", "horas", "resueltas", "no terminadas", "mercado distinto del reposo",
                   "por que", "salida (RESUMEN_B)", "linea [D38]"], filas) + [""]
    por_reg = {}
    for caso, f, r, k, m in detalle:
        por_reg.setdefault((r, k), 0)
        por_reg[(r, k)] += 1
    if por_reg:
        L += ["### Por regimen del reposo del canon", ""]
        L += md_tabla(["regimen (reposo)", "motivo", "horas"],
                      [[r, k, v] for (r, k), v in sorted(por_reg.items())]) + [""]
    L += [f"### Las {len(detalle)} horas, una por una", ""]
    for caso, f, r, k, m in detalle[:2000]:
        L.append(f"- {caso} {f} · {r} · {k}: `{m[:400]}`")
        filas_csv.append(dict(corrida=f"B/{carpeta.name}", caso=caso, fecha=f,
                              regimen=r, estado=k, causa=m[:300], teq="",
                              segundos=""))
    if len(detalle) > 2000:
        L.append(f"- ... y {len(detalle) - 2000} mas (todas en el CSV)")
    L.append("")
    return L


# ── K-5 ────────────────────────────────────────────────────────────────────
def parte_k5(carpeta: Path, filas_csv: list) -> list:
    L = ["## K-5 · tratamientos de los datos faltantes", ""]
    f = carpeta / "k5_tratamientos.csv"
    if not f.is_file():
        return L + [f"**No esta** `{f}`.", ""]
    with open(f, encoding="utf-8") as fh:
        filas = list(csv.DictReader(fh))
    malas = [r for r in filas if r.get("motivo")]
    L.append(f"- {len(filas)} evaluaciones; {len(malas)} con falla.")
    for r in malas:
        L.append(f"  - {r['caso']} {r['tratamiento']}: `{r['motivo'][:400]}`")
        filas_csv.append(dict(corrida="K5", caso=r["caso"], fecha="",
                              regimen="", estado="falla",
                              causa=r["motivo"][:300], teq="", segundos=""))
    v = carpeta / "veredicto.txt"
    if v.is_file():
        txt = v.read_text(encoding="utf-8")
        for ln in txt.splitlines():
            if "CONTROL" in ln.upper():
                L.append(f"- {ln.strip()}")
    L.append("")
    return L


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--horizonte", default=None)
    ap.add_argument("--completo", action="append", default=[])
    ap.add_argument("--reposo", default=None)
    ap.add_argument("--k5", default=None)
    ap.add_argument("--salida", required=True)
    ap.add_argument("--csv", default=None)
    args = ap.parse_args(argv)
    salida = Path(args.salida).resolve()
    filas_csv = []
    L = ["# Informe de fallos · corridas de Chacon y K-5", "",
         f"Generado {datetime.now().isoformat(timespec='seconds')} por "
         f"`informe_fallos.py`. Solo lee salidas; nada se descarta.", ""]
    L += ["## Lo que difiere de `Documentos/copy/JoinFinal.m`", ""]
    L += md_tabla(["Aspecto", "JoinFinal.m", "Corrida A (arnes)",
                   "Corrida B (acoplado)", "Por que"],
                  [list(d) for d in DIFERENCIAS]) + [""]
    if args.horizonte:
        L += parte_a(Path(args.horizonte).resolve(), filas_csv)
    else:
        L += ["## Corrida A", "", "No se pidio (--horizonte).", ""]
    rep = Path(args.reposo).resolve() if args.reposo else None
    if rep is not None and not rep.is_dir():
        L += [f"AVISO: no esta el reposo `{rep}`; B sale sin regimen.", ""]
        rep = None
    for c in args.completo:
        L += parte_b(Path(c).resolve(), rep, filas_csv)
    if not args.completo:
        L += ["## Corrida B", "", "No se pidio (--completo).", ""]
    if args.k5:
        L += parte_k5(Path(args.k5).resolve(), filas_csv)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"  escrito {salida} ({len(filas_csv)} elementos no terminados)")
    if args.csv:
        with open(Path(args.csv).resolve(), "w", newline="",
                  encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["corrida", "caso", "fecha",
                                               "regimen", "estado", "causa",
                                               "teq", "segundos"])
            w.writeheader()
            w.writerows(filas_csv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
