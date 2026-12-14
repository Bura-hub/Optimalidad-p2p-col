"""P1 (K-11): invariancia de la forma cerrada a los parámetros del modelo base.

Actividades 1.1 y 1.2. Reescritura del 14-dic-2026 de la prueba P1 de C-389
(CANON §14.38, revisión del 24-oct), cuyo fichero se perdió sin commit. La
definición que sobrevive (encargo y registro de la sesión del 24-oct, en
`k11_diseno.md`): «comprueba, bit a bit, que la forma cerrada de
core/reposo_mercado.py da la misma asignación, los mismos precios y la misma
liquidación al variar λ, θ, β, τ, c y b, en el rango de las auditorías (de
×0,01 a ×100; b de 180 a 452), en las 6 144 h de E0 y de E3 y en el caso
sintético; el bienestar W sí cambia».

Cómo se monta. En E0 y E3 se usa la vía de producción del GSA, sin copiarla:
`gsa_directo.evaluador.evalua_comparacion(ins, PUNTO_BASE)` (el control que
reproduce la hoja `Resumen` del canon al peso), con tres sustituciones en
`core.ems_p2p` mientras dura la llamada, que el evaluador importa al llamar:
  - `AgentParams`: los mismos argumentos que arma el evaluador, con los
    parámetros de la variante encima;
  - `SolverParams`: igual, con τ de la variante;
  - `EMSP2P`: una subclase que guarda lo que devuelve `run` (resultados por
    hora, G_klim y D*), para comparar hora a hora.
Se comparan AL BIT (`np.array_equal`, sin tolerancia) con la base: por hora,
P*, π*, vendedores, compradores y régimen; G_klim y D*; y todas las salidas de
la liquidación del evaluador (beneficio de los siete mecanismos, brechas,
energía, parte del vendedor, brechas por institución, C2 como PPA, P2P
colectivo y H1). El bienestar W (suma de Wj y Wi) tiene que cambiar con λ, θ,
β y b, que entran en `seller_welfare` y `buyer_welfare`; c y τ no entran ahí.

En el caso sintético (Bienestar6p, 24 h) se resuelve con `EMSP2P` y
`metodo="reposo"`, con a = 0 (la vía por reposo exige costo cuadrático nulo,
CAL-32) y sin DR, y se compara P*, π*, G_klim y los ids por hora. Sin
liquidación: no tiene tarifas reales. Las variantes de b escalar que dejan a
algún vendedor con b por encima del techo del sintético (1 250) o del piso
de la red se corren igual; si una no reproduce la base, se informa, no se
salta en silencio.

No escribe nada en disco. Unos minutos. Uso (solo este fichero; nunca
`pytest tests/` entero, CLAUDE.md):
    .venv/Scripts/python.exe -m pytest tests/test_invariancia_parametros_modelo_base.py -q
"""
from __future__ import annotations

import contextlib
import dataclasses
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[1]
MTE = RAIZ / "MedicionesMTE_v3"

# (nombre, cambios). Cada cambio: lam, theta, etha (β) y tau como factor sobre
# el valor de producción; c en COP/h; b en COP/kWh, escalar o por institución.
B_P4 = {"Udenar": 191.01, "Mariana": 242.52, "UCC": 197.90, "HUDN": 235.37,
        "Cesmag": 448.64}                     # P4, variante B (K-11)
VARIANTES = [
    ("lam_x0.01", dict(lam=0.01)), ("lam_x100", dict(lam=100.0)),
    ("theta_x0.01", dict(theta=0.01)), ("theta_x1.9", dict(theta=1.9)),
    ("etha_x0.01", dict(etha=0.01)), ("etha_x100", dict(etha=100.0)),
    ("tau_x0.01", dict(tau=0.01)), ("tau_x100", dict(tau=100.0)),
    ("c_22", dict(c=22.0)), ("c_77", dict(c=77.0)),
    ("b_180", dict(b=180.0)), ("b_300", dict(b=300.0)),
    ("b_452", dict(b=452.0)), ("b_P4", dict(b="P4")),
    ("lam_x10_etha_x10", dict(lam=10.0, etha=10.0)),
    ("theta_x0.1_tau_x10", dict(theta=0.1, tau=10.0)),
    ("todos_bajos", dict(lam=0.01, theta=0.01, etha=0.01, tau=0.01, c=22.0,
                         b=180.0)),
    ("todos_altos", dict(lam=100.0, theta=1.9, etha=100.0, tau=100.0, c=77.0,
                         b=452.0)),
]
CAMBIA_W = ("lam", "theta", "etha", "b")


