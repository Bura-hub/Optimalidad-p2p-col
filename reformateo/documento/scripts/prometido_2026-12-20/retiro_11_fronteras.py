"""
retiro_11_fronteras.py — El retiro de una institucion partiendo del C4
hipotetico de 11 fronteras (actividad 4.1; riesgo regulatorio de C4,
decisiones 1 y 14 de la propuesta). Encargo D del escalado, 20-dic-2026.

PUNTO DE PARTIDA: el contrafactico de 11 fronteras del canon (§14.2): las
cinco instituciones mas seis fronteras sin planta ni demanda, que no reciben
parte del fondo (`scenarios/comparison_engine.py`, l. 441-458). Cada frontera
tiene nominalmente 1/11 < 10 %: caso 1 del art. 20 de la CREG 101 072. El
fondo se reparte igual entre las cinco.

SE RETIRA UNA INSTITUCION, y se miden dos lecturas, fijadas de antemano:

  (a) LITERAL: la comunidad queda con 10 fronteras (cuatro instituciones y
      seis sin planta). 1/10 no es «inferior al 10 %» (art. 20 num. 1 iii):
      caso 2. Como las fronteras sin planta no liquidan nada, el C4 que
      queda es el C4 de cuatro del canon (§14.13), con su reparto 1/4. El
      guion lo comprueba: el caso del art. 20 con 10 fronteras se resuelve
      con `resolve_caso_art20` y el C4 de cuatro se toma de la misma
      evaluacion que §14.13 (y se coteja con `comunidad.csv` de §14.13).
  (b) REPUESTA: la comunidad sustituye a la retirada por una frontera mas sin
      planta ni demanda para seguir en 11 (cuatro y siete): caso 1. Es el
      contrafactico `C4_11_fronteras` que `run_comparison` calcula para la
      comunidad de cuatro (`_n11 = max(11, N)`, reparto 1/4). No hace falta
      tocar el motor.

El mercado P2P no depende del art. 20 (supuesto 1): su valor tras el retiro
es el de §14.13 (el mercado resuelto de nuevo con las cuatro).

CASOS: los once de §14.13 (sin I1 sin UCC, que no esta definido) y CV2, que
§14.13 no midio (se evalua aqui). SINU es E0 sin Udenar: su composicion de
11 (§14.2) es la de E0 tras retirar a Udenar con reposicion (b), y el guion
lo comprueba al peso; retirarle una segunda institucion exigiria sumar dos
exclusiones, que el evaluador rechaza a proposito, y no se mide.

COMPUERTAS (fallan en voz alta y no se escribe nada):
  - la comunidad completa de cada caso al peso contra la matriz del canon
    (`compuerta_punto_base`, como §14.13);
  - el C4 de 11 fronteras de la comunidad completa, total y por institucion,
    y su caso, al peso contra `contrafacticos_13casos.csv` (§14.2);
  - cada retirada (salvo CV2): P2P, C4 y C1 al peso contra `comunidad.csv`
    de §14.13, y el C4 de cuatro en el caso 2 con reparto 1/4;
  - E0 sin Udenar con reposicion al peso contra el C4 de 11 de SINU (§14.2).

    python -u reformateo/documento/scripts/prometido_2026-12-20/retiro_11_fronteras.py --cache <carpeta> --procesos 4

Escribe en --salida (por defecto SALIDAS_LOCAL/prometido_2026-12-20/retiro_11/):
comunidad.csv, quienes_quedan.csv, compuerta.csv, procedencia.txt.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from gsa_directo import comun  # noqa: E402

TOL_PESO = 0.5
MATRIZ_CANON = (RAIZ / "SALIDAS_SERVIDOR" / "entrega_matriz_reposo_2026-09-19"
                / "SALIDAS_SERVIDOR" / "matriz_reposo")
CF_142 = (RAIZ / "SALIDAS_SERVIDOR" / "contrafacticos_art18_2026-09-27"
          / "contrafacticos_13casos.csv")
RM_1413 = RAIZ / "SALIDAS_SERVIDOR" / "retiro_miembro_2026-09-27" / "comunidad.csv"
SALIDA = RAIZ / "SALIDAS_LOCAL" / "prometido_2026-12-20" / "retiro_11"
CASOS = tuple(c for c in comun.ORDEN_CASOS if c != "SINU")      # 12
SIN_1413 = ("CV2",)

_RM = None


def rm():
    """`retiro_miembro.py` (§14.13), importado tal cual: su `_inicia`,
    `no_aplica` y `art20`."""
    global _RM
    if _RM is None:
        p = RAIZ / "reformateo" / "documento" / "scripts" / "retiro_miembro.py"
        spec = importlib.util.spec_from_file_location("retiro_miembro", p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _RM = mod
    return _RM


def _inicia(mte_root, cache):
    rm()._inicia(mte_root, cache)


def trabajo(caso, excluir, matriz, registros):
    """Una evaluacion (punto base) del caso sin `excluir`, con el C4 de 11
    fronteras de su comunidad y la compuerta de la comunidad completa."""
    from gsa_directo import evaluador
    from gsa_directo import compuerta_punto_base as cpb
    from scenarios.scenario_c4_creg101072 import resolve_caso_art20
    R = rm()
    t1 = time.time()
    ins = evaluador.prepara_caso(caso, R._DATOS, excluir_agente=excluir)
    esperados = [n for n in comun.nombres_caso(caso) if n != excluir]
    if list(ins.nombres) != esperados:
        raise RuntimeError(f"{caso} sin {excluir}: {ins.nombres}")
    out, cr = evaluador.evalua_comparacion(ins, comun.PUNTO_BASE)
    pa = {e: np.asarray(v, dtype=float).copy()
          for e, v in cr.net_benefit_per_agent.items()}
    net = {e: float(v) for e, v in cr.net_benefit.items()}
    c11 = cr.contrafacticos["C4_11_fronteras"]
    N = len(ins.nombres)
    filas = []
    if excluir is None:
        canon = cpb.lee_canon(Path(matriz) / caso, ins.nombres,
                              Path(registros), caso, canon_fijo=True)
        filas = cpb.compara(caso, out, pa, net, canon, ins.nombres)
    # El caso del art. 20 con 10 fronteras (lectura literal del retiro) y con
    # 11 (las de la comunidad mas las sin planta hasta 11).
    caso10 = int(resolve_caso_art20(np.full(N + 6, 1.0 / (N + 6)), ins.cap,
                                     n_fronteras=N + 6)) if excluir else None
    return dict(caso=caso, excluir=excluir, nombres=list(ins.nombres),
                P2P=pa["P2P"], C4=pa["C4"], C1=pa["C1"], net=net,
                C4_11=np.asarray(c11["por_agente"], dtype=float),
                caso_11=int(c11["caso_art20"]), caso_10=caso10,
                art20=R.art20(ins, cr), seg=time.time() - t1, compuerta=filas)


def signo(v):
    if not np.isfinite(v):
        raise ValueError(f"no finito {v!r}")
    return "0" if abs(v) <= TOL_PESO else ("+" if v > 0 else "-")


def git(*a):
    return subprocess.run(["git", *a], cwd=RAIZ, capture_output=True, text=True,
                          check=True).stdout.rstrip("\n")


def main(argv=None) -> int:
    comun.salida_utf8()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--casos", nargs="+", default=list(CASOS))
    ap.add_argument("--procesos", type=int, default=1)
    ap.add_argument("--cache", default=None)
    ap.add_argument("--mte-root", default=None)
    ap.add_argument("--salida", default=str(SALIDA))
    args = ap.parse_args(argv)
    from gsa_directo import evaluador
    from gsa_directo import compuerta_punto_base as cpb
    malos = [c for c in args.casos if c not in CASOS]
    if malos:
        raise SystemExit(f"casos fuera de los doce: {malos}")
    if args.procesos > 1 and not args.cache:
        raise SystemExit("con --procesos > 1 hace falta --cache")
    matriz = MATRIZ_CANON
    registros = cpb._registros_de(matriz, None)
    ajenos = [c for c in args.casos if cpb.huella_libro(matriz / c) != cpb.HUELLAS_CANON[c]]
    if ajenos:
        raise SystemExit(f"la matriz no es la del canon en {ajenos}")
    mte_root = args.mte_root or comun.mte_root_defecto()
    t0 = time.time()
    evaluador.carga_mte(mte_root, args.cache)
    R = rm()
    trabajos, omitidos = [], []
    for caso in args.casos:
        trabajos.append((caso, None))
        for excl in comun.nombres_caso(caso):
            m = R.no_aplica(caso, excl)
            if m:
                omitidos.append((caso, excl, m))
            else:
                trabajos.append((caso, excl))
    print(f"  {len(trabajos)} evaluaciones; no aplican {len(omitidos)}", flush=True)
    res = {}
    if args.procesos == 1:
        _inicia(mte_root, args.cache)
        for c, e in trabajos:
            res[(c, e)] = trabajo(c, e, str(matriz), str(registros))
            print(f"  {c:<4} {'sin ' + e if e else 'completa':<12} {res[(c, e)]['seg']:5.1f} s", flush=True)
    else:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=args.procesos, initializer=_inicia,
                                 initargs=(mte_root, args.cache)) as pool:
            fut = {pool.submit(trabajo, c, e, str(matriz), str(registros)): (c, e)
                   for c, e in trabajos}
            for f in fut:
                c, e = fut[f]
                res[(c, e)] = f.result()
                print(f"  {c:<4} {'sin ' + e if e else 'completa':<12} "
                      f"{res[(c, e)]['seg']:5.1f} s ({time.time() - t0:6.1f} s)", flush=True)

    cf = pd.read_csv(CF_142)
    cf = cf[cf.contrafactico == "C4_11_fronteras"].set_index("caso")
    r13 = pd.read_csv(RM_1413).set_index(["caso", "retirada"])
    comp, com, quedan = [], [], []

    def gate(etq, canon, ev):
        d = abs(float(canon) - float(ev))
        comp.append(dict(comprobacion=etq, canon=float(canon), evaluado=float(ev),
                         dif=d, ok=bool(d <= TOL_PESO)))

    for caso in args.casos:
        r0 = res[(caso, None)]
        for f in r0["compuerta"]:
            comp.append(dict(comprobacion=f"{f[0]} {f[1]}", canon=float(f[2]),
                             evaluado=float(f[3]), dif=float(f[4]), ok=bool(f[6])))
        idx0 = {n: i for i, n in enumerate(r0["nombres"])}
        gate(f"{caso} C4_11 total (§14.2)", cf.loc[caso, "total_COP"], r0["C4_11"].sum())
        for n, i in idx0.items():
            gate(f"{caso} C4_11 {n} (§14.2)", cf.loc[caso, n], r0["C4_11"][i])
        comp.append(dict(comprobacion=f"{caso} C4_11 caso art20 (§14.2)",
                         canon=float(cf.loc[caso, "caso_art20"]), evaluado=float(r0["caso_11"]),
                         dif=0.0, ok=bool(int(cf.loc[caso, "caso_art20"]) == r0["caso_11"])))
        P0, C40, C4110 = r0["net"]["P2P"], r0["net"]["C4"], float(r0["C4_11"].sum())
        b_p2p_c411 = signo(P0 - C4110)
        for excl in r0["nombres"]:
            if (caso, excl) not in res:
                continue
            r = res[(caso, excl)]
            nom = r["nombres"]
            caso20, pmax, capu = r["art20"]
            if caso20 != 2 or abs(pmax - 0.25) > 1e-12 or r["caso_10"] != 2:
                raise RuntimeError(f"{caso} sin {excl}: caso {caso20} reparto {pmax} "
                                   f"caso con 10 fronteras {r['caso_10']}")
            P, C4, C1 = (float(r["net"][k]) for k in ("P2P", "C4", "C1"))
            C411 = float(r["C4_11"].sum())
            if caso not in SIN_1413:
                f13 = r13.loc[(caso, excl)]
                gate(f"{caso} sin {excl} P2P (§14.13)", f13["P2P"], P)
                gate(f"{caso} sin {excl} C4 (§14.13)", f13["C4"], C4)
                gate(f"{caso} sin {excl} C1 (§14.13)", f13["C1"], C1)
            if (caso, excl) == ("E0", "Udenar"):
                gate("E0 sin Udenar repuesta = C4_11 de SINU (§14.2)",
                     cf.loc["SINU", "total_COP"], C411)
            per_p2p = per_lit = per_rep = 0.0
            for i, n in enumerate(nom):
                i0 = idx0[n]
                lp = float(r0["P2P"][i0] - r["P2P"][i])
                ll = float(r0["C4_11"][i0] - r["C4"][i])
                lr = float(r0["C4_11"][i0] - r["C4_11"][i])
                per_p2p += lp
                per_lit += ll
                per_rep += lr
                quedan.append(dict(
                    caso=caso, retirada=excl, institucion=n,
                    P2P_completa=float(r0["P2P"][i0]), P2P_sin=float(r["P2P"][i]),
                    C4_11_completa=float(r0["C4_11"][i0]), C4_10_sin=float(r["C4"][i]),
                    C4_11_repuesta=float(r["C4_11"][i]),
                    perdida_P2P=lp, perdida_C4_literal=ll, perdida_C4_repuesta=lr,
                    perdida_rel_P2P=lp / abs(float(r0["P2P"][i0])),
                    perdida_rel_C4_literal=ll / abs(float(r0["C4_11"][i0])),
                    mas_estable_literal={"+": "C4", "-": "P2P", "0": "igual"}[
                        signo(abs(lp) - abs(ll))],
                    mas_estable_repuesta={"+": "C4", "-": "P2P", "0": "igual"}[
                        signo(abs(lp) - abs(lr))]))
            com.append(dict(
                caso=caso, retirada=excl, fronteras_literal=len(nom) + 6,
                caso_art20_literal=r["caso_10"], caso_art20_repuesta=r["caso_11"],
                cap_por_usuario_art18_11_kW=float(capu) * 4 / 11,
                P2P_completa=P0, C4_completa=C40, C4_11_completa=C4110,
                P2P_sin=P, C4_10_sin=C4, C4_11_repuesta=C411, C1_sin=C1,
                P2P_menos_C4_11_completa=P0 - C4110,
                P2P_menos_C4_literal=P - C4, P2P_menos_C4_repuesta=P - C411,
                signo_completa=b_p2p_c411, signo_literal=signo(P - C4),
                signo_repuesta=signo(P - C411),
                cambia_literal=bool(signo(P - C4) != b_p2p_c411),
                cambia_repuesta=bool(signo(P - C411) != b_p2p_c411),
                perdida_quedan_P2P=per_p2p, perdida_quedan_C4_literal=per_lit,
                perdida_quedan_C4_repuesta=per_rep,
                castigo_caso2=C411 - C4))
    dc = pd.DataFrame(comp)
    malas = dc[~dc.ok]
    if len(malas):
        print(malas.to_string())
        print("RETIRO DESDE 11: COMPUERTA EN ROJO; no se escribe nada")
        return 1
    dm = pd.DataFrame(com)
    dq = pd.DataFrame(quedan)
    for d in (dm, dq):
        num = d.select_dtypes(include=[np.number]).to_numpy(dtype=float)
        if not np.isfinite(num).all():
            raise ValueError("valores no finitos")
    sal = Path(args.salida)
    sal.mkdir(parents=True, exist_ok=True)
    dm.to_csv(sal / "comunidad.csv", index=False, float_format="%.6f", lineterminator="\n")
    dq.to_csv(sal / "quienes_quedan.csv", index=False, float_format="%.6f", lineterminator="\n")
    dc.to_csv(sal / "compuerta.csv", index=False, float_format="%.6f", lineterminator="\n")
    orden = " ".join([Path(sys.executable).name, "-u",
                      Path(__file__).relative_to(RAIZ).as_posix()]
                     + (argv if argv is not None else sys.argv[1:]))
    sucio = git("status", "--short", "--", "scenarios", "analysis", "core",
                "gsa_directo", "data", "main_simulation.py")
    (sal / "procedencia.txt").write_text(
        "Retiro de una institucion desde el C4 de 11 fronteras (encargo D, 2026-12-20)\n"
        f"fecha: {dt.datetime.now().isoformat(timespec='seconds')}\n"
        f"git rev-parse HEAD: {git('rev-parse', 'HEAD')}\n"
        f"arbol de trabajo (codigo) con cambios sin commit:\n{sucio or '(ninguno)'}\n"
        f"orden: {orden}\nMTE_ROOT: {mte_root}\n"
        f"huella del dato: {comun.huella_datos(mte_root)}\n"
        f"casos: {' '.join(args.casos)}; retiradas: {len(dm)}; no aplican: {len(omitidos)}\n"
        + "".join(f"  no aplica {c} sin {n}: {m}\n" for c, n, m in omitidos)
        + f"compuerta: {len(dc)} comprobaciones, todas al peso\n", encoding="utf-8")
    print(f"  compuerta: {len(dc)} comprobaciones al peso; escrito en {sal}")
    print(f"  retiradas {len(dm)}; P2P - C4 cambia de signo: literal "
          f"{int(dm.cambia_literal.sum())}, repuesta {int(dm.cambia_repuesta.sum())}")
    print(f"RETIRO DESDE 11 FRONTERAS TERMINADO en {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(main())
