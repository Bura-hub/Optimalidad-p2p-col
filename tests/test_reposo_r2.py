"""R2, las condiciones exactas de estado del paso 4b (20-dic-2026).

Act 1.1. El autor decidio el 20-dic-2026 llevar R2 al codigo y medirla («R2 al
codigo y medir»). R2 es la regla del prototipo `regla_corregida.py`
(Documentos/Tesis_entrega/revision_2026-12-14/forma_cerrada/, docstring, R2):
en la rama «sobra demanda» con dos o mas compradores y fuera de la rama
cuantal, los compradores se comparan por kappa_i·q_i, con
kappa_i = piso/(pi_i + 1) + beta y beta = 0,1, en vez de por q_i. En el nucleo
es la opcion `condiciones_estado="exactas"` de `resuelve_reposo`, APAGADA por
defecto ("simplificadas").

Lo que se prueba:

1. Con R2 apagada (el defecto, y "simplificadas" escrito), la salida es AL BIT
   la de antes del cambio: la huella sha256 de todos los campos de
   `ReposoHora` en las horas literales y sinteticas de `test_reposo_mercado.py`
   (con tres juegos de opciones) y, si esta la medicion M-A3 en el disco, en
   sus 494 horas reales (con mu 1 y 0). Las huellas de referencia se tomaron
   con el codigo de antes del cambio (HEAD 7f28d77, numpy 2.4.4, scipy
   1.17.1, Windows, Python 3.13): solo se comparan en ese entorno, como
   HUELLA_BASE de `test_reposo_motor.py`.
2. Con R2 encendida, E0 2025-07-23 13:00 y N1 2025-04-17 17:00 dan el estado
   del prototipo, y la hora de I1 2025-06-20 12:00 (limite declarado) no
   cambia. Los literales de las tres horas van aqui en hexadecimal, sin leer
   nada del disco.
3. Con R2 encendida, igualdad con el prototipo en las 494 horas de
   `resultados_reglas.csv` (la medicion M-A3), si el JSON y el prototipo estan
   en el disco (los dos estan fuera del control de versiones).
4. La opcion falla en voz alta ante un valor no valido, en el nucleo, en
   `SolverParams`, en la tupla del trabajador y en la linea de ordenes, y viaja
   por el motor hasta el nucleo.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import scipy

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from core.reposo_mercado import ReposoHora, resuelve_reposo  # noqa: E402

FC = RAIZ / "Documentos/Tesis_entrega/revision_2026-12-14/forma_cerrada"
JSON_MA3 = RAIZ / ("SALIDAS_SERVIDOR/chacon_2026-12/horizonte/"
                   "m_a3_2026-12-15_032545.json")

# Los campos de `ReposoHora` de antes de R2, en su orden. La huella se toma
# sobre estos y no sobre `dataclasses.fields`, para que un campo nuevo no la
# cambie.
CAMPOS_ANTES_DE_R2 = (
    "P", "q", "s_despachado", "E", "piso", "piso_marginal", "S", "ell",
    "pi_reposo", "p_u", "p_liquidado", "regimen", "excluidos",
    "excluidos_bajo_piso", "vendedores_excluidos",
    "vendedores_no_despachados", "orden_merito", "n_soluciones", "excedente",
    "ingreso_vendedores", "parte_vendedor", "renta_inframarginal",
    "parte_juego", "modo_presupuesto", "sigma", "regla_precio",
    "despacho_vendedores", "regimen_cerrado", "apartamiento", "mu_cuantal")

# Los juegos de opciones de la huella de las horas literales y sinteticas.
OPCIONES_HUELLA = (dict(), dict(mu_cuantal=0.0),
                   dict(despacho_vendedores="costo"))

# Huellas tomadas con el codigo de antes de R2 (ver el docstring).
HUELLA_LITERALES = ("e856b1ed962b1d3e292df392d9bcd916"
                    "96ad305f29fc6e7c72e2aac3cfef1c45")
HUELLA_MA3 = ("647749b703e0e026dedf561f7e2608e1"
              "279855c78a7a11550f43e35c6a533eee")
ENTORNO_HUELLA = ("Windows", "3.13", "2.4.4", "1.17.1")
EN_EL_ENTORNO = (platform.system() == ENTORNO_HUELLA[0]
                 and platform.python_version().startswith(ENTORNO_HUELLA[1])
                 and np.__version__ == ENTORNO_HUELLA[2]
                 and scipy.__version__ == ENTORNO_HUELLA[3])


def _actualiza(h, campo: str, v) -> None:
    h.update(campo.encode())
    if isinstance(v, np.ndarray):
        h.update(str(v.dtype).encode())
        h.update(repr(v.shape).encode())
        h.update(np.ascontiguousarray(v).tobytes())
    elif isinstance(v, (float, np.floating)):
        h.update(float(v).hex().encode())
    elif isinstance(v, tuple):
        h.update(repr(tuple(int(x) for x in v)).encode())
    else:
        h.update(f"{type(v).__name__}:{v!r}".encode())


def huella_salidas(resultados) -> str:
    """sha256 de los campos de antes de R2 de una sucesion de `ReposoHora`."""
    h = hashlib.sha256()
    for r in resultados:
        for campo in CAMPOS_ANTES_DE_R2:
            _actualiza(h, campo, getattr(r, campo))
    return h.hexdigest()


def _entradas_literales():
    import test_reposo_mercado as TRM
    for k in TRM.HORAS:
        yield TRM._entradas(k)
    for c in TRM.SINTETICOS:
        yield tuple(np.asarray(c[x], float) for x in TRM.CAMPOS)


def salidas_literales(**extra):
    for ent in _entradas_literales():
        for op in OPCIONES_HUELLA:
            yield resuelve_reposo(*ent, **op, **extra)


def _horas_ma3():
    from data.xm_prices import calibrate_b_parameters
    d = json.loads(JSON_MA3.read_text(encoding="utf-8"))
    for r in d:
        yield r, (np.asarray(r["gn"], float), np.asarray(r["dn"], float),
                  np.asarray(calibrate_b_parameters(list(r["vend"])), float),
                  np.asarray(r["techo"], float),
                  np.asarray(r["piso_j"], float))


def salidas_ma3(**extra):
    for _, ent in _horas_ma3():
        for mu in (1.0, 0.0):
            yield resuelve_reposo(*ent, modo_presupuesto="sigma",
                                  regla_precio="uniforme",
                                  despacho_vendedores="piso", mu_cuantal=mu,
                                  **extra)


def _ignora_campo_nuevo(r):
    return {c: getattr(r, c) for c in CAMPOS_ANTES_DE_R2}


def _iguales_al_bit(a, b, nombre="", salvo=()):
    for campo in CAMPOS_ANTES_DE_R2:
        if campo in salvo:
            continue
        x, y = getattr(a, campo), getattr(b, campo)
        if isinstance(x, np.ndarray):
            assert isinstance(y, np.ndarray) and x.dtype == y.dtype, \
                (nombre, campo)
            assert np.array_equal(x, y), (nombre, campo)
        else:
            assert type(x) is type(y) and x == y, (nombre, campo)


# ─── 1. R2 apagada: la salida de antes, al bit ─────────────────────────────


@pytest.mark.skipif(not EN_EL_ENTORNO,
                    reason=f"la huella se tomo en {ENTORNO_HUELLA}")
@pytest.mark.parametrize("extra", [dict(),
                                   dict(condiciones_estado="simplificadas")])
def test_r2_apagada_da_la_huella_de_antes_en_las_horas_literales(extra):
    assert huella_salidas(salidas_literales(**extra)) == HUELLA_LITERALES


@pytest.mark.skipif(not EN_EL_ENTORNO,
                    reason=f"la huella se tomo en {ENTORNO_HUELLA}")
@pytest.mark.skipif(not JSON_MA3.is_file(),
                    reason=f"falta la medicion M-A3: {JSON_MA3}")
def test_r2_apagada_da_la_huella_de_antes_en_las_494_horas_de_m_a3():
    assert huella_salidas(salidas_ma3()) == HUELLA_MA3


def test_el_defecto_es_simplificadas_campo_por_campo():
    """En cualquier entorno: el defecto y "simplificadas" escrito dan lo mismo
    al bit, y el campo nuevo dice "simplificadas"."""
    defecto = list(salidas_literales())
    escrito = list(salidas_literales(condiciones_estado="simplificadas"))
    assert len(defecto) == len(escrito) > 0
    for k, (a, b) in enumerate(zip(defecto, escrito)):
        _iguales_al_bit(a, b, k)
        assert a.condiciones_estado == b.condiciones_estado == "simplificadas"


def test_fuera_de_sobra_demanda_r2_no_cambia_nada():
    """Un comprador, compradores cortos, sin mercado y la rama cuantal: R2 no
    actua y la hora es al bit la de las simplificadas."""
    vistas = set()
    for k, ent in enumerate(_entradas_literales()):
        for op in OPCIONES_HUELLA:
            a = resuelve_reposo(*ent, **op)
            b = resuelve_reposo(*ent, **op, condiciones_estado="exactas")
            assert b.condiciones_estado == "exactas"
            if a.regimen in ("un_comprador", "compradores_cortos", "cuantal",
                             "sin_mercado", "sin_ganancia"):
                _iguales_al_bit(a, b, (k, op))
                vistas.add(a.regimen)
    assert {"un_comprador", "compradores_cortos", "cuantal"} <= vistas, vistas


@pytest.mark.parametrize("valor", ["exacta", "EXACTAS", "", None, True, 1,
                                   ("exactas",)])
def test_un_valor_no_valido_falla_en_voz_alta(valor):
    import test_reposo_mercado as TRM
    with pytest.raises(ValueError, match="condiciones_estado"):
        resuelve_reposo(*TRM._entradas(12), condiciones_estado=valor)


# ─── 2. R2 encendida: las tres horas del limite de la regla ────────────────


def _hx(v):
    return np.array([float.fromhex(x) for x in v])


B_UNO = "0x1.e224924924924p+7"   # b de calibrate_b_parameters (241,07)
# (gn, dn, techo, piso_j) de la medicion M-A3 (JSON de arriba), y el estado de
# R2 del prototipo (pi, q), en hexadecimal.
HORAS_LIMITE = {
    "E0 2025-07-23 13:00": dict(
        gn=["0x1.5aa75115f3c2cp+2"],
        dn=["0x1.50a41cf1efe3ap+3", "0x1.a3f62b6ae7d56p+3",
            "0x1.5d3149dd520e6p+1", "0x1.6369d0369d036p+0"],
        techo=["0x1.5fd086594af4fp+9"] * 3 + ["0x1.97747ae147ae1p+9"],
        piso_j=["0x1.4d014e3bcd35ap+9"],
        p_r2=["0x1.54e8749976a5dp+9"] * 3 + ["0x1.97747ae147ae1p+9"],
        q_r2=["0x1.57bbd16066028p+0"] * 3 + ["0x1.6369d0369d036p+0"],
        cambia=True),
    "N1 2025-04-17 17:00": dict(
        gn=["0x1.6c5bab231c138p+1", "0x1.5e81371e43d1ep+1"],
        dn=["0x1.0a980ba96872ep+1", "0x1.8e0ea9f628d42p+2",
            "0x1.df715f919eb7fp+0"],
        techo=["0x1.6f26809d49518p+9"] * 2 + ["0x1.8d4f5c28f5c29p+9"],
        piso_j=["0x1.5bd72e48e8a72p+9", "0x1.9f19e1b089a01p+8"],
        p_r2=["0x1.6078083126e98p+9"] * 2 + ["0x1.8d4f5c28f5c29p+9"],
        q_r2=["0x1.db24327890896p+0"] * 2 + ["0x1.df715f919eb7fp+0"],
        cambia=True),
    "I1 2025-06-20 12:00": dict(
        gn=["0x1.4bb96c9908652p+3"],
        dn=["0x1.54be21e7bb51cp+0", "0x1.53d44f3078263p+3",
            "0x1.10ddbaea04a47p+2", "0x1.3a3f9fe16aa1cp-1"],
        techo=["0x1.78b20902de00dp+9"] * 3 + ["0x1.91228f5c28f5cp+9"],
        piso_j=["0x1.9c204816f0068p+8"],
        p_r2=["0x1.78b20902de00dp+9", "0x1.205305bc01a38p+9",
              "0x1.205305bc01a38p+9", "0x1.91228f5c28f5cp+9"],
        q_r2=["0x1.54be21e7bb51cp+0", "0x1.0d7dae5dfa50cp+2",
              "0x1.0d7dae5dfa50cp+2", "0x1.3a3f9fe16aa1cp-1"],
        cambia=False),
}


def _entradas_limite(h):
    gn = _hx(h["gn"])
    return (gn, _hx(h["dn"]), np.full(gn.size, float.fromhex(B_UNO)),
            _hx(h["techo"]), _hx(h["piso_j"]))


def test_b_de_las_horas_limite_es_el_de_la_calibracion():
    from data.xm_prices import calibrate_b_parameters
    for v in (["Udenar"], ["UCC"], ["Udenar", "UCC"]):
        assert np.all(np.asarray(calibrate_b_parameters(v), float)
                      == float.fromhex(B_UNO))


@pytest.mark.parametrize("hora", list(HORAS_LIMITE))
def test_r2_da_el_estado_del_prototipo_en_las_horas_del_limite(hora):
    h = HORAS_LIMITE[hora]
    ent = _entradas_limite(h)
    antes = resuelve_reposo(*ent)
    r2 = resuelve_reposo(*ent, condiciones_estado="exactas")
    assert antes.regimen == "topados" and r2.regimen == "topados"
    assert r2.regimen_cerrado == r2.regimen
    assert np.array_equal(r2.pi_reposo, _hx(h["p_r2"])), hora
    assert np.array_equal(r2.q, _hx(h["q_r2"])), hora
    cambia = not np.array_equal(antes.pi_reposo, r2.pi_reposo)
    assert cambia == h["cambia"], hora
    if not h["cambia"]:
        # I1 2025-06-20 12:00, limite declarado: no cambia de estado. Solo
        # cambia la cuenta de estados (`n_soluciones`), que con R2 es la de
        # los estados exactos.
        _iguales_al_bit(antes, r2, hora, salvo=("n_soluciones",))
    else:
        # Lo demas de la hora sale del mismo estado: S, E y el piso no se
        # mueven; los precios suman S, y el ingreso se conserva (D51).
        assert (r2.S, r2.E, r2.piso) == (antes.S, antes.E, antes.piso)
        assert r2.pi_reposo.sum() == pytest.approx(r2.S, abs=1e-6)
        # El comprador de tarifa mas alta queda en su tarifa.
        i = int(np.argmax(ent[3]))
        assert r2.pi_reposo[i] == ent[3][i]


# ─── 3. R2 encendida: igualdad con el prototipo en M-A3 ─────────────────────


def _prototipo():
    if not (FC / "regla_corregida.py").is_file():
        return None
    if str(FC) not in sys.path:
        sys.path.insert(0, str(FC))
    import regla_corregida as RC
    return RC


@pytest.mark.skipif(not JSON_MA3.is_file(),
                    reason=f"falta la medicion M-A3: {JSON_MA3}")
@pytest.mark.skipif(not (FC / "regla_corregida.py").is_file(),
                    reason=f"falta el prototipo en {FC}")
def test_r2_es_el_prototipo_en_las_494_horas_de_m_a3():
    """Las horas de `resultados_reglas.csv` son las 494 del JSON de M-A3 (cinco
    reglas por hora). En todas: el mismo precio y el mismo reparto al bit, y
    la misma P salvo el redondeo de calcularla por otro camino (el prototipo
    reparte las filas de la P de R0). Cambian exactamente las dos horas en que
    el prototipo cambia (E0 2025-07-23 13:00 y N1 2025-04-17 17:00)."""
    import csv
    RC = _prototipo()
    filas = list(csv.DictReader((FC / "resultados_reglas.csv").open(
        encoding="utf-8")))
    en_csv = {(f["caso"], f["fecha"]) for f in filas if f["regla"] == "R2"}
    cambian_csv = {(f["caso"], f["fecha"]) for f in filas
                   if f["regla"] == "R2" and f["cambia"] == "True"}
    vistas, cambian = set(), set()
    for r, ent in _horas_ma3():
        clave = (r["spec"]["caso"], r["spec"]["fecha"])
        vistas.add(clave)
        base = RC.cerrada_actual(r, comprueba=True)
        proto = RC.aplica(r, "R2", base=base)
        nuc = resuelve_reposo(*ent, **RC.CERRADA_PRODUCCION,
                              condiciones_estado="exactas")
        assert np.array_equal(nuc.pi_reposo, proto["p"]), clave
        assert np.array_equal(nuc.q, proto["q"]), clave
        assert np.max(np.abs(nuc.P - proto["P"])) <= 1e-12, clave
        antes = resuelve_reposo(*ent, **RC.CERRADA_PRODUCCION)
        if not np.array_equal(antes.pi_reposo, nuc.pi_reposo) or \
                not np.array_equal(antes.q, nuc.q):
            cambian.add(clave)
        else:
            # El mismo estado: todo igual salvo la cuenta de estados, que con
            # R2 es la de los estados exactos.
            _iguales_al_bit(antes, nuc, clave, salvo=("n_soluciones",))
    assert vistas == en_csv and len(vistas) == 494
    assert cambian == cambian_csv == {("E0", "2025-07-23 13:00"),
                                      ("N1", "2025-04-17 17:00")}


# ─── 4. la opcion viaja por el motor y la linea de ordenes ─────────────────


def test_solver_params_valida_y_lleva_las_condiciones():
    from core.ems_p2p import SolverParams, _opcion_condiciones
    assert SolverParams().condiciones_estado == "simplificadas"
    assert _opcion_condiciones(SolverParams()) == ("simplificadas",)
    sv = SolverParams(metodo="reposo", condiciones_estado="exactas")
    assert _opcion_condiciones(sv) == ("exactas",)
    for malo in ("exacta", None, True):
        with pytest.raises(ValueError, match="condiciones_estado"):
            SolverParams(metodo="reposo", condiciones_estado=malo)

    class Viejo:   # un objeto de antes de R2, sin el campo
        pass
    assert _opcion_condiciones(Viejo()) == ("simplificadas",)


def _hora_e0_limite_por_el_motor():
    """La hora de E0 2025-07-23 13:00 como tupla del trabajador: vende
    Udenar (agente 0) y compran los otros cuatro."""
    import test_reposo_motor as TRMo
    h = HORAS_LIMITE["E0 2025-07-23 13:00"]
    s, d, b, techo, piso_j = _entradas_limite(h)
    G = np.concatenate([s, np.zeros(d.size)])
    D = np.concatenate([np.zeros(s.size), d])
    b5 = np.full(G.size, float.fromhex(B_UNO))
    sids, bids = [0], [1, 2, 3, 4]
    t36 = TRMo._tupla_mano(G, D, sids, bids, techo, piso_j, b=b5)
    t41 = t36 + (0.0, "c136", "lcoe", "minimo", 1.0)
    return t41, (s, d, b, techo, piso_j)


def test_las_condiciones_viajan_por_el_trabajador_hasta_el_nucleo():
    from core.ems_p2p import CAMPOS_REPOSO, _run_hour_worker
    import test_reposo_motor as TRMo
    t41, ent = _hora_e0_limite_por_el_motor()
    assert len(t41) == 41
    r41 = _run_hour_worker(t41)
    r_simpl = _run_hour_worker(t41 + ("simplificadas",))
    r_exac = _run_hour_worker(t41 + ("exactas",))
    # La tupla de 41 rellena "simplificadas": al bit la de 42 con el defecto.
    TRMo._igual_al_bit(r41, r_simpl, TRMo.CAMPOS_DE_SIEMPRE + CAMPOS_REPOSO)
    for res, cond in ((r_simpl, "simplificadas"), (r_exac, "exactas")):
        rep = resuelve_reposo(*ent, condiciones_estado=cond)
        assert res.motivo == "" and res.retiros_reposo == 0
        assert np.array_equal(res.P_star, rep.P)
        assert np.array_equal(res.pi_star, rep.p_liquidado)
        assert np.array_equal(res.pi_reposo, rep.pi_reposo)
        assert res.regimen == rep.regimen
    assert not np.array_equal(r_simpl.pi_reposo, r_exac.pi_reposo)
    assert np.array_equal(r_exac.pi_reposo,
                          _hx(HORAS_LIMITE["E0 2025-07-23 13:00"]["p_r2"]))


@pytest.mark.parametrize("malo", ["exacta", None])
def test_la_tupla_rechaza_unas_condiciones_desconocidas(malo):
    from core.ems_p2p import _run_hour_worker
    t41, _ = _hora_e0_limite_por_el_motor()
    with pytest.raises(ValueError, match="condiciones_estado"):
        _run_hour_worker(t41 + (malo,))


def test_run_single_hour_lleva_las_condiciones_al_nucleo():
    from core.ems_p2p import (EMSP2P, AgentParams, GridParams, SolverParams)
    import test_reposo_motor as TRMo
    t41, (s, d, b, techo, piso_j) = _hora_e0_limite_por_el_motor()
    G, D = t41[1], t41[2]
    N = G.size
    te = np.full((N, 1), 900.0)
    te[1:, 0] = techo
    pj = np.full((N, 1), 900.0)
    pj[0, 0] = piso_j[0]
    for cond in ("simplificadas", "exactas"):
        ems = EMSP2P(AgentParams(N=N, a=np.zeros(N), b=np.asarray(t41[7]),
                                 c=np.zeros(N), lam=np.full(N, 100.0),
                                 theta=np.full(N, 0.5),
                                 etha=np.full(N, 0.1)),
                     GridParams(TRMo.PGS, TRMo.PGB, te, pj),
                     SolverParams(parallel=False, metodo="reposo",
                                  condiciones_estado=cond))
        res = ems.run_single_hour(0, D[:, None], G[:, None])
        rep = resuelve_reposo(s, d, b, techo, piso_j,
                              condiciones_estado=cond)
        assert np.array_equal(res.pi_reposo, rep.pi_reposo), cond
        lote, _, _ = ems.run(D[:, None], G[:, None])
        TRMo._igual_al_bit(lote[0], res,
                           TRMo.CAMPOS_DE_SIEMPRE + ("pi_reposo", "regimen"))


def test_la_linea_de_inicio_anuncia_r2_solo_encendida():
    from core.ems_p2p import SolverParams
    import main_simulation as MS
    apagada = MS.linea_inicio_reposo(SolverParams(metodo="reposo"))
    encendida = MS.linea_inicio_reposo(
        SolverParams(metodo="reposo", condiciones_estado="exactas"))
    assert "R2" not in apagada and "EXACTAS (R2)" in encendida
    assert encendida.startswith(apagada)


def test_la_linea_de_ordenes_rechaza_unas_condiciones_desconocidas(tmp_path):
    """argparse rechaza el valor antes de correr nada (codigo 2). `_cli` de
    `test_reposo_motor.py` apunta MTE_ROOT a una carpeta que no existe."""
    import test_reposo_motor as TRMo
    salida = tmp_path / "no_se_escribe"
    res = TRMo._cli("--metodo", "reposo", "--condiciones-estado", "exacta",
                    "--out-dir", str(salida))
    assert res.returncode == 2, (res.returncode, res.stderr[-500:])
    assert "--condiciones-estado" in res.stderr
    assert not salida.exists()
    ayuda = TRMo._cli("--help")
    assert ayuda.returncode == 0 and "--condiciones-estado" in ayuda.stdout


# ─── 5. las dos horas de E0 que tumbaron la medicion del servidor ──────────
#
# 2026-12-20, matriz_r2 en el servidor (commit 28006d0): E0 con R2 salio con
# codigo 3 por dos horas, la 1765 (2025-06-16 13:00) y la 3087 (2025-08-10
# 15:00), con «la regla del paso 5 (R2) da precios ... que no son ninguno de
# los 1 reposos». En las dos no hay estado exacto del paso 3 y hay UNO solo
# con compradores en el piso. La regla del paso 5 ordena por q (la aptitud de
# las condiciones simplificadas) y cae en el estado de R0, que viola (iv)
# exacta: el comprador en su techo tiene kappa·q mayor que el interior. El
# prototipo publicaba ese estado sin comprobarlo. Con R2 se publica ahora el
# unico estado exacto. Literales: las entradas del almacen canonico del 19-09
# (float32), que reproducen el fallo con el codigo de 28006d0.

HORAS_E0_SERVIDOR = {
    1765: dict(
        gn=['0x1.605ab20000000p+3', '0x1.396cd20000000p+1'],
        dn=['0x1.1970180000000p+0', '0x1.052cc80000000p+4',
            '0x1.2160200000000p+0'],
        techo=['0x1.78b20a0000000p+9', '0x1.78b20a0000000p+9',
               '0x1.9122900000000p+9'],
        piso_j=['0x1.6508840000000p+9', '0x1.6508840000000p+9'],
        p_r0=['0x1.78b20a0000000p+9', '0x1.6508840000000p+9',
              '0x1.88fd0e0000000p+9'],
        p_r2=['0x1.708c880000000p+9', '0x1.6508840000000p+9',
              '0x1.9122900000000p+9'],
        q=['0x1.1970180000000p+0', '0x1.675bdf8000000p+3',
           '0x1.2160200000000p+0']),
    3087: dict(
        gn=['0x1.d5d70a0000000p+2'],
        dn=['0x1.2f7f1c0000000p+0', '0x1.a3c24a0000000p+3',
            '0x1.1f1efe0000000p+0', '0x1.3247460000000p+0'],
        techo=['0x1.6b74ca0000000p+9'] * 3 + ['0x1.987d700000000p+9'],
        piso_j=['0x1.582ee00000000p+9'],
        p_r0=['0x1.6b74ca0000000p+9', '0x1.582ee00000000p+9',
              '0x1.6b74ca0000000p+9', '0x1.8d3b468000000p+9'],
        p_r2=['0x1.6032a08000000p+9', '0x1.582ee00000000p+9',
              '0x1.6b74ca0000000p+9', '0x1.987d700000000p+9'],
        q=['0x1.2f7f1c0000000p+0', '0x1.eb3b640000000p+1',
           '0x1.1f1efe0000000p+0', '0x1.3247460000000p+0']),
}


def _cumple_exactas(z, q, techo, piso, tol=1e-9):
    """(iii) y (iv) exactas sobre un estado: los interiores (ni en techo ni
    en piso) con el mismo kappa·q; los del techo con kappa·q <= ese nivel y
    los del piso con kappa·q >= ese nivel."""
    from core.reposo_mercado import _kappa
    kq = _kappa(z, piso) * q
    T = np.isclose(z, techo, rtol=0, atol=1e-7)
    F = np.isclose(z, piso, rtol=0, atol=1e-7) & ~T
    N = ~T & ~F
    assert N.any()
    nivel = float(kq[N].min())
    return (float(kq[N].max() - nivel) <= tol
            and bool(np.all(kq[T] <= nivel + tol))
            and bool(np.all(kq[F] >= nivel - tol)))


@pytest.mark.parametrize("k", sorted(HORAS_E0_SERVIDOR))
def test_r2_en_las_horas_del_servidor_da_el_unico_estado_exacto(k):
    h = HORAS_E0_SERVIDOR[k]
    s = _hx(h["gn"])
    ent = (s, _hx(h["dn"]), np.full(s.size, float.fromhex(B_UNO)),
           _hx(h["techo"]), _hx(h["piso_j"]))
    antes = resuelve_reposo(*ent)
    r2 = resuelve_reposo(*ent, condiciones_estado="exactas")
    # R2 apagada: lo del canon (suma_no_cabe, el estado de la regla).
    assert antes.regimen == "suma_no_cabe" and antes.n_soluciones == 1
    assert np.array_equal(antes.pi_reposo, _hx(h["p_r0"]))
    # R2: el unico estado exacto, con el mismo reparto.
    assert r2.regimen == r2.regimen_cerrado == "suma_no_cabe"
    assert r2.n_soluciones == 1
    assert np.array_equal(r2.pi_reposo, _hx(h["p_r2"]))
    assert np.array_equal(r2.q, _hx(h["q"])) and np.array_equal(antes.q,
                                                                r2.q)
    assert (r2.S, r2.E, r2.piso) == (antes.S, antes.E, antes.piso)
    assert r2.pi_reposo.sum() == pytest.approx(r2.S, abs=1e-6)
    techo, piso = ent[3], antes.piso
    # El estado de R2 cumple las condiciones exactas; el de la regla del
    # paso 5 (el del canon y del prototipo) no.
    assert _cumple_exactas(r2.pi_reposo, r2.q, techo, piso)
    assert not _cumple_exactas(antes.pi_reposo, antes.q, techo, piso)
    # El comprador de techo mas alto queda en su techo.
    i = int(np.argmax(techo))
    assert r2.pi_reposo[i] == techo[i]