def _b_de(v, nombres, b0):
    if v is None:
        return b0
    if v == "P4":
        return np.array([B_P4[n] for n in nombres], float)
    return np.full(len(b0), float(v))


@contextlib.contextmanager
def _sustituye(cambios: dict, nombres, guarda: dict):
    """Sustituye AgentParams, SolverParams y EMSP2P de core.ems_p2p."""
    import core.ems_p2p as m
    AP, SP, EMS = m.AgentParams, m.SolverParams, m.EMSP2P

    def ap(**kw):
        kw = dict(kw)
        for k in ("lam", "theta", "etha"):
            if k in cambios:
                kw[k] = np.asarray(kw[k], float) * cambios[k]
        if "c" in cambios:
            kw["c"] = np.full(kw["N"], cambios["c"])
        if "b" in cambios:
            kw["b"] = _b_de(cambios["b"], nombres, np.asarray(kw["b"], float))
        return AP(**kw)

    def sp(**kw):
        kw = dict(kw)
        if "tau" in cambios:
            kw["tau"] = kw["tau"] * cambios["tau"]
        return SP(**kw)

    class Graba(EMS):
        def run(self, *a, **k):
            r = super().run(*a, **k)
            guarda["run"] = r
            guarda["agents"] = self.__dict__.get("agents")
            return r

    m.AgentParams, m.SolverParams, m.EMSP2P = ap, sp, Graba
    try:
        yield
    finally:
        m.AgentParams, m.SolverParams, m.EMSP2P = AP, SP, EMS


def _w(res) -> float:
    return float(sum(float(r.Wj_total) + float(r.Wi_total) for r in res))


def _por_hora(res) -> list:
    out = []
    for r in res:
        out.append((r.k, None if r.P_star is None else np.asarray(r.P_star),
                    None if r.pi_star is None else np.asarray(r.pi_star),
                    tuple(r.seller_ids), tuple(r.buyer_ids),
                    str(getattr(r, "regimen", "") or ""),
                    str(getattr(r, "motivo", "") or "")))
    return out


def _iguales_hora(a, b) -> list:
    malas = []
    if len(a) != len(b):
        return [f"{len(a)} horas frente a {len(b)}"]
    for x, y in zip(a, b):
        if x[0] != y[0] or x[3:] != y[3:]:
            malas.append(f"hora {x[0]}: ids, régimen o motivo distintos")
            continue
        for i, nom in ((1, "P*"), (2, "π*")):
            if (x[i] is None) != (y[i] is None) or (
                    x[i] is not None and not np.array_equal(x[i], y[i])):
                malas.append(f"hora {x[0]}: {nom} distinto")
    return malas


# ─── E0 y E3: la vía de producción del GSA ───────────────────────────────

@pytest.fixture(scope="module")
def datos():
    if not MTE.is_dir():
        pytest.skip(f"faltan los datos del proyecto ({MTE})")
    from gsa_directo import comun as gcomun
    from gsa_directo import evaluador
    return evaluador.carga_mte(gcomun.mte_root_defecto(), None)


def _corre_real(ins, cambios):
    from gsa_directo import comun as gcomun
    from gsa_directo import evaluador
    g = {}
    with _sustituye(cambios, list(ins.nombres), g):
        out, cr = evaluador.evalua_comparacion(ins, gcomun.PUNTO_BASE)
    res, G_klim, D_star = g["run"]
    nb = {k: float(v) for k, v in cr.net_benefit.items()}
    return dict(out=out, nb=nb, horas=_por_hora(res), G=np.asarray(G_klim),
                D=np.asarray(D_star), W=_w(res), n=len(res))


_BASES: dict = {}


def _base(caso, datos):
    if caso not in _BASES:
        from gsa_directo import evaluador
        ins = evaluador.prepara_caso(caso, datos)
        _BASES[caso] = (ins, _corre_real(ins, {}))
    return _BASES[caso]


