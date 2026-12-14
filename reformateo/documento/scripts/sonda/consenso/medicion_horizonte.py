"""M-A3: la fraccion de horas del horizonte en que la dinamica llega a la
forma cerrada, con una muestra estratificada de los 13 casos (Corrida A).

Actividades 1.1 y 4.2. Decision D-5 del autor (14-dic-2026) y diseno
`Documentos/Tesis_entrega/revision_2026-12-14/tratamientos/s2_chacon_diseno.md`
(§1.3, §2.3 y §6): los 13 casos, 2 noches, +-5,3 puntos al 95 %.

QUE MIDE. Lo mismo que M-A2 (CANON §14.33) con el MISMO criterio, fijado de
antemano y aplicado por `veredicto.cuenta_hora`: una hora esta dentro si en teq
80 y en teq 160 max|q - q_cerrada| <= 1 % de E y max|p - p_cerrada| <= 0,5
COP/kWh; una hora sin teq 160 cuenta como «no llega» y sigue en el
denominador; un regimen queda como «reposo verificado» con el 95 % o mas de
sus horas dentro y cinco como minimo. La misma dinamica: mu = 1 (D49), precios
desde el presupuesto sigma (D50), piso del vendedor marginal (D63), arnes
acelerado k = 1 000 con `rtol = atol = 1e-6` (H-51), tope de 10 800 s.

LO QUE CAMBIA FRENTE A M-A2 (solo el plan):
  1. SIN PARADA POR FUTILIDAD. Este guion no define `omite`: todas las horas
     del plan se corren, y la fraccion se puede estimar (CANON l. 4718).
  2. MUESTRA ESTRATIFICADA DEL HORIZONTE. Los estratos son los siete
     regimenes con mercado, sobre las 15 365 horas de los 13 almacenes del
     canon (la poblacion de cada estrato junta los 13 casos). Dentro de cada
     estrato, muestreo aleatorio simple sin reemplazo con semilla fija.
     Reparto optimo con costo (n_h proporcional a N_h·sqrt(p_h(1-p_h))/
     sqrt(c_h), minimo 5), con p_h de CANON §14.33 y c_h, la media de
     segundos por hora de M-A2 (s2 §2.1).
  3. ORDEN BARAJADO Y PROPORCIONAL. Cada estrato se recorre en el orden de su
     permutacion aleatoria, y los estratos se intercalan en proporcion a su
     n_h (clave (i + 0,5)/n_h). Una noche cortada deja una muestra
     estratificada valida, sin la inclinacion hacia abril de M-A2.
  4. REANUDABLE SIN --desde. `corre` lee los JSON que ya hay en la carpeta,
     salta las corridas hechas (por indice del plan y con la misma huella del
     plan) y escribe un JSON NUEVO por noche: nunca pisa uno anterior.
  5. TODO QUEDA ESCRITO. Cada corrida guarda su estado final (dentro, fuera,
     no llega por el tope, sin exito del integrador, falla con la traza
     completa, trabajador muerto), los avisos de Python capturados (p. ej.
     «Unexpected istate in LSODA»), el teq alcanzado, las evaluaciones, los
     segundos, la semilla, el commit y las versiones. Nada se descarta: los
     fallos cuentan en los denominadores (`lectura_horizonte.py`).

ORDENES (de la raiz del repositorio):

    # 1. planificar (minutos; comprueba cada hora contra el almacen con el arnes)
    python -u reformateo/documento/scripts/sonda/consenso/medicion_horizonte.py \\
        planifica --matriz SALIDAS_SERVIDOR/matriz_reposo --salida-dir OUT \\
        --semilla 20261214 --presupuesto-h 260
    # 2. correr (cada noche la misma orden: retoma sola)
    python -u reformateo/documento/scripts/sonda/consenso/medicion_horizonte.py \\
        corre --salida-dir OUT --procesos 16 --tope-total 23400
    # 3. leer
    python -u reformateo/documento/scripts/sonda/consenso/lectura_horizonte.py OUT

Tambien funciona con `corre_mediciones.py --medicion medicion_horizonte
--horas OUT` (el protocolo de siempre: `specs(horas)`), pero sin la traza
completa ni la reanudacion automatica; la orden recomendada es `corre`.

ESCRIBE SOLO EN --salida-dir: `plan_horizonte.json`, los `horas_<caso>.json`
(formato de `selecciona_horas.py`) y los `m_a3_<fecha>.json`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import time
import traceback
import warnings
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[4]
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

MEDICION = "M-A3"
QUE_DECIDE = ("fraccion de horas del horizonte en que la dinamica llega a la "
              "forma cerrada; muestra estratificada de los 13 casos, sin "
              "parada por futilidad")

REGIMENES = ("cuantal", "compradores_cortos", "excluidos", "un_comprador",
             "suma_no_cabe", "interiores", "topados")
CASOS = ("E0", "E1", "E2", "E3", "E4", "E5", "P1", "P2", "K1", "I1", "N1",
         "CV2", "SINU")
FAMILIA = "V3a acelerada"
MU = 1.0
K = 1000.0
CORTES = [0, 2e-3, 5e-3, 1e-2, 2e-2, 4e-2, 8e-2, 0.16]
TOPE_S = 10800.0
SEMILLA = 20261214
MINIMO = 5
# p_h: fraccion dentro por regimen en M-A2 (CANON §14.33, tabla 1).
P_PREVIA = {"cuantal": 23 / 27, "compradores_cortos": 12 / 20,
            "excluidos": 13 / 16, "un_comprador": 12 / 17,
            "suma_no_cabe": 4 / 11, "interiores": 31 / 40, "topados": 4 / 10}
# c_h: segundos medios por hora de M-A2, con el tope (s2_chacon_diseno §2.1).
C_PREVIO = {"excluidos": 12.0, "un_comprador": 697.0, "cuantal": 1451.0,
            "interiores": 2623.0, "topados": 6446.0, "suma_no_cabe": 7652.0,
            "compradores_cortos": 7799.0}
DESCARTE_MAXIMO = 0.30
PLAN = "plan_horizonte.json"


# ── entorno y procedencia ──────────────────────────────────────────────────
def _git(*a) -> str:
    try:
        return subprocess.run(["git", *a], cwd=RAIZ, capture_output=True,
                              text=True, timeout=60).stdout.strip()
    except Exception as exc:                                  # noqa: BLE001
        return f"(git no disponible: {type(exc).__name__}: {exc})"


def procedencia() -> dict:
    import numpy
    import scipy
    import pandas
    guiones = ["medicion_horizonte.py", "lectura_horizonte.py",
               "corre_mediciones.py", "veredicto.py", "arnes.py",
               "preparacion.py", "selecciona_horas.py"]
    sha = {}
    for g in guiones:
        p = AQUI / g
        sha[g] = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() \
            else "(no esta)"
    return dict(commit=_git("rev-parse", "HEAD"),
                cambios_sin_commit=_git("status", "--porcelain", "--",
                                        "reformateo", "core", "data",
                                        "gsa_directo", "main_simulation.py"),
                python=platform.python_version(), numpy=numpy.__version__,
                scipy=scipy.__version__, pandas=pandas.__version__,
                host=platform.node(), sha256_guiones=sha,
                mte_root=os.environ.get("MTE_ROOT", "(defecto del arnes)"),
                fecha=datetime.now().isoformat(timespec="seconds"))


# ── el reparto de la muestra ───────────────────────────────────────────────
def reparto(N: dict, presupuesto_s: float, p=None, c=None,
            minimo: int = MINIMO) -> dict:
    """n_h optimo con costo: n_h = C·N_h·S_h/sqrt(c_h) / sum(N_h·S_h·sqrt(c_h)),
    S_h = sqrt(p_h(1-p_h)); los estratos que pasan de N_h van al censo y los
    que bajan del minimo, al minimo, y se reparte otra vez el resto."""
    p = p or P_PREVIA
    c = c or C_PREVIO
    for h in N:
        if h not in p or h not in c:
            raise ValueError(f"estrato {h!r} sin p_h o c_h previos")
    fijo, n = {}, {}
    for _ in range(50):
        libres = [h for h in N if h not in fijo and N[h] > 0]
        resto = presupuesto_s - sum(fijo[h] * c[h] for h in fijo)
        den = sum(N[h] * math.sqrt(p[h] * (1 - p[h])) * math.sqrt(c[h])
                  for h in libres)
        n = {h: (resto * N[h] * math.sqrt(p[h] * (1 - p[h])) / math.sqrt(c[h])
                 / den if den > 0 else 0.0) for h in libres}
        cambio = False
        for h in libres:
            tope_h = min(N[h], max(minimo, 0))
            if n[h] >= N[h]:
                fijo[h] = N[h]
                cambio = True
            elif n[h] < tope_h:
                fijo[h] = tope_h
                cambio = True
        if not cambio:
            break
    n.update(fijo)
    fuera = {}
    for h in N:
        v = n.get(h, 0)
        fuera[h] = int(min(N[h], max(min(minimo, N[h]), round(v))))
    return fuera


def semiancho_previsto(N: dict, n: dict, p=None) -> float:
    """Semiancho al 95 % de la fraccion ponderada (puntos), con correccion
    por poblacion finita y las p_h previas. Solo para dimensionar."""
    p = p or P_PREVIA
    Nt = sum(N.values())
    v = 0.0
    for h in N:
        if n[h] <= 0:
            continue
        W = N[h] / Nt
        v += W * W * p[h] * (1 - p[h]) / n[h] * (1 - n[h] / N[h])
    return 100 * 1.96 * math.sqrt(v)


def lee_n(texto: str) -> dict:
    fuera = {}
    for parte in (texto or "").split(","):
        if not parte.strip():
            continue
        r, v = parte.split(":")
        r = r.strip()
        if r not in REGIMENES:
            raise ValueError(f"HORIZONTE_N: {r!r} no es un regimen "
                             f"({REGIMENES})")
        fuera[r] = int(v)
    return fuera


# ── el orden del plan ──────────────────────────────────────────────────────
def intercala(por_estrato: dict) -> list:
    """[(estrato, i)] con los estratos intercalados en proporcion a su
    tamano: cada prefijo del plan es una muestra estratificada parecida a la
    entera (clave (i + 0,5)/n_h, y el orden de REGIMENES en el empate)."""
    claves = []
    for r in REGIMENES:
        lista = por_estrato.get(r) or []
        n = len(lista)
        for i in range(n):
            claves.append(((i + 0.5) / n, REGIMENES.index(r), r, i))
    claves.sort()
    return [(r, i) for _k, _o, r, i in claves]


def _spec(caso, fecha, regimen, orden, n_plan, meta) -> dict:
    return dict(medicion=MEDICION, familia=FAMILIA, caso=caso, fecha=fecha,
                grupo=regimen, etq=f"V3a k{K:g}",
                var=dict(mu_ent=MU, k_lento=K), cortes=list(CORTES),
                tope=float(meta.get("tope_s", TOPE_S)), nivel="sigma",
                piso_juego="marginal", orden_estrato=int(orden),
                n_plan_grupo=int(n_plan),
                semilla=meta.get("semilla"), plan_huella=meta.get("huella"))


def specs(horas, meta=None) -> list:
    """Las especificaciones del plan, deterministas: de los horas_<caso>.json
    (cada hora lleva `orden`, su posicion en la permutacion de su estrato) y
    del plan (semilla, tope y huella) si se da."""
    meta = meta or {}
    por = {r: [] for r in REGIMENES}
    for caso in sorted(horas):
        for r, lista in (horas[caso] or {}).items():
            if r not in por:
                continue
            for h in lista or []:
                if "orden" not in h:
                    raise ValueError(f"{caso} {r}: la hora {h.get('fecha')} no "
                                     f"trae `orden`; estos horas_<caso>.json "
                                     f"no son de `medicion_horizonte planifica`")
                por[r].append((int(h["orden"]), caso, h["fecha"]))
    for r in por:
        por[r].sort()
        ordenes = [o for o, _c, _f in por[r]]
        if len(set(ordenes)) != len(ordenes):
            raise ValueError(f"{r}: `orden` repetido en la muestra")
        vistas = {(c, f) for _o, c, f in por[r]}
        if len(vistas) != len(por[r]):
            raise ValueError(f"{r}: una hora repetida en la muestra")
    fuera = []
    for r, i in intercala(por):
        o, caso, fecha = por[r][i]
        fuera.append(_spec(caso, fecha, r, o, len(por[r]), meta))
    return fuera


def huella_plan(sp_list) -> str:
    base = [(s["grupo"], s["caso"], s["fecha"], s["orden_estrato"], s["tope"])
            for s in sp_list]
    return hashlib.sha256(json.dumps(base).encode()).hexdigest()[:16]


# ── planificar ─────────────────────────────────────────────────────────────
def planifica(args) -> int:
    import numpy as np
    matriz = Path(args.matriz).resolve()
    salida = Path(args.salida_dir).resolve()
    if (salida / PLAN).exists():
        print(f"  ya hay un plan en {salida / PLAN}: no se pisa. Usa otra "
              f"carpeta o borralo a mano si de verdad quieres otro.",
              flush=True)
        return 2
    casos = [c.strip() for c in args.casos.split(",") if c.strip()]
    # El arnes se situa en la raiz al importarse: rutas ya resueltas.
    import selecciona_horas as SH
    from core.almacen import lee
    poblacion = {r: [] for r in REGIMENES}
    por_caso = {}
    reg_alm, piso_alm = {}, {}
    for caso in casos:
        alm = matriz / caso / "almacen"
        if not alm.is_dir():
            print(f"  FALTA el almacen {alm}", flush=True)
            return 1
        horas = lee(alm, args.cobertura, "horas")
        agentes = lee(alm, args.cobertura, "agentes")
        grupos = SH.agrupa(horas, SH.vendedores_por_hora(agentes),
                           SH.compradores_por_hora(agentes))
        por_caso[caso] = {r: len(grupos.get(r, [])) for r in REGIMENES}
        for r in REGIMENES:
            poblacion[r].extend((caso, int(h)) for h in sorted(set(
                grupos.get(r, []))))
        reg_alm[caso] = {int(h): str(x or "") for h, x in
                         zip(horas["hora"].to_numpy(),
                             horas["regimen"].to_numpy())}
        piso_alm[caso] = {int(h): float(p) for h, p in
                          zip(horas["hora"].to_numpy(),
                              horas["piso_juego"].to_numpy())}
    N = {r: len(poblacion[r]) for r in REGIMENES}
    print(f"  poblacion: {sum(N.values())} horas con mercado en "
          f"{len(casos)} casos", flush=True)
    for r in REGIMENES:
        print(f"    {r:<20s} N_h = {N[r]:6d}  "
              + " ".join(f"{c}:{por_caso[c][r]}" for c in casos), flush=True)
    pedido = lee_n(args.n or os.environ.get("HORIZONTE_N", ""))
    if pedido:
        n = {r: min(N[r], pedido.get(r, 0)) for r in REGIMENES}
        fuente_n = "pedido a mano (--n o HORIZONTE_N)"
    else:
        n = reparto(N, args.presupuesto_h * 3600.0)
        fuente_n = (f"reparto optimo con costo, presupuesto "
                    f"{args.presupuesto_h:g} h de nucleo, minimo {MINIMO}")
    costo = sum(n[r] * C_PREVIO[r] for r in REGIMENES) / 3600.0
    semi = semiancho_previsto(N, n)
    print(f"  muestra: {sum(n.values())} horas ({fuente_n}); costo previsto "
          f"{costo:.0f} h de nucleo; semiancho previsto +-{semi:.1f} puntos "
          f"(previsiones con p_h y c_h de M-A2: no se citan)", flush=True)
    for r in REGIMENES:
        print(f"    {r:<20s} n_h = {n[r]:4d}", flush=True)

    import arnes as A
    import preparacion as PR
    rng = np.random.default_rng(args.semilla)
    elegidas = {c: {r: [] for r in REGIMENES} for c in casos}
    examen, avisos, excesivo = {}, [], []
    for r in REGIMENES:
        perm = rng.permutation(len(poblacion[r]))
        buenas, examinadas, motivos = 0, 0, {}
        for orden, j in enumerate(perm.tolist()):
            if buenas >= n[r]:
                break
            caso, h = poblacion[r][j]
            examinadas += 1
            dat, _m = A.carga(caso)
            idx = list(dat["idx"])
            if h >= len(idx):
                motivos["fuera de la serie del arnes"] = motivos.get(
                    "fuera de la serie del arnes", 0) + 1
                avisos.append(f"{r}: {caso} hora {h} fuera de la serie del "
                              f"arnes ({len(idx)} horas)")
                continue
            fecha = A.clave(idx[h])
            try:
                e = A.hora_de(caso, fecha)
                res = PR.resuelve(e)
            except Exception as exc:                          # noqa: BLE001
                m = f"el arnes no la resuelve ({type(exc).__name__})"
                motivos[m] = motivos.get(m, 0) + 1
                avisos.append(f"{r}: {caso} {fecha}: {type(exc).__name__}: "
                              f"{exc}\n{traceback.format_exc()}")
                continue
            mismo = reg_alm[caso].get(h, "") in (
                res.regimen, getattr(res, "regimen_cerrado", res.regimen))
            dif = abs(float(res.piso) - piso_alm[caso].get(h, float("nan")))
            if not mismo or not (dif <= SH.TOL_PISO):
                m = "otro regimen" if not mismo else "otro piso del juego"
                motivos[m] = motivos.get(m, 0) + 1
                avisos.append(f"{r}: {caso} {fecha} no coincide con el "
                              f"almacen: regimen {res.regimen} frente a "
                              f"{reg_alm[caso].get(h)}, piso "
                              f"{float(res.piso):.4f} frente a "
                              f"{piso_alm[caso].get(h, float('nan')):.4f}")
                continue
            elegidas[caso][r].append(dict(
                hora=h, fecha=fecha, regimen=res.regimen,
                regimen_cerrado=getattr(res, "regimen_cerrado", res.regimen),
                grupo=r, orden=orden, E=float(res.E), piso=float(res.piso),
                S=float(res.S), n_soluciones=int(res.n_soluciones),
                J=len(e["gn"]), I=len(e["dn"])))
            buenas += 1
        examen[r] = dict(N=N[r], n_pedido=n[r], comprobadas=buenas,
                         examinadas=examinadas,
                         descartadas=examinadas - buenas, motivos=motivos)
        print(f"    {r:<20s} -> {buenas} comprobadas de {examinadas} "
              f"examinadas ({examinadas - buenas} descartadas)", flush=True)
        if examinadas and (examinadas - buenas) / examinadas > DESCARTE_MAXIMO:
            excesivo.append(r)
        if buenas < n[r]:
            avisos.append(f"{r}: solo {buenas} de las {n[r]} pedidas")

    salida.mkdir(parents=True, exist_ok=True)
    for caso in casos:
        (salida / f"horas_{caso}.json").write_text(json.dumps(dict(
            caso=caso, almacen=str(matriz / caso / "almacen"),
            cobertura=args.cobertura, semilla=args.semilla,
            generado=datetime.now().isoformat(timespec="seconds"),
            por_regimen={r: v for r, v in elegidas[caso].items() if v},
            avisos=[]), indent=1), encoding="utf-8")
    horas = {c: {r: v for r, v in elegidas[c].items() if v} for c in casos}
    meta = dict(semilla=args.semilla, tope_s=args.tope_s)
    lista = specs(horas, meta)
    meta["huella"] = huella_plan(lista)
    plan = dict(medicion=MEDICION, semilla=args.semilla,
                matriz=str(matriz), cobertura=args.cobertura, casos=casos,
                N=N, N_por_caso=por_caso, n=n, fuente_n=fuente_n,
                presupuesto_h=args.presupuesto_h, p_previa=P_PREVIA,
                c_previo=C_PREVIO, minimo=MINIMO, tope_s=args.tope_s,
                costo_previsto_h=costo, semiancho_previsto=semi,
                total_corridas=len(lista), huella=meta["huella"],
                examen=examen, avisos=avisos, procedencia=procedencia(),
                orden=("python -u reformateo/documento/scripts/sonda/consenso/"
                       f"medicion_horizonte.py planifica --matriz {matriz} "
                       f"--salida-dir {salida} --semilla {args.semilla} "
                       f"--presupuesto-h {args.presupuesto_h:g} "
                       f"--cobertura {args.cobertura} --casos {args.casos} "
                       f"--tope-s {args.tope_s:g}"
                       + (f" --n {args.n}" if args.n else "")))
    (salida / PLAN).write_text(json.dumps(plan, indent=1), encoding="utf-8")
    print(f"  escrito {salida / PLAN}: {len(lista)} corridas, huella "
          f"{meta['huella']}", flush=True)
    for a in avisos:
        print(f"  AVISO: {a}", flush=True)
    if excesivo:
        print(f"  === DEMASIADAS HORAS DESCARTADAS en {', '.join(excesivo)} "
              f"(mas del {100 * DESCARTE_MAXIMO:.0f} %): el arnes y el almacen "
              f"no ven la misma serie. No se corre hasta aclararlo. ===",
              flush=True)
        return 1
    return 0


# ── correr una hora, sin perder nada ───────────────────────────────────────
def estado_de(res) -> tuple:
    """(estado, causa) de una corrida, con el juicio de `veredicto.py`.
    Estados: dentro, fuera, no_llega_tope, no_llega_integrador, falla,
    trabajador_muerto, sin_mercado, recorte_movio, omitida."""
    import veredicto as V
    msg = str(res.get("msg", ""))
    if res.get("omitida"):
        return "omitida", msg
    if V.es_muerto(res):
        return "trabajador_muerto", msg
    if V.es_falla(res):
        return "falla", (msg + ("\n" + res["traza"] if res.get("traza")
                                else ""))
    if msg == "sin mercado":
        return "sin_mercado", "; ".join(res.get("avisos", []))
    if res.get("recorte_movio"):
        return "recorte_movio", "el recorte movio el reposo de la hora"
    c = V.cuenta_hora([res], "cerrada")
    if c["juzgada"]:
        if c["dentro"]:
            return "dentro", "dentro en teq 80 y 160"
        return "fuera", (f"fuera de tolerancia: peor dq {c['peor_dq']:.3g} "
                         f"kWh, peor dp {c['peor_dp']:.3g} COP/kWh")
    teq = res.get("teq_alcanzado", 0.0)
    if msg.startswith("tope"):
        return "no_llega_tope", f"{msg}; llego a teq {teq:g}"
    return "no_llega_integrador", f"{msg}; llego a teq {teq:g}"


def _rss_max_kb():
    try:
        import resource
        return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    except Exception:                                         # noqa: BLE001
        return None


def trabajo_con_traza(spec):
    """`corre_mediciones.trabajo` con la traza completa si falla, los avisos
    de Python capturados (los del integrador incluidos) y el estado final."""
    import numpy
    import scipy
    import corre_mediciones as CM
    t0 = time.perf_counter()
    entorno = dict(python=platform.python_version(), numpy=numpy.__version__,
                   scipy=scipy.__version__, host=platform.node(),
                   pid=os.getpid())
    with warnings.catch_warnings(record=True) as avisos_py:
        warnings.simplefilter("always")
        try:
            res = CM.trabajo(spec)
        except Exception as exc:                              # noqa: BLE001
            res = dict(spec=spec, msg=f"FALLA {type(exc).__name__}: {exc}",
                       traza=traceback.format_exc(), filas=[], veredicto={},
                       cerrada={}, seg=time.perf_counter() - t0)
    textos = []
    for w in avisos_py:
        t = f"{w.category.__name__}: {w.message} ({Path(str(w.filename)).name}:{w.lineno})"
        if t not in textos:
            textos.append(t)
    res["avisos_python"] = textos[:50]
    res["avisos_python_total"] = len(avisos_py)
    res["entorno"] = entorno
    res["rss_max_proceso_kb"] = _rss_max_kb()
    filas = res.get("filas") or []
    res["ultimo_punto"] = (dict(t=filas[-1]["t"], teq=filas[-1]["teq"],
                                nfev=filas[-1]["nfev"], seg=filas[-1]["seg"])
                           if filas else None)
    res["estado"], res["causa"] = estado_de(res)
    return res


# ── reanudar ───────────────────────────────────────────────────────────────
def lee_hechos(salida: Path, huella: str) -> tuple:
    """({plan_indice: estado}, [ficheros]) de los m_a3*.json de la carpeta.
    Un JSON de otro plan (otra huella) para la corrida: no se mezclan."""
    hechos, ficheros = {}, []
    for f in sorted(salida.glob("m_a3*.json")):
        datos = json.loads(f.read_text(encoding="utf-8"))
        ficheros.append(f.name)
        for r in datos:
            h = r.get("spec", {}).get("plan_huella")
            if h != huella:
                raise SystemExit(f"  {f.name} es de otro plan (huella {h}, "
                                 f"este es {huella}): no se mezclan. Sale con 2.")
            hechos.setdefault(int(r["plan_indice"]), r.get("estado", "?"))
    return hechos, ficheros


def corre(args) -> int:
    import corre_mediciones as CM
    salida = Path(args.salida_dir).resolve()
    plan_p = salida / PLAN
    if not plan_p.is_file():
        print(f"  no hay {plan_p}: primero `planifica`", flush=True)
        return 2
    plan = json.loads(plan_p.read_text(encoding="utf-8"))
    horas = CM.carga_horas(salida)
    lista = specs(horas, dict(semilla=plan["semilla"], tope_s=plan["tope_s"],
                              huella=plan["huella"]))
    if huella_plan(lista) != plan["huella"] or len(lista) != plan["total_corridas"]:
        print(f"  los horas_<caso>.json no dan el plan escrito (huella "
              f"{huella_plan(lista)} frente a {plan['huella']}): sale con 2",
              flush=True)
        return 2
    prov = procedencia()
    for sp in lista:
        sp["commit"] = prov["commit"]
    hechos, previos = lee_hechos(salida, plan["huella"])
    total = len(lista)
    pendientes = [(i, sp) for i, sp in enumerate(lista) if i not in hechos]
    print(f"{MEDICION}: {QUE_DECIDE}", flush=True)
    print(f"  commit {prov['commit']}; python {prov['python']}, numpy "
          f"{prov['numpy']}, scipy {prov['scipy']}, pandas {prov['pandas']}; "
          f"host {prov['host']}", flush=True)
    if prov["cambios_sin_commit"]:
        print(f"  cambios sin commit:\n{prov['cambios_sin_commit']}", flush=True)
    print(f"  plan {plan['huella']}, semilla {plan['semilla']}: {total} "
          f"corridas; hechas antes {len(hechos)} (en {', '.join(previos) or 'ninguno'}); "
          f"por correr {len(pendientes)}; {args.procesos} procesos; tope "
          f"total {args.tope_total:g} s", flush=True)
    if not pendientes:
        print("  PLAN COMPLETO: no queda nada que correr", flush=True)
        return 0
    if args.maximo:
        pendientes = pendientes[:args.maximo]
        print(f"  --maximo {args.maximo}: solo las primeras {len(pendientes)} "
              f"pendientes (humo)", flush=True)
    sello = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    destino = salida / f"m_a3_{sello}.json"
    (salida / f"procedencia_{sello}.json").write_text(
        json.dumps(prov, indent=1), encoding="utf-8")
    r = CM.corre_plan(pendientes, total, args.procesos, destino,
                      tope_total=args.tope_total,
                      trabajo_fn=trabajo_con_traza,
                      por_proceso_gb=args.memoria_por_proceso)
    # Las anotadas por corre_plan sin pasar por el trabajo (trabajador muerto)
    # tambien llevan estado: se reescribe el JSON con el de todas.
    for res in r["resultados"]:
        if "estado" not in res:
            res["estado"], res["causa"] = estado_de(res)
    tmp = destino.with_name(destino.name + ".tmp")
    tmp.write_text(json.dumps(CM.limpia(r["resultados"])), encoding="utf-8")
    os.replace(tmp, destino)
    cuenta = {}
    for res in r["resultados"]:
        cuenta[res["estado"]] = cuenta.get(res["estado"], 0) + 1
    print(f"  {len(r['hechos'])} corridas en {r['seg']:.0f} s; JSON en "
          f"{destino}", flush=True)
    print("  estados: " + ", ".join(f"{k} {v}" for k, v in sorted(cuenta.items())),
          flush=True)
    faltan = total - len(hechos) - len(r["hechos"])
    if r["detenida"]:
        print(f"  === DETENIDA: el pool murio {r['muertes']} veces; quedan "
              f"{faltan}. Retoma con la misma orden. ===", flush=True)
        return 1
    if faltan:
        print(f"  MEDICION INCOMPLETA: faltan {faltan} de {total}. RETOMA con "
              f"la misma orden (salta las hechas).", flush=True)
        return 4
    print("  PLAN COMPLETO", flush=True)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="accion", required=True)
    p = sub.add_parser("planifica")
    p.add_argument("--matriz", required=True,
                   help="carpeta con <caso>/almacen de la matriz del canon")
    p.add_argument("--salida-dir", required=True)
    p.add_argument("--casos", default=",".join(CASOS))
    p.add_argument("--cobertura", default="m1")
    p.add_argument("--semilla", type=int, default=SEMILLA)
    p.add_argument("--presupuesto-h", type=float, default=260.0,
                   help="horas de nucleo del plan (2 noches = 260)")
    p.add_argument("--n", default="",
                   help="n por regimen a mano, 'reg:n,...' (o HORIZONTE_N)")
    p.add_argument("--tope-s", type=float, default=TOPE_S)
    c = sub.add_parser("corre")
    c.add_argument("--salida-dir", required=True)
    c.add_argument("--procesos", type=int, default=16)
    c.add_argument("--tope-total", type=float, default=0.0,
                   help="(s) de sometimiento; 0 = sin tope")
    c.add_argument("--maximo", type=int, default=0,
                   help="solo las primeras N pendientes (humos)")
    c.add_argument("--memoria-por-proceso", type=float,
                   default=float(os.environ.get("MEMORIA_POR_PROCESO_GB", 1.0)))
    args = ap.parse_args(argv)
    if args.accion == "planifica":
        return planifica(args)
    return corre(args)


if __name__ == "__main__":
    import multiprocessing as mp
    mp.freeze_support()
    raise SystemExit(main())
