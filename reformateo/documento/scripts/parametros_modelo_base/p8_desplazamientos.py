"""P8b (T5 de la auditoría del modelo original): inercia de los desplazamientos
+1000 y de VelGrad en la dinámica.

Actividad 1.1. Los desplazamientos +1000 de los multiplicadores (gamma de la
cobertura del costo, lambda y beta de los topes; JoinFinal.m:222, 275 y 278) y
la velocidad del ascenso dual VelGrad (10^6) no están en el texto del modelo
base y la tesis los hereda. En reposo dejan un hueco de complementariedad
lambda (G - S) = desplazamiento / VelGrad. Predicción de la auditoría: solo
cambian la velocidad, con |dE|/E < 1e-6 y precios a menos de 0,05 COP/kWh.

Qué hace. Toma tres horas de E0 que M-A2 dio «dentro» y que integran rápido
(interiores, excluidos y un comprador), con la especificación EXACTA de M-A2
(`validacion_ampliada_2026-10-06/m_a2.json`, huella comprobada: V3a, k = 1 000,
mu = 1, nivel sigma, piso marginal, cortes hasta teq 160) y las integra con
el arnés de la validación (`reformateo/documento/scripts/sonda/consenso/`),
con desplazamiento en {100; 1 000; 10 000} y VelGrad en {10^5; 10^6}.

El lado derecho con el desplazamiento como parámetro NO se copia a mano: se
genera desde la fuente de `arnes.py`, sustituyendo los tres literales «+ 1000.0»
de `construye` (gamma, lambda y beta) por un parámetro, y VelGrad se cambia en
el espacio de nombres del módulo generado. ANTES de medir se exige que, con
1 000 y 10^6, el lado derecho generado coincida AL BIT con el del arnés en el
arranque y en estados perturbados de las tres horas, y que la integración de
base reproduzca el estado de M-A2 en teq 160.

rtol = atol = 1e-6 (H-51; no se afloja). Tope de 300 s por integración.

Salida: P8b_desplazamientos.csv y cifras_P8b.csv.

Uso:  .venv/Scripts/python.exe -u reformateo/documento/scripts/parametros_modelo_base/p8_desplazamientos.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

CONSENSO = comun.RAIZ / "reformateo" / "documento" / "scripts" / "sonda" / "consenso"
for _p in (CONSENSO.parent, CONSENSO):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HORAS = ("2025-05-17 09:00", "2025-07-16 12:00", "2025-06-29 13:00")
DESPL = (100.0, 1000.0, 10000.0)
VELGRAD = (1e5, 1e6)
TOPE = 300.0
LITERALES = ("raw_gamma = VEL_GPC * gamma * (Hj - re) + 1000.0",
             "Glam = VEL_GRAD * lam_ub * (sumP_j - G_net_j) + 1000.0",
             "Gbet = VEL_GRAD * bet_ub * (sumP_i - D_net_i) + 1000.0")


def modulo_generado():
    """(arnes original, arnes con _DESPL), el segundo registrado como
    `arnes` para que `corre_mediciones.trabajo` lo use."""
    import arnes as A0
    src = Path(A0.__file__).read_text(encoding="utf-8")
    for lit in LITERALES:
        if src.count(lit) != 1:
            raise ValueError(f"el literal {lit!r} aparece {src.count(lit)} "
                             f"veces en arnes.py: no se genera nada")
        src = src.replace(lit, lit.replace("+ 1000.0", "+ _DESPL"))
    mod = types.ModuleType("arnes")
    mod.__file__ = A0.__file__
    mod._DESPL = 1000.0
    exec(compile(src, A0.__file__, "exec"), mod.__dict__)
    mod._DESPL = 1000.0
    sys.modules["arnes"] = mod
    return A0, mod


def main() -> int:
    t0 = time.time()
    print(f"P8b: desplazamientos y VelGrad; entorno {comun.entorno()}", flush=True)
    va = comun.SALIDAS / "validacion_ampliada_2026-10-06" / "m_a2.json"
    comun.lee_verificado(va)
    corr = {(x["spec"]["caso"], x["spec"]["fecha"]): x
            for x in json.loads(va.read_text("utf-8")) if x.get("veredicto")}
    cwd = os.getcwd()
    A0, M = modulo_generado()
    os.chdir(cwd)
    import corre_mediciones as CM
    import preparacion as PR
    vg0 = float(M.VEL_GRAD)
    if vg0 != 1e6:
        raise ValueError(f"VelGrad del arnés {vg0}, no 1e6")
    rng = np.random.default_rng(1)
    # ── comprobación al bit del lado derecho generado ────────────────────
    for fecha in HORAS:
        x = corr[("E0", fecha)]
        spec = dict(x["spec"])
        pre = PR.prepara(spec)
        e = pre["e"]
        var = dict(spec["var"])
        if pre["precios0"] is not None:
            var["precios0"] = pre["precios0"]
        f0, X0, _ = A0.construye(e, **var)
        f1, X1, _ = M.construye(e, **var)
        if not np.array_equal(X0, X1):
            raise ValueError(f"{fecha}: el arranque difiere")
        for n in range(6):
            X = X0 + (0.0 if n == 0 else rng.normal(0, 0.05, X0.size)
                      * np.maximum(1.0, np.abs(X0)))
            if not np.array_equal(f0(0.0, X), f1(0.0, X)):
                raise ValueError(f"{fecha}: el lado derecho generado no es el "
                                 f"del arnés al bit (estado {n})")
    print("  compuerta: el lado derecho generado es el del arnés al bit en las "
          "tres horas (arranque y 5 estados perturbados)", flush=True)

    filas = []
    for fecha in HORAS:
        x = corr[("E0", fecha)]
        ref160 = next(f for f in x["filas"] if abs(f["teq"] - 160.0) < 1e-9)
        base = None
        for vg in VELGRAD:
            for de in DESPL:
                M._DESPL = de
                M.VEL_GRAD = vg
                spec = dict(x["spec"], tope=TOPE)
                res = CM.trabajo(spec)
                M._DESPL, M.VEL_GRAD = 1000.0, vg0
                fin = res["filas"][-1]
                p = np.asarray(fin["p"], float)
                q = np.asarray(fin["q"], float)
                E = float(np.sum(q))
                v = res["veredicto"]["cerrada"]
                fila = dict(fecha=fecha, regimen=res["regimen"], vel_grad=vg,
                            desplazamiento=de, msg=res["msg"],
                            teq=fin["teq"], seg=res["seg"], nfev=res["nfev"],
                            E=E, E_cerrada=res["E"],
                            dentro80=bool(v["teq80"].get("dentro")),
                            dentro160=bool(v["teq160"].get("dentro")),
                            dq160_cerrada=v["teq160"].get("dq"),
                            dp160_cerrada=v["teq160"].get("dp"),
                            p=np.round(p, 4).tolist(), q=np.round(q, 6).tolist())
                if (vg, de) == (vg0, 1000.0):
                    base = (p, q, E)
                    dp_ma2 = float(np.max(np.abs(p - np.asarray(ref160["p"]))))
                    dq_ma2 = float(np.max(np.abs(q - np.asarray(ref160["q"]))))
                    # M-A2 corrió en el servidor (Linux) y esto en Windows; el
                    # integrador da diferencias de 1e-8 a 4e-5 entre las dos
                    # máquinas (H-84), las mayores en el precio de compradores
                    # sin energía. Compuerta: 1e-3 COP/kWh (500 veces bajo la
                    # tolerancia de M-A2, 0,5) y 1e-6 kWh.
                    if res["msg"] != "ok" or dp_ma2 > 1e-3 or dq_ma2 > 1e-6:
                        raise ValueError(f"{fecha}: la base no reproduce M-A2 "
                                         f"en teq 160 (dp {dp_ma2}, dq {dq_ma2})")
                    fila.update(dp_MA2=dp_ma2, dq_MA2=dq_ma2)
                filas.append(fila)
                print(f"  {fecha} VelGrad={vg:.0e} despl={de:>7g}: {res['msg']} "
                      f"teq {fin['teq']:g} en {res['seg']:.1f} s; dentro "
                      f"80/160 {fila['dentro80']}/{fila['dentro160']}; "
                      f"dp {fila['dp160_cerrada']}", flush=True)
        for f in filas:
            if f["fecha"] == fecha:
                p = np.asarray(f["p"], float)
                q = np.asarray(f["q"], float)
                f["dE_rel_base"] = abs(f["E"] - base[2]) / base[2]
                f["dp_base"] = float(np.max(np.abs(p - np.round(base[0], 4))))
                f["dq_base"] = float(np.max(np.abs(q - np.round(base[1], 6))))
    df = pd.DataFrame(filas)
    df.to_csv(comun.OUT / "P8b_desplazamientos.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(df.drop(columns=["p", "q"]).to_string(index=False), flush=True)
    cif = []
    for f in filas:
        k = (f"P8b__{f['fecha'].replace(' ', '_')}__vg{f['vel_grad']:.0e}"
             f"__d{int(f['desplazamiento'])}")
        cif += [(f"{k}__dE_rel_base", f["dE_rel_base"], "fracción",
                 "|E - E base| / E base en el último punto"),
                (f"{k}__dp_base", f["dp_base"], "COP/kWh",
                 "max|p - p base| en el último punto"),
                (f"{k}__dentro160", int(f["dentro160"]), "0/1",
                 "dentro de la forma cerrada en teq 160 (criterio de M-A2)")]
    comun.escribe_cifras("P8b", cif)
    print(f"P8b terminado en {time.time() - t0:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