@pytest.mark.parametrize("caso", ["E0", "E3"])
def test_base_es_el_canon(caso, datos):
    """Control: sin cambios, la base da el `Resumen` del libro canónico."""
    import pandas as pd
    ins, b = _base(caso, datos)
    assert b["n"] == 6144
    libro = (RAIZ / "SALIDAS_SERVIDOR" / "entrega_matriz_reposo_2026-09-19" /
             "SALIDAS_SERVIDOR" / "matriz_reposo" / caso / "outputs" /
             "resultados_comparacion.xlsx")
    res = pd.read_excel(libro, sheet_name="Resumen")
    canon = dict(zip(res["Escenario"].astype(str), res["Ganancia_neta_COP"]))
    for e in ("P2P", "C1", "C2", "C3", "C4", "C5"):
        assert abs(b["nb"][e] - float(canon[e])) <= 0.5, (caso, e)


@pytest.mark.parametrize("nombre,cambios", VARIANTES,
                         ids=[v[0] for v in VARIANTES])
@pytest.mark.parametrize("caso", ["E0", "E3"])
def test_invariancia_real(caso, nombre, cambios, datos):
    ins, b = _base(caso, datos)
    v = _corre_real(ins, cambios)
    malas = _iguales_hora(b["horas"], v["horas"])
    assert not malas, f"{caso} {nombre}: {malas[:5]}"
    assert np.array_equal(b["G"], v["G"]), f"{caso} {nombre}: G_klim distinto"
    assert np.array_equal(b["D"], v["D"]), f"{caso} {nombre}: D* distinto"
    distintas = {k: (b["out"][k], v["out"][k]) for k in b["out"]
                 if not (b["out"][k] == v["out"][k])}
    assert not distintas, f"{caso} {nombre}: liquidación distinta " \
                          f"{list(distintas.items())[:5]}"
    assert b["nb"] == v["nb"], f"{caso} {nombre}: beneficios distintos"
    if any(k in cambios for k in CAMBIA_W):
        assert v["W"] != b["W"], f"{caso} {nombre}: W no cambia"
    else:
        assert v["W"] == b["W"], f"{caso} {nombre}: W cambia con c o τ"


# ─── El caso sintético (Bienestar6p, 24 h) ──────────────────────────────

def _corre_sintetico(cambios):
    from core.ems_p2p import EMSP2P, AgentParams, GridParams, SolverParams
    from data import base_case_data as bc
    p = bc.get_agent_params()
    N = p["N"]
    kw = dict(N=N, a=np.zeros(N), b=np.asarray(p["b"], float),
              c=np.zeros(N), lam=np.asarray(p["lam"], float),
              theta=np.asarray(p["theta"], float),
              etha=np.asarray(p["etha"], float), alpha=np.zeros(N))
    for k in ("lam", "theta", "etha"):
        if k in cambios:
            kw[k] = kw[k] * cambios[k]
    if "c" in cambios:
        kw["c"] = np.full(N, cambios["c"])
    if "b" in cambios:
        kw["b"] = (np.full(N, float(cambios["b"])) if cambios["b"] != "P4"
                   else kw["b"])
    tau = 0.001 * cambios.get("tau", 1.0)
    solver = SolverParams(tau=tau, parallel=False, metodo="reposo",
                          guarda_trayectorias=False)
    G, D = bc.get_generation_profiles(), bc.get_demand_profiles()
    res, G_klim, D_star = EMSP2P(AgentParams(**kw), GridParams(**bc.GRID_PARAMS),
                                 solver).run(D, G)
    return dict(horas=_por_hora(res), G=np.asarray(G_klim),
                D=np.asarray(D_star), W=_w(res))


@pytest.fixture(scope="module")
def base_sintetica():
    return _corre_sintetico({})


@pytest.mark.parametrize("nombre,cambios", VARIANTES,
                         ids=[v[0] for v in VARIANTES])
def test_invariancia_sintetico(nombre, cambios, base_sintetica):
    if cambios.get("b") == "P4":
        pytest.skip("b_P4 es por institución del proyecto; no aplica al "
                    "sintético")
    b, v = base_sintetica, _corre_sintetico(cambios)
    malas = _iguales_hora(b["horas"], v["horas"])
    assert not malas, f"sintético {nombre}: {malas[:5]}"
    assert np.array_equal(b["G"], v["G"]), f"sintético {nombre}: G_klim"
    assert np.array_equal(b["D"], v["D"]), f"sintético {nombre}: D*"
