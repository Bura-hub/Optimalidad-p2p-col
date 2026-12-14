"""El arnes de la validacion del reposo no se desvio del motor.

QUE COMPRUEBA, que es lo que hace creible las mediciones M-A a M-G:

  1. con k = 1 y las opciones apagadas, el lado derecho de
     `reformateo/documento/scripts/sonda/consenso/arnes.py` coincide AL BIT con
     el que `core/coupled_ode_convergence.py` evalua, en las cuatro
     combinaciones de peso del jugador virtual y de arranque de la oferta;
  2. con mu > 0, el termino entropico del arnes es el del motor (D49);
  3. el arranque de precios del presupuesto sigma que usan las mediciones es el
     mismo `nivel="sigma"` del motor (D50);
  4. el criterio de consenso hace lo que dice: dos puntos de control seguidos
     dentro de la tolerancia, y con las derivadas pequenas;
  5. la aceleracion k escala lo que tiene que escalar (los compradores y el
     replicador del vendedor) y nada mas (los multiplicadores y sus filtros);
  6. los literales del caso publicado de Chacon son los mismos que ya estaban
     en `tests/test_reposo_mercado.py`;
  7. el cargador de la sonda es aditivo al bit con el factor del cargo de
     comercializar (caso CV2).

Y, desde la ronda de arreglos de la revision de 4c:

  8. la comprobacion perturba de forma aditiva por bloque y ejerce los ocho
     bloques del estado, tambien los filtros, que valen cero en X0 (grave 1);
  9. las dos ramas nuevas del motor, el costo por la alternativa y el piso
     marginal, coinciden al bit, y la comprobacion detecta cuando no (grave 3);
 10. M-D clasifica bien los valores propios: una direccion de signos alternos
     y suma cero es inestable, no neutra (grave 2, el caso de la revision);
 11. el veredicto cuenta por familia: M-B distingue las dos reglas cuando la
     alternativa reproduce el piso y el costo nivelado el costo (critico 1);
     M-G se juzga contra su tabla (critico 1b); las cortadas no hunden su hora
     y M-A tiene su brazo sin acelerar (critico 2);
 12. los medios: medicion sin corridas sale con 3 (1), muestra minima (2),
     tolerancia declarada (3), los cuatro arranques entre si (4), las horas
     con recorte que movio el reposo se apartan (5), y el umbral de descarte
     de la seleccion (6).

Y, desde la tarea 4d (la noche del 2026-09-18, que murio con BrokenProcessPool):

 13. `corre_mediciones.py` sobrevive a un trabajador muerto (os._exit(1) en una
     especificacion): reencola una vez las corridas en vuelo, anota como FALLA
     la que cae en dos muertes, abre otro pool y sigue; con tres muertes sale
     con 1. Reduce los procesos a los que caben en MemAvailable antes de abrir
     cada pool. El veredicto dice cuantas fallidas son de la maquina.

Y, desde la tarea 4f (el relanzamiento que se comio la RAM):

 14. `arnes.integra_tramos` avanza el resolvedor con step() sin guardar cada
     paso aceptado, y da el mismo estado y las mismas evaluaciones AL BIT que
     con `solve_ivp`; su memoria no crece con los pasos. Y los procesos no
     pasan del tope del cgroup (MEMORIA_TESIS o memory.max) / 1,5 GB.

RAPIDA Y SIN DATOS REALES: todo se hace sobre el caso publicado de Chacon, que
son literales, una hora sintetica y registros escritos a mano. No carga MTE ni
escribe nada fuera de `tmp_path`.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[1]
CONSENSO = RAIZ / "reformateo" / "documento" / "scripts" / "sonda" / "consenso"
for _p in (RAIZ, CONSENSO, Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# `arnes` se situa en la raiz del repositorio al importarse (lo necesita el
# cargador de horas reales). Aqui se deshace, para no cambiarle el directorio a
# las demas pruebas de la sesion.
_CWD = os.getcwd()
import arnes as A                                   # noqa: E402
import preparacion as PR                            # noqa: E402
import caso_publicado_chacon as CH                  # noqa: E402
os.chdir(_CWD)

HORAS = ("22", "14")
PESOS = ("barrera", "precio")
ARRANQUES = ("factible", "iguales")


@pytest.fixture(scope="module")
def horas():
    return {h: A.hora_de("CHACON", h) for h in HORAS}


# ── 1. el lado derecho, al bit ─────────────────────────────────────────────
@pytest.mark.parametrize("hora", HORAS)
@pytest.mark.parametrize("peso", PESOS)
@pytest.mark.parametrize("arranque", ARRANQUES)
def test_lado_derecho_identico_al_motor(horas, hora, peso, arranque):
    r = A.comprueba_contra_el_motor(horas[hora], peso=peso, arranque=arranque)
    assert r["dif_X0"] == 0.0, f"el estado inicial difiere: {r}"
    # Grave 1: los ocho bloques del estado, tambien los dos filtros que
    # arrancan en cero, tienen que haberse ejercido.
    assert set(r["bloques_ejercidos"]) == {n for n, _ in A.bloques(1, 1)}, \
        f"bloques sin ejercer: {r['bloques_ejercidos']}"
    assert r["identico"], (
        f"el lado derecho del arnes NO es el del motor en {hora}:00 con peso "
        f"{peso} y arranque {arranque}: |dif| = {r['dif_abs']:.3e}, relativa "
        f"{r['dif_rel']:.3e}, en los bloques {r['bloques']}")


# ── 2. el termino entropico (D49) ──────────────────────────────────────────
@pytest.mark.parametrize("hora", HORAS)
@pytest.mark.parametrize("mu", (0.3, 1.0, 3.0))
def test_termino_entropico_identico_al_motor(horas, hora, mu):
    r = A.comprueba_contra_el_motor(horas[hora], mu_ent=mu,
                                    opciones_motor=dict(mu_entropia=mu))
    assert r["identico"], (
        f"el termino entropico del arnes no es el del motor con mu = {mu}: "
        f"|dif| = {r['dif_abs']:.3e} en {r['bloques']}")


def test_el_entropico_cambia_algo(horas):
    """Si apagarlo y encenderlo diera lo mismo, la prueba anterior no diria nada."""
    e = horas["22"]
    f0, X0, _ix = A.construye(e)
    f1, _X1, _ = A.construye(e, mu_ent=1.0)
    rng = np.random.default_rng(3)
    X = X0 * (1 + 0.05 * rng.standard_normal(X0.size))
    assert np.max(np.abs(f0(0.0, X) - f1(0.0, X))) > 0.0


# ── 3. el arranque de precios del presupuesto sigma (D50) ──────────────────
@pytest.mark.parametrize("hora", HORAS)
def test_precios_sigma_son_los_del_motor(horas, hora):
    e = horas[hora]
    I = len(e["dn"])
    _f, y0 = A.captura_motor(e, nivel="sigma")
    pi0 = PR.precios_sigma(e["techo"], e["piso"])
    assert np.array_equal(y0[:I], pi0), (
        f"el arranque sigma del arnes no es el del motor: {y0[:I]} frente a "
        f"{pi0}")
    assert y0[I] == pytest.approx(float(np.max(e["techo"])))
    # Y con ese arranque, la X0 del arnes es la del motor, al bit.
    _f2, X0, _ix = A.construye(e, precios0=np.append(pi0, y0[I]))
    assert np.array_equal(X0, y0)


# ── 4. el criterio de consenso ─────────────────────────────────────────────
def _fila(t, dq, dp, dq_dt=0.0, dp_dt=0.0, nombre="cerrada"):
    return dict(t=t, teq=t, dq_dt=dq_dt, dp_dt=dp_dt,
                dist={nombre: dict(dq=dq, dp=dp, dP=dq, dsj=dq)})


def test_criterio_de_consenso_pide_dos_puntos_seguidos():
    tol = dict(tol_q_rel=1e-3, tol_p=0.05)
    E = 10.0        # la tolerancia de reparto es 1e-2 (kWh)
    # Uno dentro y el siguiente fuera: no llega.
    filas = [_fila(0, 1.0, 10.0), _fila(1, 1e-3, 1e-3), _fila(2, 1.0, 10.0)]
    assert not PR.criterio_consenso(filas, "cerrada", E, tol)["llega"]
    # Dos seguidos dentro: llega, y en el primero de los dos.
    filas = [_fila(0, 1.0, 10.0), _fila(1, 1e-3, 1e-3), _fila(2, 1e-3, 1e-3)]
    r = PR.criterio_consenso(filas, "cerrada", E, tol)
    assert r["llega"] and r["t"] == 1
    # Dentro pero moviendose: no llega.
    filas = [_fila(0, 1e-3, 1e-3, dq_dt=1.0), _fila(1, 1e-3, 1e-3, dq_dt=1.0),
             _fila(2, 1e-3, 1e-3, dq_dt=1.0)]
    assert not PR.criterio_consenso(filas, "cerrada", E, tol)["llega"]
    # El precio fuera por poco tambien es fuera.
    filas = [_fila(0, 1e-3, 0.06), _fila(1, 1e-3, 0.06)]
    assert not PR.criterio_consenso(filas, "cerrada", E, tol)["llega"]
    # El reparto se compara contra 1e-3·E, no contra 1e-3.
    filas = [_fila(0, 5e-3, 0.0), _fila(1, 5e-3, 0.0)]
    assert PR.criterio_consenso(filas, "cerrada", E, tol)["llega"]
    assert not PR.criterio_consenso(filas, "cerrada", 1.0, tol)["llega"]


def test_la_tolerancia_se_afloja_con_aceleracion_o_con_topados():
    estricta = PR.tolerancias("interiores", 1.0)
    assert estricta["clase"] == "estricta"
    assert estricta["tol_q_rel"] == PR.TOL_Q_REL_ESTRICTA
    for caso in (("interiores", 100.0), ("topados", 1.0), ("mixto", 1000.0),
                 ("compradores_cortos", 1.0)):
        t = PR.tolerancias(*caso)
        assert t["clase"] == "floja" and t["tol_p"] == PR.TOL_P_FLOJA, caso


# ── 5. la aceleracion escala lo que tiene que escalar ──────────────────────
@pytest.mark.parametrize("k", (100.0, 1000.0))
def test_la_aceleracion_escala_solo_su_parte(horas, k):
    e = horas["22"]
    I, J = len(e["dn"]), len(e["gn"])
    f1, X0, _ix = A.construye(e, mu_ent=1.0)
    fk, Xk, _ = A.construye(e, mu_ent=1.0, k_lento=k)
    assert np.array_equal(X0, Xk), "la aceleracion no toca el estado inicial"
    rng = np.random.default_rng(7)
    for _ in range(5):
        X = X0 * (1 + 0.05 * rng.standard_normal(X0.size))
        a = np.asarray(f1(0.0, X), float)
        b = np.asarray(fk(0.0, X), float)
        for nombre, sl in A.bloques(I, J, X0.size):
            if nombre in ("precios", "gamma", "filtro_gamma", "P"):
                assert np.allclose(b[sl], k * a[sl], rtol=1e-12, atol=0.0), \
                    f"el bloque {nombre} no escalo por k = {k}"
            else:
                assert np.array_equal(b[sl], a[sl]), \
                    f"el bloque {nombre} cambio con k = {k} y no debia"


def test_la_aceleracion_no_mueve_los_ceros(horas):
    """Lo que justifica acelerar: el reposo es el mismo."""
    e = horas["22"]
    f1, X0, ix = A.construye(e, mu_ent=1.0)
    fk, _Xk, _ = A.construye(e, mu_ent=1.0, k_lento=1000.0)
    rng = np.random.default_rng(11)
    for _ in range(5):
        X = X0 * (1 + 0.05 * rng.standard_normal(X0.size))
        a = np.asarray(f1(0.0, X), float)
        b = np.asarray(fk(0.0, X), float)
        assert np.array_equal(a == 0.0, b == 0.0)


# ── 6. los literales del caso publicado ────────────────────────────────────
def test_los_literales_de_chacon_son_los_del_nucleo():
    from test_reposo_mercado import GLIM_22, DOPT_22, B_CHACON
    assert np.array_equal(CH.CASO22["Glim"], GLIM_22)
    assert np.array_equal(CH.CASO22["Dopt"], DOPT_22)
    assert np.array_equal(CH.B_ALL, B_CHACON)


# ── 7. el factor del cargo de comercializar (D7, caso CV2) ────────────────
# `paso_a_paso.carga` acepta `factor_cv` para que el arnes pueda reproducir el
# caso CV2 de la matriz, que M-C necesita. Lo que hay que comprobar es que el
# anadido es ADITIVO: sin el factor, la carga tiene que ser identica al bit a
# la de siempre. Se hace con un cargador falso, de modo que la prueba sigue
# siendo rapida y sin datos reales: las tarifas y la bolsa salen de los CSV del
# repositorio, y lo unico que se finge son las series de demanda y generacion.
IDX_FALSO = ("2025-05-05", 72)     # 72 horas dentro del rango de la bolsa


@pytest.fixture
def cargador_falso(monkeypatch, tmp_path):
    """Demanda y generacion sinteticas, con el calendario real."""
    import pandas as pd
    import data.xm_data_loader as xdl
    from data.cedenar_tariff import INSTITUTION_PROFILE

    inicio, T = IDX_FALSO
    idx = pd.date_range(inicio, periods=T, freq="h")
    N = 5
    t = np.arange(T)
    sol = np.clip(np.sin((t % 24 - 6) * np.pi / 12), 0, None)
    G = np.outer(np.array([9.0, 1.2, 0.8, 2.0, 0.0]), sol)
    D = np.outer(np.array([3.0, 1.0, 0.9, 2.5, 1.4]),
                 1.0 + 0.3 * np.cos(t * np.pi / 12))
    monkeypatch.setenv("MTE_ROOT", str(tmp_path))
    monkeypatch.setattr(xdl.MTEDataLoader, "load",
                        lambda self, *a, **k: (D.copy(), G.copy(), idx))
    # `carga` fija el regimen tarifario global; se devuelve como estaba para no
    # cambiarselo a las demas pruebas de la sesion.
    antes = dict(INSTITUTION_PROFILE)
    yield
    INSTITUTION_PROFILE.clear()
    INSTITUTION_PROFILE.update(antes)


def test_sin_factor_cv_la_carga_es_identica_al_bit(cargador_falso):
    import paso_a_paso as PP
    base = PP.carga("m1")
    for otro in (PP.carga("m1", factor_cv=1.0), PP.carga("m1", factor_cv=None)):
        assert set(base) == set(otro)
        for k in ("D", "G", "techo", "cvm", "peaje", "bolsa", "perm", "piso"):
            assert np.array_equal(base[k], otro[k], equal_nan=True), \
                f"el defecto de factor_cv movio {k}"


def test_el_factor_cv_solo_mueve_el_piso_por_el_cv(cargador_falso):
    import paso_a_paso as PP
    from core.opciones_externas import deduccion_art25, piso_por_vendedor
    from data.capacidad_instalada import capacidad_instalada

    base = PP.carga("m1")
    dos = PP.carga("m1", factor_cv=2.0)
    # Lo que NO se mueve: las series, el techo, el peaje, la bolsa y el tramo.
    for k in ("D", "G", "techo", "peaje", "bolsa", "perm"):
        assert np.array_equal(base[k], dos[k], equal_nan=True), \
            f"factor_cv movio {k} y no debia"
    # Lo que si: el Cv, exactamente por dos.
    assert np.allclose(dos["cvm"], 2.0 * base["cvm"], rtol=0, atol=0,
                       equal_nan=True)
    # Y el piso, exactamente el que sale de ese Cv por la misma receta.
    esperado = piso_por_vendedor(
        base["techo"],
        deduccion_art25(2.0 * base["cvm"], base["peaje"],
                        capacidad_instalada(base["nombres"], None)),
        base["bolsa"], base["perm"])
    assert np.array_equal(dos["piso"], esperado, equal_nan=True)
    # El piso de permuta baja (se deduce mas Cv) y el de bolsa no se mueve.
    perm = base["perm"]
    assert np.all(dos["piso"][perm] <= base["piso"][perm] + 1e-12)
    assert np.array_equal(dos["piso"][~perm], base["piso"][~perm],
                          equal_nan=True)


def test_un_factor_cv_absurdo_falla_en_voz_alta(cargador_falso):
    import paso_a_paso as PP
    for malo in (0.0, -1.0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            PP.carga("m1", factor_cv=malo)


def test_el_arnes_carga_cv2_con_el_factor(cargador_falso):
    """CV2 en el arnes es la carga con el Cv por dos, y E0 la de siempre."""
    A._CACHE.clear()
    try:
        e0, _ = A.carga("E0")
        cv2, _ = A.carga("CV2")
        assert np.array_equal(e0["D"], cv2["D"])
        assert np.array_equal(e0["G"], cv2["G"])
        assert np.array_equal(e0["techo"], cv2["techo"])
        assert np.allclose(cv2["cvm"], 2.0 * e0["cvm"], rtol=0, atol=0,
                           equal_nan=True)
        assert not np.array_equal(e0["piso"], cv2["piso"])
    finally:
        A._CACHE.clear()


def test_un_agente_sin_papel_se_avisa_y_no_cambia_el_resultado(capsys):
    """Menor 4 de la revision: Glim = Dopt = 0 da 0/0 y el agente sale del
    mercado, como en JoinFinal.m; ahora se dice cual y por que."""
    glim = np.array([2.0, 0.0, 0.5, 0.0, 0.0, 0.0])
    dopt = np.array([1.0, 0.0, 1.5, 0.4, 0.3, 0.2])
    c = CH.prepara(glim, dopt)
    assert list(c["vendedores"]) == [0]
    assert list(c["compradores"]) == [2, 3, 4, 5]
    assert [s["agente"] for s in c["sin_papel"]] == ["ag2"]
    err = capsys.readouterr().err
    assert "ag2 queda FUERA" in err and "Glim = 0 y Dopt = 0" in err
    # En las dos horas publicadas no ocurre.
    for base in (CH.CASO14, CH.CASO22):
        assert CH.prepara(base["Glim"], base["Dopt"])["sin_papel"] == []


def test_el_caso_de_chacon_clasifica_como_el_nucleo(horas):
    """Un vendedor con 1,381 (kWh) y cinco compradores, a las 22:00.

    El vendedor es el agente 4 (1,760 de generacion y 0,379 de demanda) y los
    otros cinco compran; es la clasificacion de JoinFinal.m y la que
    `tests/test_reposo_mercado.py` usa para el mismo caso.
    """
    e = horas["22"]
    assert e["vend"] == ["ag4"]
    assert e["comp"] == ["ag1", "ag2", "ag3", "ag5", "ag6"]
    assert np.allclose(e["gn"], [1.381], rtol=0, atol=1e-12)
    assert np.allclose(e["dn"], [0.577, 0.525, 0.534, 0.262, 0.208],
                       rtol=0, atol=1e-12)
    assert e["piso"] == 114.0 and np.all(e["techo"] == 1250.0)


# ═══════════════ ronda de arreglos de la revision de 4c ═══════════════════
import corre_mediciones as CM                        # noqa: E402
import veredicto as V                                # noqa: E402
import medicion_regimenes as MA                      # noqa: E402
import medicion_merito_vendedores as MB              # noqa: E402
import medicion_suma_no_cabe as MC                   # noqa: E402
import medicion_estabilidad as MD                    # noqa: E402
import medicion_mu as ME                             # noqa: E402
import medicion_chacon as MG                         # noqa: E402
import selecciona_horas as SH                        # noqa: E402
os.chdir(_CWD)

TODOS_LOS_BLOQUES = {n for n, _ in A.bloques(1, 1)}


# ── grave 1: la perturbacion ejerce los filtros ────────────────────────────
def test_la_perturbacion_es_aditiva_y_mueve_los_bloques_nulos(horas):
    e = horas["22"]
    _f, X0, ix = A.construye(e)
    tramos = A.bloques(ix["I"], ix["J"], X0.size)
    nulos = [n for n, sl in tramos if np.all(X0[sl] == 0.0)]
    assert set(nulos) == {"filtro_lam", "filtro_bet"}, \
        "el arranque tiene que traer los dos filtros en cero"
    X = A.perturba(X0, tramos, np.random.default_rng(0), 0.05)
    for n, sl in tramos:
        assert np.any(X[sl] != X0[sl]), f"la perturbacion no movio {n}"
    cargado = A.estado_cargado(X0, ix["I"], ix["J"], np.random.default_rng(0))
    for n, sl in tramos:
        if n in ("filtro_lam", "filtro_bet"):
            assert np.all(cargado[sl] >= 1e3), f"{n} no quedo cargado"


# ── grave 3: las dos ramas nuevas del motor ────────────────────────────────
@pytest.mark.parametrize("caso,fecha", [("CHACON", "22"), ("CHACON", "14"),
                                        ("SINTETICA", "pisos")])
def test_todas_las_ramas_identicas_al_motor(caso, fecha):
    e = A.hora_de(caso, fecha)
    for rotulo, kw in A.ramas(e):
        r = A.comprueba_contra_el_motor(e, **kw)
        assert r["identico"], (f"{caso} {fecha} {rotulo}: |dif| = "
                               f"{r['dif_abs']:.3e} en {r['bloques']}")
        assert set(r["bloques_ejercidos"]) == TODOS_LOS_BLOQUES


def test_la_hora_sintetica_ejerce_el_piso_marginal():
    """Si el piso marginal fuera el minimo, la rama no probaria nada."""
    e = A.caso_pisos_distintos()
    assert A.piso_marginal(e) == 690.0 and e["piso"] == 600.0


def test_la_comprobacion_detecta_ramas_cruzadas():
    """Que no sea vacia: el arnes con el piso minimo frente al motor con el
    marginal, o con b_j frente a la alternativa, tiene que DIFERIR."""
    e = A.caso_pisos_distintos()
    r = A.comprueba_contra_el_motor(
        e, opciones_motor=dict(piso_juego="marginal", piso_j=e["piso_j"]))
    assert not r["identico"] and "precios" in r["bloques"]
    r = A.comprueba_contra_el_motor(
        e, opciones_motor=dict(costo_vendedor="alternativa",
                               piso_j=e["piso_j"]))
    assert not r["identico"] and "P" in r["bloques"]


# ── grave 2: M-D y el vector propio con signo ──────────────────────────────
I_MD, J_MD = 5, 2
N_MD = (I_MD + 1) + J_MD * I_MD            # 16


def _alternos(desde, hasta):
    u = np.zeros(N_MD)
    u[desde:hasta] = [(-1.0) ** k for k in range(hasta - desde)]
    return u


def _jac_con(u, lam):
    """-1 en todo, salvo lam en la direccion u."""
    u = u / np.linalg.norm(u)
    return -np.eye(N_MD) + (lam + 1.0) * np.outer(u, u)


def _regla_vieja_neutra(u) -> bool:
    """La regla de antes: abs del vector y maximo sobre las dos direcciones."""
    neutras = MD.direcciones_neutras(I_MD, J_MD)
    v = np.abs(u) / np.linalg.norm(np.abs(u))
    return float(np.max(np.abs(neutras @ v))) >= MD.TOL_ALINEADO


@pytest.mark.parametrize("bloque", ["reparto", "precios"])
def test_md_signos_alternos_de_suma_cero_es_inestable(bloque):
    """El caso de la revision: I = 5, J = 2, una direccion de signos alternos
    y suma cero dentro de un bloque. Es ortogonal a lo conservado y crece, de
    modo que es INESTABLE. La regla vieja la daba por neutra."""
    u = (_alternos(I_MD + 1, N_MD) if bloque == "reparto"
         else _alternos(0, I_MD + 1))
    assert abs(u[:I_MD + 1].sum()) < 1e-12 and abs(u[I_MD + 1:].sum()) < 1e-12
    assert _regla_vieja_neutra(u), "la prueba tiene que apuntar al defecto"
    c = MD.clasifica_valores_propios(_jac_con(u, 1.0), I_MD, J_MD)
    assert len(c["inestables"]) == 1
    assert c["inestables"][0]["alineacion"] < 1e-9


def test_md_lo_conservado_no_cuenta_como_inestable():
    neutras = MD.direcciones_neutras(I_MD, J_MD)
    for u in neutras:
        c = MD.clasifica_valores_propios(_jac_con(u, 1.0), I_MD, J_MD)
        assert c["inestables"] == []


def test_md_par_conjugado_ortogonal_es_inestable():
    a = _alternos(0, I_MD + 1)
    b = _alternos(I_MD + 1, N_MD)
    rng = np.random.default_rng(3)
    Q, _ = np.linalg.qr(np.column_stack([a, b, rng.standard_normal(
        (N_MD, N_MD - 2))]))
    D = -np.eye(N_MD)
    D[:2, :2] = [[0.5, -2.0], [2.0, 0.5]]      # 0,5 +- 2i
    c = MD.clasifica_valores_propios(Q @ D @ Q.T, I_MD, J_MD)
    assert len(c["inestables"]) == 1           # el par, contado una vez
    assert c["inestables"][0]["re"] == pytest.approx(0.5)
    c = MD.clasifica_valores_propios(-np.eye(N_MD), I_MD, J_MD)
    assert c["inestables"] == []


# ── registros sinteticos con la forma que escribe corre_mediciones ─────────
def _registro(medicion, familia, caso, fecha, k, regimen, E, dist,
              teqs=(0.0, 80.0, 160.0), tol=None, recorte_movio=False,
              final=None, refs=None, var=None, quieta=True, grupo="g"):
    """Una corrida sintetica con la forma que escribe la noche (sin
    `plan_total`, como los JSON lanzados antes de la re-revision). `dist` es
    {referencia: dict(dq, dp, dP, dsj)}, igual en todos los puntos de control
    salvo el primero, que va lejos. `refs` son los repartos cerrados de cada
    referencia ({ref: dict(P=...)}), `var` se anade a los ganchos, y con
    `quieta=False` el estado final todavia se mueve."""
    tol = tol or dict(tol_q_rel=1e-2, tol_p=0.5, clase="floja",
                      motivo="prueba")
    final = final or dict(p=[700.0], q=[1.0], ppond=700.0, parte=0.5)
    lejos = {r: dict(dq=9.0, dp=99.0, dP=9.0, dsj=9.0) for r in dist}
    filas = [dict(t=t / k, teq=t,
                  dq_dt=(1.0 if n == 0 else (0.0 if quieta else 0.5)),
                  dp_dt=0.0, nfev=100 * (n + 1), seg=float(n), **final,
                  dist=(lejos if n == 0 else {r: dict(d) for r, d in
                                              dist.items()}))
             for n, t in enumerate(teqs)]
    ver = {r: dict(consenso=PR.criterio_consenso(filas, r, E, tol),
                   teq80=PR.en_teq(filas, r, E, tol, 80.0),
                   teq160=PR.en_teq(filas, r, E, tol, 160.0),
                   final=PR.dentro(filas[-1], r, E, tol)) for r in dist}
    cortada = abs(teqs[-1] - 160.0) > 1e-9
    v = dict(k_lento=k)
    v.update(var or {})
    return dict(spec=dict(medicion=medicion, familia=familia, caso=caso,
                          fecha=fecha, etq=f"{familia} k{k:g}", grupo=grupo,
                          var=v),
                msg=("ok" if not cortada else "tope 3600 s en [..]"),
                cortada=cortada, teq_alcanzado=teqs[-1], nfev=filas[-1]["nfev"],
                recorte_movio=recorte_movio, regimen=regimen, E=E,
                tolerancia=tol, filas=filas, veredicto=ver, seg=1.0,
                cerrada=(refs or {}))


# Los repartos cerrados de las tres reglas en una hora de M-B: el piso y el
# costo despachan a vendedores distintos (la hora DISCRIMINA), o igual.
REFS_DISCRIMINA = {"cerrada": dict(P=[[1.0, 0.0], [0.0, 1.0]]),
                   "costo": dict(P=[[0.0, 1.0], [1.0, 0.0]]),
                   "llenado": dict(P=[[0.5, 0.5], [0.5, 0.5]])}
REFS_IGUALES = {"cerrada": dict(P=[[1.0, 0.0], [0.0, 1.0]]),
                "costo": dict(P=[[1.0, 0.0], [0.0, 1.0]]),
                "llenado": dict(P=[[0.5, 0.5], [0.5, 0.5]])}


def registros_mb(n_horas=6, E=2.0, refs=REFS_DISCRIMINA):
    """M-B cuando la alternativa reproduce la regla del piso y el costo
    nivelado la del costo. Del lado de los compradores las tres reglas dan lo
    mismo (compradores cortos: cada uno recibe su deficit); lo que cambia es el
    reparto entre vendedores, dP."""
    bien = dict(dq=1e-6, dp=1e-3, dP=1e-5, dsj=1e-5)
    mal = dict(dq=1e-6, dp=1e-3, dP=0.3, dsj=0.3)
    fuera = []
    for h in range(n_horas):
        fecha = f"2025-05-{h + 1:02d} 12:00"
        for k in (100.0, 1000.0):
            fuera.append(_registro("M-B", "costo alternativa", "E4", fecha, k,
                                   "compradores_cortos", E,
                                   dict(cerrada=bien, costo=mal, llenado=mal),
                                   refs=refs))
            fuera.append(_registro("M-B", "costo lcoe", "E4", fecha, k,
                                   "compradores_cortos", E,
                                   dict(cerrada=mal, costo=bien, llenado=mal),
                                   refs=refs))
    return fuera


def _veredicto_viejo_dP(resultados, regla):
    """La clave de antes: la hora sin mirar la variante, todas dentro."""
    horas = {}
    for r in resultados:
        horas.setdefault((r["spec"]["caso"], r["spec"]["fecha"]), []).append(r)
    return sum(all(c["filas"][-1]["dist"][regla]["dP"] <= 1e-3 * c["E"]
                   for c in corridas) for corridas in horas.values())


# ── critico 1: la familia en la clave; M-B distingue las dos reglas ───────
def test_mb_distingue_las_dos_reglas():
    res = registros_mb()
    # Antes: las tres reglas en cero, D64 indecidible.
    assert all(_veredicto_viejo_dP(res, r) == 0
               for r in ("cerrada", "costo", "llenado"))
    texto = MB.veredicto(res)
    assert "con costo alternativa: gana piso (D64)" in texto
    assert "con costo lcoe: gana costo (D52)" in texto
    assert "DISTINGUE" in texto
    # El rotulo generico (por q y p) no sale en M-B: diria «reposo verificado»
    # tambien para la regla que pierde, porque con compradores cortos las tres
    # reglas dan el mismo q.
    completo = V.resume(res)
    assert "reposo verificado" not in completo
    assert "(ver el juicio propio)" in completo
    # Y la tabla generica cuenta cada familia aparte.
    grupos, _ = V.agrupa(res)
    for (reg, ref, fam), horas_g in grupos.items():
        cuentas = [V.cuenta_hora(c, ref) for c in horas_g.values()]
        esperado = ((fam == "costo alternativa" and ref == "cerrada")
                    or (fam == "costo lcoe" and ref == "costo"))
        assert sum(c["con_dP"] for c in cuentas) == (6 if esperado else 0), \
            (fam, ref)


def test_ma_las_dos_aceleraciones_son_una_familia():
    """En M-A una hora pasa si pasan sus dos aceleraciones, no una sola."""
    bien = dict(dq=1e-5, dp=0.01, dP=1e-5, dsj=1e-5)
    mal = dict(dq=0.5, dp=5.0, dP=0.5, dsj=0.5)
    res = [_registro("M-A", "V3a acelerada", "E0", "2025-05-09 13:00", 100.0,
                     "interiores", 1.0, dict(cerrada=bien)),
           _registro("M-A", "V3a acelerada", "E0", "2025-05-09 13:00", 1000.0,
                     "interiores", 1.0, dict(cerrada=mal))]
    grupos, _ = V.agrupa(res)
    (clave, horas_g), = grupos.items()
    c = V.cuenta_hora(next(iter(horas_g.values())), "cerrada")
    assert c["juzgada"] and not c["dentro"] and c["alguna"]


# ── critico 2: el brazo sin acelerar y las cortadas ────────────────────────
def test_ma_tiene_brazo_sin_acelerar_en_los_grupos_libres():
    horas_f = {"E0": {g: [dict(fecha="2025-05-09 13:00")] * 12
                      for g in MA.GRUPOS}}
    sp = MA.specs(horas_f)
    k1 = [s for s in sp if s["var"]["k_lento"] == 1.0]
    assert {s["grupo"] for s in k1} == set(MA.GRUPOS_LIBRES)
    assert all(s["familia"] == MA.SIN_ACELERAR and s["cortes"][-1] == 160
               and s["tope"] == 3600.0 for s in k1)
    assert len(sp) == 6 * 10 * 2 + 2 * 10
    # Con k = 1 y compradores libres, la tolerancia es la estricta del plan.
    assert PR.tolerancias("interiores", 1.0)["clase"] == "estricta"
    assert PR.tolerancias("suma_no_cabe", 1.0)["clase"] == "estricta"


def test_una_corrida_cortada_no_hunde_su_hora():
    bien = dict(dq=1e-5, dp=0.01, dP=1e-5, dsj=1e-5)
    res = [_registro("M-A", "V3a acelerada", "E0", "h", 100.0, "interiores",
                     1.0, dict(cerrada=bien)),
           _registro("M-A", "V3a acelerada", "E0", "h", 1000.0, "interiores",
                     1.0, dict(cerrada=bien), teqs=(0.0, 20.0, 40.0))]
    grupos, _ = V.agrupa(res)
    c = V.cuenta_hora(next(iter(next(iter(grupos.values())).values())),
                      "cerrada")
    assert c["juzgada"] and c["dentro"] and c["cortadas"] == 1
    # Y si todas se cortan, la hora no se juzga (ni dentro ni fuera).
    solo = [res[1]]
    grupos, _ = V.agrupa(solo)
    c = V.cuenta_hora(next(iter(next(iter(grupos.values())).values())),
                      "cerrada")
    assert not c["juzgada"] and c["cortadas"] == 1


# ── critico 1b: M-G contra su tabla ────────────────────────────────────────
def test_mg_se_juzga_contra_la_tabla_publicada():
    reposo = dict(p=[833.3333, 833.3333, 833.3333, 1250.0, 1250.0],
                  q=[0.303667, 0.303667, 0.303667, 0.262, 0.208],
                  ppond=975.14, parte=0.758)
    camino = dict(p=[947.6, 947.6, 947.6, 1037.0, 1120.0],
                  q=[0.30, 0.30, 0.30, 0.26, 0.21], ppond=990.0, parte=0.772)
    d = dict(dq=0.0, dp=0.0, dP=0.0, dsj=0.0)
    res = [_registro("M-G", MG.BARRERA, "CHACON", "22", 100.0, "topados",
                     1.381, dict(cerrada=d), final=reposo),
           _registro("M-G", MG.BARRERA, "CHACON", "22", 1.0, "topados",
                     1.381, dict(cerrada=d), teqs=(0.0, 20.0, 40.0),
                     final=camino)]
    texto = MG.veredicto(res)
    assert "brazo k = 1: llego a teq 40" in texto      # se publica, no falla
    assert "CUMPLE  precios 833,3 x 3 y 1 250 x 2" in texto
    assert "CUMPLE  reparto [0,3037 x 3; 0,262; 0,208]" in texto
    assert "CUMPLE  parte del vendedor 0,758" in texto
    # El 0,77 del plan era el transitorio a t = 0,3: ya no esta en la
    # aceptacion (decision del controlador, 2026-09-18).
    assert "0,77 " not in texto and "0,77)" not in texto
    assert all(abs(v - 0.77) > 1e-9 for _t, m, v, _tol, _f
               in MG.ESPERADO[("22", MG.BARRERA)] if m == "parte")
    assert "con el brazo k = 100" in texto
    # En M-G la tabla generica no rotula.
    assert "(ver el juicio propio)" in V.tabla(res, rotular=False)
    assert "M-G CONTRA LA TABLA" in V.resume(res)


@pytest.mark.parametrize("final,lectura", [
    (dict(p=[114.0] * 5, q=[0.3] * 5, ppond=114.2, parte=0.0005), "(b)"),
    (dict(p=[114.0, 380.3, 114.0, 114.0, 114.0], q=[0.3] * 5, ppond=225.4,
          parte=0.0985), "(a)"),
    (dict(p=[600.0] * 5, q=[0.3] * 5, ppond=600.0, parte=0.43), "(c)"),
])
def test_mg_el_brazo_de_precio_dice_su_lectura(final, lectura):
    d = dict(dq=0.0, dp=0.0, dP=0.0, dsj=0.0)
    res = [_registro("M-G", MG.PRECIO, "CHACON", "22", 100.0, "topados",
                     1.381, dict(cerrada=d), final=final)]
    texto = MG.veredicto(res)
    assert f"=> se cumple la lectura {lectura}" in texto or (
        lectura == "(c)" and "=> (c) no se cumple ninguna" in texto)


def test_mg_corre_en_la_configuracion_del_codigo_de_la_autora():
    """La de la sonda del consenso y la de H-88: competencia `matlab` y oferta
    a partes iguales, en los dos brazos, con nivel c136 y el Algoritmo 3."""
    for sp in MG.specs({}):
        assert sp["var"]["comp"] == "matlab"
        assert sp["var"]["arranque"] == "iguales"
        assert sp["nivel"] == "c136"
        assert sp["cerrada"]["modo_presupuesto"] == "algoritmo3"


def test_mg_la_tabla_de_las_14_es_la_forma_cerrada():
    e = A.hora_de("CHACON", "14")
    r = PR.resuelve(e, modo_presupuesto="algoritmo3", pi_gs=1250.0)
    tabla = dict((m, v) for _t, m, v, _tol, _f in MG.ESPERADO[("14",
                                                                MG.BARRERA)])
    assert np.allclose(r.pi_reposo, tabla["p"], atol=0.5)
    assert np.allclose(r.q, tabla["q"], atol=1e-3)
    assert abs(r.parte_vendedor - tabla["parte"]) <= 0.005


# ── medio 1: una medicion sin corridas no sale con 0 ───────────────────────
def test_una_medicion_sin_corridas_sale_con_3(tmp_path, capsys):
    vacia = tmp_path / "sin_horas"
    vacia.mkdir()
    cod = CM.main(["--medicion", "medicion_suma_no_cabe", "--salida",
                   str(tmp_path / "m_c.json"), "--horas", str(vacia)])
    assert cod == 3
    assert "CERO CORRIDAS" in capsys.readouterr().out
    assert not (tmp_path / "m_c.json").exists()
    assert MD.main(["--horas", str(vacia), "--salida",
                    str(tmp_path / "m_d.json")]) == 3


# ── medio 2: muestra minima y el n siempre ─────────────────────────────────
def test_rotulo_con_muestra_minima():
    assert V.MIN_MUESTRA == PR.MIN_MUESTRA == MB.MIN_MUESTRA == 5
    assert V.rotulo(4, 4) == "muestra insuficiente (n = 4)"
    assert V.rotulo(5, 5) == "reposo verificado (n = 5)"
    assert V.rotulo(9, 10) == "regla declarada (90 %, n = 10)"


# ── medio 3: la tolerancia declarada ───────────────────────────────────────
def test_mc_y_me_usan_la_tolerancia_que_declaran():
    horas_f = {"E0": {"suma_no_cabe": [dict(fecha="f")] * 3},
               "CV2": {"suma_no_cabe": [dict(fecha="g")] * 3}}
    for sp in MC.specs(horas_f):
        assert sp["tolerancia"] is MC.TOLERANCIA
    horas_f = {"E0": {g: [dict(fecha="f")] * 3 for g in ME.GRUPOS}}
    for sp in ME.specs(horas_f):
        assert sp["tolerancia"] is ME.TOLERANCIA
    t = PR.tolerancias("interiores", 100.0, declarada=MC.TOLERANCIA)
    assert (t["tol_q_rel"], t["tol_p"]) == (1e-3, 0.5)
    assert t["clase"] == "declarada M-C"
    with pytest.raises(ValueError):
        PR.tolerancias("interiores", 1.0, declarada=dict(tol_p=0.5))


# ── medio 4: los cuatro arranques entre si y la energia afectada ───────────
def _arranque(fecha, E, q, p, cortada=False, nivel="sigma", oferta="iguales",
              dist=None):
    """Un arranque de M-C: su arranque de precios va en `spec.nivel` y el de
    la oferta en `spec.var.arranque`, como en la noche."""
    d = dist or dict(dq=0.0, dp=0.0, dP=0.0, dsj=0.0)
    r = _registro("M-C", MC.FAMILIA, "E0", fecha, 100.0, "suma_no_cabe", E,
                  dict(cerrada=d),
                  teqs=((0.0, 80.0, 160.0) if not cortada else (0.0, 20.0)),
                  final=dict(p=p, q=q, ppond=700.0, parte=0.4),
                  var=dict(arranque=oferta))
    r["spec"]["nivel"] = nivel
    r["spec"]["etq"] = f"oferta {oferta} + precios {nivel}"
    return r


def _cuatro(fecha, E, sigma, medio, sigma_f=None, medio_f=None):
    """Los cuatro arranques de una hora: (q, p) final de cada arranque de
    precios con la oferta iguales, y con la factible si se da otro."""
    return [_arranque(fecha, E, *sigma, nivel="sigma", oferta="iguales"),
            _arranque(fecha, E, *(sigma_f or sigma), nivel="sigma",
                      oferta="factible"),
            _arranque(fecha, E, *medio, nivel="medio", oferta="iguales"),
            _arranque(fecha, E, *(medio_f or medio), nivel="medio",
                      oferta="factible")]


def test_mc_multiplicidad_dentro_de_un_arranque_y_energia():
    a = ([1.0, 1.0], [700.0, 710.0])
    b = ([1.5, 0.5], [700.0, 710.0])
    # `entre_arranques` compara lo que se le da.
    iguales = [_arranque("A", 2.0, *a) for _ in range(4)]
    assert not MC.entre_arranques(iguales)["multiple"]
    r = MC.entre_arranques(iguales[:1] + [_arranque("A", 2.0, *b)])
    assert r["multiple"] and r["dq"] == pytest.approx(0.5)
    # La hora A tiene las dos ofertas de sigma en sitios distintos; la B no.
    res = (_cuatro("A", 2.0, a, a, sigma_f=b)
           + _cuatro("B", 3.0, ([1.0, 2.0], [690.0, 695.0]),
                     ([1.0, 2.0], [690.0, 695.0])))
    texto = MC.veredicto(res)
    assert "1 en SITIOS DISTINTOS (varios reposos)" in texto
    assert "VARIOS REPOSOS E0 A (precios sigma)" in texto
    assert "2.0000 de 5.0000 (kWh) de la muestra = 40.00 %" in texto
    assert "DECLARADA por multiplicidad" in texto
    # Un arranque cortado antes de teq 160 no entra en la comparacion.
    r = MC.entre_arranques(iguales[:3] + [_arranque("A", 2.0, [9.0, 9.0],
                                                    [1.0, 1.0], cortada=True)])
    assert r["comparados"] == 3 and not r["multiple"]


# ── medio 5: la hora con recorte que movio el reposo se aparta ─────────────
def test_la_hora_con_recorte_movido_no_cuenta():
    bien = dict(dq=1e-5, dp=0.01, dP=1e-5, dsj=1e-5)
    res = [_registro("M-A", "V3a acelerada", "E0", "h", 100.0, "interiores",
                     1.0, dict(cerrada=bien), recorte_movio=True)]
    grupos, apartadas = V.agrupa(res)
    assert grupos == {} and len(apartadas) == 1
    assert "APARTADAS" in V.tabla(res)


# ── medio 6: el umbral de descarte de la seleccion ─────────────────────────
@pytest.mark.parametrize("descartes,excesivo", [(3, False), (4, True)])
def test_seleccion_falla_si_descarta_demasiado(descartes, excesivo):
    malas = set(range(descartes))

    def comprueba(h):
        if h in malas:
            return None, "otro regimen", f"la hora {h} no casa"
        return dict(hora=h), "", ""
    x = SH.examina_grupo("interiores", list(range(10)), 40, comprueba)
    assert x["examinadas"] == 10 and x["descartadas"] == descartes
    assert x["excesivo"] is excesivo
    assert x["motivos"] == ({"otro regimen": descartes} if descartes else {})


# ═══════════════ re-revision de 4c: la capa del veredicto ════════════════
# Todo se lee de JSON con la forma que escribe la noche lanzada ANTES de este
# arreglo (sin `plan_total`), que es sobre los que se volvera a correr
# `veredicto.py`.

# ── N1: M-B exige el 95 % de las horas que discriminan, y cinco de ellas ──
def _mb_horas(n_horas, n_piso, refs=REFS_DISCRIMINA, E=2.0, cortadas=0):
    """n_horas de «costo alternativa»; en n_piso reproduce la regla del piso,
    en el resto ninguna; las `cortadas` ultimas no llegan a teq 160."""
    bien = dict(dq=1e-6, dp=1e-3, dP=1e-5, dsj=1e-5)
    mal = dict(dq=1e-6, dp=1e-3, dP=0.3, dsj=0.3)
    fuera = []
    for h in range(n_horas):
        piso = bien if h < n_piso else mal
        teqs = ((0.0, 20.0, 40.0) if h >= n_horas - cortadas
                else (0.0, 80.0, 160.0))
        for k in (100.0, 1000.0):
            fuera.append(_registro(
                "M-B", "costo alternativa", "E4", f"h{h:02d}", k,
                "compradores_cortos", E,
                dict(cerrada=piso, costo=mal, llenado=mal), refs=refs,
                teqs=teqs))
    return fuera


def test_n1_mb_no_gana_con_2_de_30():
    """El ejemplo de la re-revision: la regla del piso reproduce 2 de 30 horas.
    Antes ganaba (era la que mas tenia); ahora no llega al 95 %."""
    texto = MB.veredicto(_mb_horas(30, 2))
    assert "ninguna regla alcanza el 95 %" in texto
    assert "gana" not in texto
    assert "30 discriminan" in texto
    assert "D64 NO se puede decidir" in texto


def test_n1_mb_pocas_horas_que_discriminan():
    """30 horas, pero solo 3 donde el piso y el costo despachan distinto: las
    otras 27 las reproducen las dos reglas a la vez y no deciden nada."""
    res = (_mb_horas(3, 3)
           + [r for r in _mb_horas(30, 30, refs=REFS_IGUALES)
              if r["spec"]["fecha"] >= "h03"])
    texto = MB.veredicto(res)
    assert "3 discriminan" in texto
    assert "muestra insuficiente: solo 3 horas discriminan" in texto


def test_n1_mb_gana_con_el_95_y_dice_lo_apartado_y_lo_cortado():
    res = _mb_horas(20, 20, cortadas=1)
    res[0]["recorte_movio"] = True                 # una corrida apartada
    res[1]["recorte_movio"] = True
    texto = MB.veredicto(res)
    # 19 horas (una apartada), 1 sin corrida en teq 160: 18 de 19 = 94,7 %.
    assert "1 apartadas" in texto and "1 sin ninguna corrida en teq 160" in texto
    assert "ninguna regla alcanza el 95 %" in texto
    texto = MB.veredicto(_mb_horas(20, 20))
    assert "con costo alternativa: gana piso (D64)" in texto


# ── N2: el denominador son las horas del regimen ───────────────────────────
def test_n2_las_horas_cortadas_cuentan_como_no_llega():
    """El ejemplo de la re-revision: 10 horas, 5 dentro y 5 cortadas. Antes
    salia «verificado (n = 5)»; ahora es regla declarada con n = 10."""
    bien = dict(dq=1e-5, dp=0.01, dP=1e-5, dsj=1e-5)
    res = []
    for h in range(10):
        teqs = (0.0, 80.0, 160.0) if h < 5 else (0.0, 20.0, 40.0)
        res.append(_registro("M-A", "V3a acelerada", "E0", f"h{h}", 100.0,
                             "interiores", 1.0, dict(cerrada=bien),
                             teqs=teqs))
    texto = V.tabla(res)
    assert "regla declarada (50 %, n = 10)" in texto
    assert "reposo verificado" not in texto


def test_n2_tambien_en_mb():
    texto = MB.veredicto(_mb_horas(10, 10, cortadas=5))
    assert "5 de 10" in texto            # la regla del piso: 5 de 10 horas
    assert "ninguna regla alcanza el 95 %" in texto


# ── N3: la medicion incompleta ─────────────────────────────────────────────
def test_n3_codigo_propio_y_faltantes():
    assert CM.CODIGO_INCOMPLETA == V.CODIGO_INCOMPLETA == 4
    assert CM.faltantes(8, {0, 1, 2}) == [3, 4, 5, 6, 7]
    assert CM.faltantes(8, set(range(8))) == []
    assert CM.faltantes(8, {5, 6, 7}, desde=5) == []


def _mg_hechos(indices, con_plan=False):
    d = dict(dq=0.0, dp=0.0, dP=0.0, dsj=0.0)
    fuera = []
    specs = MG.specs({})
    for n in indices:
        sp = specs[n]
        r = _registro("M-G", sp["familia"], sp["caso"], sp["fecha"],
                      sp["var"]["k_lento"], "topados", 1.381, dict(cerrada=d),
                      grupo=sp["grupo"])
        r["spec"]["etq"] = sp["etq"]
        if con_plan:
            r["plan_total"], r["plan_indice"] = len(specs), n
        fuera.append(r)
    return fuera


def test_n3_deduce_el_plan_de_una_noche_sin_plan_total(tmp_path):
    """La noche lanzada antes del arreglo no guarda `plan_total`: el plan se
    deduce del guion y de los ficheros de seleccion."""
    res = _mg_hechos([0, 1, 2])
    p = V.plan_de(res, tmp_path)
    assert (p["total"], p["hechas"]) == (8, 3) and "deducido" in p["fuente"]
    texto, incompleta = V.aviso_plan(res, tmp_path)
    assert incompleta and "MEDICION INCOMPLETA: 3 de 8" in texto
    assert "MEDICION INCOMPLETA: 3 de 8" in V.resume(res, tmp_path)
    # Completa: sin aviso.
    assert V.aviso_plan(_mg_hechos(range(8)), tmp_path)[1] is False


def test_n3_con_plan_total_guardado():
    res = _mg_hechos([0, 3, 5], con_plan=True)
    p = V.plan_de(res)
    assert (p["total"], p["hechas"]) == (8, 3) and "guardado" in p["fuente"]


def test_n3_el_plan_de_ma_sale_de_la_seleccion(tmp_path):
    """Para M-A el plan depende de la muestra: se lee de horas_<caso>.json."""
    import json as _json
    por_regimen = {g: [dict(fecha=f"2025-05-09 {h:02d}:00") for h in range(12)]
                   for g in MA.GRUPOS}
    (tmp_path / "horas_E0.json").write_text(_json.dumps(
        dict(caso="E0", por_regimen=por_regimen)), encoding="utf-8")
    plan = MA.specs({"E0": por_regimen})
    d = dict(dq=0.0, dp=0.0, dP=0.0, dsj=0.0)
    res = []
    for sp in plan[:7]:
        r = _registro("M-A", sp["familia"], sp["caso"], sp["fecha"],
                      sp["var"]["k_lento"], "interiores", 1.0,
                      dict(cerrada=d), grupo=sp["grupo"])
        r["spec"]["etq"] = sp["etq"]
        res.append(r)
    p = V.plan_de(res, tmp_path)
    assert (p["total"], p["hechas"]) == (len(plan), 7)


def test_n3_veredicto_sale_con_4_si_falta_algo(tmp_path):
    import json as _json
    f = tmp_path / "m_g_chacon.json"
    f.write_text(_json.dumps(_mg_hechos([0, 1, 2])), encoding="utf-8")
    assert V.main([str(f), "--salida", str(tmp_path / "v.txt")]) == 4
    assert "MEDICION INCOMPLETA: 3 de 8" in (tmp_path / "v.txt").read_text(
        encoding="utf-8")
    f.write_text(_json.dumps(_mg_hechos(range(8))), encoding="utf-8")
    assert V.main([str(f)]) == 0


# ── N4: M-E compara los tres mu de cada hora ───────────────────────────────
def _me(fecha, finales, quietos=(True, True, True)):
    d = dict(dq=0.0, dp=0.0, dP=0.0, dsj=0.0)
    fuera = []
    for mu, final, quieta in zip(ME.MUS, finales, quietos):
        fuera.append(_registro(
            "M-E", f"mu {mu:g}", "E0", fecha, 1000.0, "interiores", 2.0,
            dict(cerrada=d), var=dict(mu_ent=mu), quieta=quieta,
            final=dict(p=final[1], q=final[0], ppond=700.0, parte=0.5)))
    return fuera


def test_n4_me_compara_los_mu_entre_si():
    igual = ([1.0, 1.0], [700.0, 710.0])
    otro = ([1.5, 0.5], [700.0, 710.0])
    res = []
    for h in range(5):                           # cinco horas que coinciden
        res += _me(f"c{h}", [igual] * 3)
    res += _me("mueve", [igual, igual, otro])    # mu = 3 va a otro sitio
    res += _me("sin", [igual, igual, igual], quietos=(True, False, False))
    texto = ME.veredicto(res)
    assert "en 5 los mu que llegaron coinciden" in texto
    assert "en 1 el reposo CAMBIA con mu" in texto
    assert "MU MUEVE EL REPOSO E0 mueve" in texto
    assert "1 no se pueden comparar" in texto
    # Y la tabla generica de M-E no rotula (cada mu tiene n = 2 por grupo).
    assert "(ver el juicio propio)" in V.resume(res)


def test_n4_me_mu_solo_velocidad_con_cinco_horas():
    igual = ([1.0, 1.0], [700.0, 710.0])
    res = []
    for h in range(5):
        res += _me(f"c{h}", [igual] * 3)
    assert "mu solo cambia la velocidad" in ME.veredicto(res)


# ── N5: M-C y M-G solo con estados quietos ─────────────────────────────────
def test_n5_mc_moverse_no_es_multiplicidad():
    """Una oferta que en teq 160 todavia se mueve no cuenta: si el par sigma
    llego al mismo sitio, la hora esta en el MISMO sitio aunque el par medio no
    se comparara; si el par sigma no se comparo, la hora no se da por
    comparada (re-revision 4)."""
    a = ([1.0, 1.0], [700.0, 710.0])
    res = _cuatro("A", 2.0, a, a, medio_f=([1.9, 0.1], [700.0, 710.0]))
    for f in res[3]["filas"]:                  # medio + factible, lenta
        f["dq_dt"] = 0.5
    r = MC.entre_arranques(res[2:])
    assert not r["multiple"] and r["comparados"] == 1 and r["moviendose"] == 1
    texto = MC.veredicto(res)
    assert "1 con el par sigma en el MISMO sitio" in texto
    assert "precios medio: 0 con el par en el MISMO sitio, 0 en SITIOS "            "DISTINTOS y 1 sin el par comparado" in texto
    for c in (res[1], res[3]):                 # las dos factibles, lentas
        for f in c["filas"]:
            f["dq_dt"] = 0.5
    texto = MC.veredicto(res)
    assert "1 SIN EL PAR SIGMA COMPARADO" in texto
    assert "VARIOS REPOSOS" not in texto


def test_n5_mg_un_transitorio_no_se_lee_contra_la_tabla():
    reposo = dict(p=[833.3333, 833.3333, 833.3333, 1250.0, 1250.0],
                  q=[0.303667, 0.303667, 0.303667, 0.262, 0.208],
                  ppond=975.14, parte=0.758)
    d = dict(dq=0.0, dp=0.0, dP=0.0, dsj=0.0)
    res = [_registro("M-G", MG.BARRERA, "CHACON", "22", 100.0, "topados",
                     1.381, dict(cerrada=d), final=reposo, quieta=False)]
    texto = MG.veredicto(res)
    assert "todavia EN MOVIMIENTO" in texto
    assert "NO LLEGO" in texto and "CUMPLE" not in texto
    # El brazo de precio se juzga con lo que lee su tabla (re-revision 4): su
    # transitorio es de precios, no de reparto.
    res = [_registro("M-G", MG.PRECIO, "CHACON", "22", 100.0, "topados",
                     1.381, dict(cerrada=d), quieta=False,
                     final=dict(p=[114.0] * 5, q=[0.3] * 5, ppond=114.0,
                                parte=0.0))]
    for f in res[0]["filas"][1:]:
        f["dp_dt"] = 0.5
    assert "sin lectura: el brazo de precio no llego" in MG.veredicto(res)


# ═══════════════ re-revision 2 de 4c: NM1, NM2 y m-b ═════════════════════
_D0 = dict(dq=0.0, dp=0.0, dP=0.0, dsj=0.0)


def _lento(fecha="h", q80=(0.92, 1.08), q160=(1.0, 1.0), E=2.0,
           dq_dt=9e-4, medicion="M-C"):
    """Una corrida con las derivadas JUSTO BAJO 1e-3 en sus ultimos puntos,
    pero cuyo reparto todavia se mueve entre teq 80 y teq 160: el transitorio
    lento de la re-revision 2."""
    r = _registro(medicion, MC.FAMILIA, "E0", fecha, 100.0, "suma_no_cabe", E,
                  dict(cerrada=_D0),
                  final=dict(p=[700.0, 710.0], q=list(q160), ppond=700.0,
                             parte=0.4))
    r["filas"][1]["q"] = list(q80)
    for f in r["filas"][1:]:
        f["dq_dt"] = dq_dt
    return r


# ── NM1: la quietud compara el estado entre teq 80 y teq 160 ───────────────
def test_nm1_un_transitorio_lento_ya_no_esta_quieto():
    lento = _lento()
    assert all(f["dq_dt"] < 1e-3 for f in lento["filas"][-2:])
    quieta, motivo = V.quietud(lento)
    assert not quieta and "entre teq 80 y 160" in motivo
    # El mismo estado sin moverse entre 80 y 160 si esta quieto.
    assert V.esta_quieta(_lento(q80=(1.0, 1.0)))
    # Sin punto en teq 80 (el brazo k = 1 de M-G llega a teq 40): no se sabe.
    corto = _registro("M-G", MG.BARRERA, "CHACON", "22", 1.0, "topados", 1.381,
                      dict(cerrada=_D0), teqs=(0.0, 20.0, 40.0))
    quieta, motivo = V.quietud(corto)
    assert not quieta and "teq 80 y 160" in motivo


def test_nm1_en_mc_un_transitorio_lento_no_es_multiplicidad():
    """Tres arranques quietos en el mismo sitio y uno lento que acaba en otro:
    antes contaba como «varios reposos»; ahora no llego."""
    iguales = [_lento(q80=(1.0, 1.0)) for _ in range(3)]
    lento = _lento(q80=(1.3, 0.7), q160=(1.2, 0.8))
    r = MC.entre_arranques(iguales + [lento])
    assert not r["multiple"] and r["comparados"] == 3 and r["moviendose"] == 1


def test_nm1_en_me_un_mu_lento_no_mueve_el_reposo():
    igual = ([1.0, 1.0], [700.0, 710.0])
    res = _me("h", [igual] * 3)
    lento = res[2]                             # mu = 3, en otro sitio y lento
    lento["filas"][-1]["q"] = [1.2, 0.8]
    lento["filas"][1]["q"] = [1.3, 0.7]
    for f in lento["filas"][1:]:
        f["dq_dt"] = 9e-4
    texto = ME.veredicto(res)
    assert "MU MUEVE EL REPOSO" not in texto
    assert "(1 de las que coinciden lo hacen con solo dos mu" in texto


# ── NM2: al releer se recalcula con la tolerancia de hoy ───────────────────
def _guardado_con_tolerancia_floja(dq=0.1, E=2.0):
    """Una corrida de M-A cuyos indicadores se calcularon al correr con una
    tolerancia de reparto de 1e-1·E (dentro), y cuya distancia guardada es
    dq = 0,05·E: con la de hoy (1e-2·E, floja) queda fuera."""
    dist = dict(dq=dq, dp=0.01, dP=dq, dsj=dq)
    return _registro("M-A", "V3a acelerada", "E0", "h", 100.0, "interiores", E,
                     dict(cerrada=dist),
                     tol=dict(tol_q_rel=1e-1, tol_p=0.5, clase="de la noche",
                              motivo="prueba"))


def test_nm2_cambiar_la_tolerancia_cambia_el_veredicto_al_releer(monkeypatch):
    r = _guardado_con_tolerancia_floja()
    # Al correr, dentro.
    assert r["veredicto"]["cerrada"]["teq160"]["dentro"] is True
    # Al releer con la tolerancia de hoy (floja, 1e-2·E), fuera.
    c = V.cuenta_hora([r], "cerrada")
    assert c["juzgada"] and c["dentro"] is False and c["guardados"] == 0
    assert c["clases"] == ["floja"]
    # Si la tolerancia de hoy cambia, el veredicto releido cambia con ella.
    monkeypatch.setattr(PR, "TOL_Q_REL_FLOJA", 1e-1)
    assert V.cuenta_hora([r], "cerrada")["dentro"] is True


def test_nm2_sin_regimen_usa_el_indicador_guardado_y_lo_dice():
    r = _guardado_con_tolerancia_floja()
    del r["regimen"]
    j = V.rejuzga(r, "cerrada")
    assert j["fuente"].startswith("guardado") and j["dentro160"] is True
    assert "AVISO: en 1 juicios de corrida no se pudo recalcular" in V.tabla([r])


def test_nm2_el_criterio_de_consenso_tambien_se_recalcula(monkeypatch):
    bien = dict(dq=1e-5, dp=0.01, dP=1e-5, dsj=1e-5)
    r = _registro("M-A", "V3a acelerada", "E0", "h", 100.0, "interiores", 1.0,
                  dict(cerrada=bien))
    assert V.rejuzga(r, "cerrada")["llega"] is True
    # Un criterio de hoy mas exigente (ninguna derivada queda bajo cero) se
    # recoge al releer. Se cambia la funcion y no la constante, porque la
    # constante entra como argumento por defecto al definirse.
    original = PR.criterio_consenso
    monkeypatch.setattr(PR, "criterio_consenso",
                        lambda filas, nombre, E, tol: original(
                            filas, nombre, E, tol, tol_derivada=0.0))
    assert V.rejuzga(r, "cerrada")["llega"] is False


# ── m-b: una hora cuyas corridas fallaron todas cuenta como «falla» ────────
def _falla(medicion, familia, fecha, caso="E0", grupo="interiores", k=100.0,
           referencias=None):
    return dict(spec=dict(medicion=medicion, familia=familia, caso=caso,
                          fecha=fecha, grupo=grupo, etq=f"{familia} k{k:g}",
                          var=dict(k_lento=k), referencias=referencias or {}),
                msg="FALLA RuntimeError: prueba", filas=[], veredicto={},
                cerrada={}, seg=0.0)


def test_mb_una_hora_toda_fallida_cuenta_en_el_denominador():
    bien = dict(dq=1e-5, dp=0.01, dP=1e-5, dsj=1e-5)
    res = [_registro("M-A", "V3a acelerada", "E0", f"b{h}", 100.0,
                     "interiores", 1.0, dict(cerrada=bien), grupo="interiores")
           for h in range(5)]
    res += [_falla("M-A", "V3a acelerada", f"f{h}") for h in range(5)]
    horas = {"E0": {"interiores": [dict(fecha=f"f{h}", regimen="interiores")
                                   for h in range(5)]}}
    texto = V.tabla(res, horas=horas)
    # Antes: las fallidas salian y el rotulo era «verificado (n = 5)».
    assert "regla declarada (50 %, n = 10)" in texto
    assert "reposo verificado" not in texto
    grupos, _ = V.agrupa(res, horas)
    (clave, hs), = grupos.items()
    assert clave[0] == "interiores"
    assert sum(V.cuenta_hora(c, "cerrada")["falla"] for c in hs.values()) == 5
    # Sin la seleccion no se sabe su regimen: salen aparte, como «?».
    grupos, _ = V.agrupa(res)
    assert {k[0] for k in grupos} == {"interiores", "?"}


def test_mb_las_fallidas_tambien_en_los_juicios_propios():
    iguales = _cuatro("A", 2.0, ([1.0, 1.0], [700.0, 710.0]),
                      ([1.0, 1.0], [700.0, 710.0]))
    fallida = [_falla("M-C", MC.FAMILIA, "Z", grupo="suma_no_cabe")
               for _ in range(4)]
    texto = MC.veredicto(iguales + fallida)
    assert "2 horas" in texto and "1 FALLARON en todas sus corridas" in texto
    assert "1 que fallaron" in texto          # tambien frente a la forma cerrada
    mb = _mb_horas(6, 6) + [_falla("M-B", "costo alternativa", "zz", caso="E4")]
    texto = MB.veredicto(mb)
    assert "7 horas" in texto and "1 con todas sus corridas FALLIDAS" in texto
    me = _me("h", [([1.0, 1.0], [700.0, 710.0])] * 3)
    me += [_falla("M-E", f"mu {mu:g}", "rota") for mu in ME.MUS]
    assert "1 FALLARON en todos sus mu" in ME.veredicto(me)
    mg = [_falla("M-G", MG.BARRERA, "22", caso="CHACON", grupo="chacon")]
    assert "NO LLEGO: fallaron todos sus brazos" in MG.veredicto(mg)


# ═══════════════ re-revision 3 de 4c: M-C por arranque de precios, M-G ═════
def test_rr3_mc_dos_presupuestos_no_son_multiplicidad():
    """Los dos arranques de precios quietos en sitios distintos, con sus dos
    ofertas de acuerdo dentro de cada uno: NO es multiplicidad; sale como
    dependencia del presupuesto (H-90), con la diferencia de la suma y el
    cambio de regimen (el comprador 2 recibe energia con precios medios)."""
    sigma = ([1.0, 0.0], [700.0, 710.0])       # comprador 2 sin energia
    medio = ([0.6, 0.4], [690.0, 695.0])       # «cabe»: los dos reciben
    res = []
    for h in range(5):
        res += _cuatro(f"h{h}", 1.0, sigma, medio)
    texto = MC.veredicto(res)
    assert "5 con el par sigma en el MISMO sitio; 0 en SITIOS DISTINTOS" in texto
    assert "precios sigma: 5 con el par en el MISMO sitio" in texto
    assert "precios medio: 5 con el par en el MISMO sitio" in texto
    assert "DECLARADA por multiplicidad" not in texto
    assert "DEPENDENCIA DEL PRESUPUESTO" in texto
    assert "-25.00 (COP/kWh) de media" in texto
    assert "5 horas CAMBIAN DE REGIMEN" in texto
    # Y los sigma estan en la forma cerrada: la regla es el reposo.
    assert "reposo verificado (n = 5)" in texto
    assert "D53: la regla del paso 5 es el reposo al que llega" in texto
    # La tabla generica no rotula M-C.
    assert "(ver el juicio propio)" in V.resume(res)


def test_rr3_mc_ofertas_distintas_en_un_arranque_si_es_multiplicidad():
    a = ([1.0, 0.0], [700.0, 710.0])
    b = ([0.7, 0.3], [700.0, 710.0])
    res = _cuatro("h", 1.0, a, a, medio_f=b)   # dentro de «medio», discrepan
    texto = MC.veredicto(res)
    assert "1 en SITIOS DISTINTOS" in texto
    assert "VARIOS REPOSOS E0 h (precios medio)" in texto
    assert "D53: la regla del paso 5 se publica como DECLARADA por " \
           "multiplicidad" in texto


def test_rr3_mc_sigma_frente_a_la_forma_cerrada_con_todas_las_horas():
    """El denominador son todas las horas: 5 dentro, 1 que no llega (sus
    sigma cortadas) y 1 que fallo entera dan 5 de 7."""
    a = ([1.0, 0.0], [700.0, 710.0])
    res = []
    for h in range(5):
        res += _cuatro(f"h{h}", 1.0, a, a)
    corta = _cuatro("corta", 1.0, a, a)
    for c in corta[:2]:
        c.update(_arranque("corta", 1.0, *a, cortada=True))
    res += corta
    res += [_falla("M-C", MC.FAMILIA, "rota", grupo="suma_no_cabe")]
    texto = MC.veredicto(res)
    assert "7 horas (el denominador): 5 dentro" in texto
    assert "1 que no llegan a teq 160 y 1 que fallaron" in texto
    assert "regla declarada (71 %, n = 7)" in texto


def _brazo_k1(final, q20=None):
    """El brazo k = 1 de M-G tal como lo escribe la noche: sus cortes acaban
    en teq 40 POR DISEÑO y termino con «ok»."""
    r = _registro("M-G", MG.BARRERA, "CHACON", "22", 1.0, "topados", 1.381,
                  dict(cerrada=_D0), teqs=(0.0, 20.0, 40.0), final=final)
    r["spec"]["cortes"] = list(MG.CORTES[1.0])
    r["cortada"], r["msg"] = False, "ok"
    if q20 is not None:
        r["filas"][1]["q"] = list(q20)
    return r


_REPOSO_22 = dict(p=[833.3333, 833.3333, 833.3333, 1250.0, 1250.0],
                  q=[0.303667, 0.303667, 0.303667, 0.262, 0.208],
                  ppond=975.14, parte=0.758)


def test_rr3_mg_el_brazo_k1_quieto_en_20_y_40_se_lee():
    r = _brazo_k1(_REPOSO_22)
    quieta, motivo = V.quietud(r, MG.tolerancia_quietud("22", MG.BARRERA))
    assert quieta and "entre teq 20 y 40" in motivo
    texto = MG.veredicto([r])
    assert "CUMPLE  precios 833,3 x 3 y 1 250 x 2" in texto
    assert "con el brazo k = 1" in texto and "NO LLEGO" not in texto
    # En M-A, M-C y M-E nada cambia: sus cortes llegan a 160 y se usan 80 y 160.
    assert V.teq_final_del_plan(r) == 40.0
    lento = _lento()
    lento["spec"]["cortes"] = list(MC.CORTES)
    assert V.teq_final_del_plan(lento) == pytest.approx(160.0)
    assert "entre teq 80 y 160" in V.quietud(lento)[1]


def test_rr3_mg_un_reparto_que_deriva_0_01_no_esta_quieto():
    """Con la tolerancia de la tabla (+-1e-3 (kWh)) un reparto que todavia se
    mueve 0,01 (kWh) no esta quieto. Con la floja de M-A (1e-2·E = 0,0138
    (kWh) aqui) si lo habria estado: es el menor de la re-revision 3."""
    deriva = [x + 0.01 for x in _REPOSO_22["q"]]
    r = _registro("M-G", MG.BARRERA, "CHACON", "22", 100.0, "topados", 1.381,
                  dict(cerrada=_D0), final=_REPOSO_22)
    r["filas"][1]["q"] = deriva                   # teq 80
    assert V.quietud(r)[0] is True                # con la floja de M-A
    tol = MG.tolerancia_quietud("22", MG.BARRERA)
    assert tol["magnitudes"] == {"p": 0.5, "q": 1e-3, "parte": 0.005}
    quieta, motivo = V.quietud(r, tol)
    assert not quieta and "EN MOVIMIENTO entre teq 80 y 160" in motivo
    assert "NO LLEGO" in MG.veredicto([r])
    # El brazo k = 1 con la misma deriva entre 20 y 40, tampoco.
    k1 = _brazo_k1(_REPOSO_22, q20=deriva)
    assert not V.quietud(k1, tol)[0]


# ═══════════════ re-revision 4 de 4c: el par sigma y M-G por magnitudes ════
def _sigma_cortada(fecha, E=1.2):
    """La oferta «factible + sigma» cortada por el tope en teq 5, lejos de la
    regla 0,4 x 3, como en la sintetica con techos distintos de la
    re-revision 4."""
    r = _registro("M-C", MC.FAMILIA, "E0", fecha, 100.0, "suma_no_cabe", E,
                  dict(cerrada=_D0), teqs=(0.0, 2.0, 5.0),
                  final=dict(p=[700.0, 705.0, 710.0], q=[0.065, 0.536, 0.600],
                             ppond=700.0, parte=0.4),
                  var=dict(arranque="factible"))
    r["spec"]["nivel"] = "sigma"
    r["spec"]["etq"] = "oferta factible + precios sigma"
    return r


def test_rr4_mc_una_oferta_sigma_cortada_no_verifica_la_hora():
    """Cinco horas con la oferta iguales + sigma dentro y la factible + sigma
    cortada en teq 5: antes salian «reposo verificado (n = 5)» con una sola
    oferta, y «MISMO sitio» por el par medio. Ahora no llegan."""
    regla = ([0.4, 0.4, 0.4], [700.0, 705.0, 710.0])
    res = []
    for h in range(5):
        cuatro = _cuatro(f"h{h}", 1.2, regla, regla)
        cuatro[1] = _sigma_cortada(f"h{h}")
        res += cuatro
    est = MC.contra_la_forma_cerrada([c for c in res if c["spec"]["fecha"]
                                      == "h0"])
    assert est["estado"] == "no llega" and est["una_sola"]
    assert est["una_sola_dentro"]
    assert est["ofertas"]["factible"]["estado"] == "no llega"
    texto = MC.veredicto(res)
    # Parte 2: ninguna hora dentro; las cinco, con una sola oferta.
    assert "5 horas (el denominador): 0 dentro" in texto
    assert "5 que no llegan a teq 160 y 0 que fallaron" in texto
    assert "5 horas con UNA SOLA oferta sigma en teq 160" in texto
    assert "5 de ellas con esa oferta dentro" in texto
    assert "reposo verificado" not in texto
    assert "regla declarada (0 %, n = 5)" in texto
    # Re-revision final (menor 1): ninguna juzgada queda fuera, de modo que
    # no es que la dinamica vaya a otro sitio, sino que no se pudo verificar.
    assert "D53: la regla del paso 5 se publica como DECLARADA: no se pudo " \
           "verificar: 5 horas no llegan y 0 fallan" in texto
    assert "no la alcanza" not in texto
    # Parte 1: el par medio coincide, pero la hora no suma como MISMO sitio.
    assert "0 con el par sigma en el MISMO sitio" in texto
    assert "5 SIN EL PAR SIGMA COMPARADO" in texto
    assert "precios sigma: 0 con el par en el MISMO sitio, 0 en SITIOS " \
           "DISTINTOS y 5 sin el par comparado" in texto
    assert "precios medio: 5 con el par en el MISMO sitio" in texto
    assert "5 horas sin el par sigma comparado tienen el par medio en el " \
           "mismo sitio: NO cuentan como MISMO sitio" in texto
    assert "VARIOS REPOSOS" not in texto
    # Si la oferta en vez de cortarse falla, la hora es «falla».
    rota = _cuatro("r", 1.2, regla, regla)
    rota[1] = _falla("M-C", MC.FAMILIA, "r", grupo="suma_no_cabe")
    rota[1]["spec"].update(nivel="sigma")
    rota[1]["spec"]["var"]["arranque"] = "factible"
    est = MC.contra_la_forma_cerrada(rota)
    assert est["estado"] == "falla" and est["una_sola"]
    texto = MC.veredicto(rota)
    assert "1 horas (el denominador): 0 dentro" in texto
    assert "0 que no llegan a teq 160 y 1 que fallaron" in texto
    # Y si la oferta ni se corrio, tampoco hay par.
    est = MC.contra_la_forma_cerrada([c for i, c in enumerate(rota) if i != 1])
    assert est["estado"] == "no llega"
    assert est["ofertas"]["factible"]["estado"] == "falta"


def test_rr4_mc_las_dos_ofertas_sigma_dentro_verifican_como_hoy():
    regla = ([0.4, 0.4, 0.4], [700.0, 705.0, 710.0])
    res = []
    for h in range(5):
        res += _cuatro(f"h{h}", 1.2, regla, regla)
    est = MC.contra_la_forma_cerrada(res[:4])
    assert est["estado"] == "juzgada" and est["dentro"] and not est["una_sola"]
    texto = MC.veredicto(res)
    assert "5 horas (el denominador): 5 dentro en teq 80 y 160 con LAS DOS " \
           "ofertas sigma" in texto
    assert "0 horas con UNA SOLA oferta sigma" in texto
    assert "reposo verificado (n = 5)" in texto
    assert "5 con el par sigma en el MISMO sitio" in texto
    assert "D53: la regla del paso 5 es el reposo al que llega" in texto


# El reparto que todavia converge como 1/t con c = 0,25: entre teq 80 y 160 se
# mueve 0,25/80 - 0,25/160 = 1,5625e-3 (kWh), y su derivada en teq 160 es
# 0,25/160^2 = 9,8e-6, bajo 1e-3.
_C_LENTO = 0.25


def _q_lento(q_inf, teq):
    """q_inf mas c/teq en el primer comprador y menos en el segundo (la
    energia se conserva)."""
    q = list(q_inf)
    q[0] += _C_LENTO / teq
    q[1] -= _C_LENTO / teq
    return q


def _con_reparto_lento(r, q_inf):
    for f in r["filas"][1:]:
        f["q"] = _q_lento(q_inf, f["teq"])
        f["dq_dt"] = _C_LENTO / f["teq"] ** 2
    return r


def test_rr4_mg_brazo_de_precio_en_el_piso_con_reparto_lento_se_lee_b():
    q_inf = [0.2762] * 5
    r = _registro("M-G", MG.PRECIO, "CHACON", "22", 100.0, "topados", 1.381,
                  dict(cerrada=_D0),
                  final=dict(p=[114.0] * 5, q=q_inf, ppond=114.0, parte=0.0))
    _con_reparto_lento(r, q_inf)
    f80, f160 = r["filas"][1], r["filas"][2]
    assert max(abs(a - b) for a, b in zip(f80["q"], f160["q"])) \
        == pytest.approx(1.5625e-3)
    assert f160["dq_dt"] < 1e-3
    tol = MG.tolerancia_quietud("22", MG.PRECIO)
    # Re-revision final (menor 2): (b) lee tambien cada precio, con +-1.
    assert tol["magnitudes"] == {"ppond": 1.0, "parte": 0.002, "p": 1.0}
    quieta, motivo = V.quietud(r, tol)
    assert quieta and "entre teq 80 y 160" in motivo
    # Con la tolerancia de la ronda 4 (+-1e-3 (kWh) en el reparto) no lo estaba.
    assert not V.quietud(r, dict(tol_q_abs=1e-3, tol_p=1.0))[0]
    texto = MG.veredicto([r])
    assert "=> se cumple la lectura (b)" in texto and "NO LLEGO" not in texto
    # Pero si el nivel ponderado todavia se mueve mas de 1 (COP/kWh), no.
    r["filas"][1]["ppond"] = 116.0
    quieta, motivo = V.quietud(r, tol)
    assert not quieta and "EN MOVIMIENTO entre teq 80 y 160" in motivo
    assert "sin lectura: el brazo de precio no llego" in MG.veredicto([r])


def test_t8_resumen_en_vivo_con_arreglos_de_numpy():
    """T8, 2026-11-05: el resumen en vivo de `corre_mediciones.py` recibe las
    filas de `trabajo()` con `p` y `q` como arreglos de numpy, no como listas
    del JSON; `_desplazamiento` hacia float(arreglo) y salia con TypeError
    tras 11,5 h. Con `_a_lista` el juicio es el mismo con arreglos y listas."""
    q_inf = [0.2762] * 5
    r = _registro("M-G", MG.PRECIO, "CHACON", "22", 100.0, "topados", 1.381,
                  dict(cerrada=_D0),
                  final=dict(p=[114.0] * 5, q=q_inf, ppond=114.0, parte=0.0))
    _con_reparto_lento(r, q_inf)
    tol = MG.tolerancia_quietud("22", MG.PRECIO)
    con_listas = V.quietud(r, tol)
    for f in r["filas"]:
        f["p"], f["q"] = np.asarray(f["p"]), np.asarray(f["q"])
        f["parte"] = np.float64(f["parte"])
    assert V.quietud(r, tol) == con_listas
    assert V._a_lista(np.array([[1.0, 2.0], [3.0, float("nan")]]))[:3] \
        == [1.0, 2.0, 3.0]
    assert V._a_lista(np.float64(2.5)) == [2.5]
    # Falla en voz alta con lo que no es numero.
    with pytest.raises((TypeError, ValueError)):
        V._a_lista(["no es numero"])


def test_rr4_mg_brazo_de_barrera_con_el_mismo_reparto_lento_no_esta_quieto():
    r = _registro("M-G", MG.BARRERA, "CHACON", "22", 100.0, "topados", 1.381,
                  dict(cerrada=_D0), final=_REPOSO_22)
    _con_reparto_lento(r, _REPOSO_22["q"])
    tol = MG.tolerancia_quietud("22", MG.BARRERA)
    quieta, motivo = V.quietud(r, tol)
    assert not quieta and "EN MOVIMIENTO entre teq 80 y 160" in motivo
    assert "|dq| = 1.56e-03 (kWh)" in motivo
    texto = MG.veredicto([r])
    assert "NO LLEGO" in texto and "CUMPLE" not in texto
    # Sin tolerancia por magnitudes (M-A, M-C, M-E) todo sigue como antes.
    assert V.quietud(r, dict(tol_q_abs=1e-3, tol_p=0.5))[0] is False
    assert V.quietud(r, dict(tol_q_abs=2e-3, tol_p=0.5))[0] is True


def test_rrf_mg_b_exige_todos_los_precios_en_el_piso():
    """Re-revision final de 4c (menor 2): el nivel y la parte van ponderados por
    energia. Un comprador quieto en 300 (COP/kWh) que recibe 0,001 (kWh) deja
    el nivel en 114,135 y la parte en 1,2e-4, dentro de sus tolerancias; la
    fila de cada precio impide que eso se lea como «todos en el piso»."""
    r = _registro("M-G", MG.PRECIO, "CHACON", "22", 100.0, "topados", 1.381,
                  dict(cerrada=_D0),
                  final=dict(p=[300.0] + [114.0] * 4, q=[0.2762] * 5,
                             ppond=114.135, parte=1.2e-4))
    juicio = MG.juzga_fila(r["filas"][-1], MG.ESPERADO[("22", MG.PRECIO)])
    por_texto = {j["texto"]: j["cumple"] for j in juicio}
    assert por_texto["(b) todos en el piso: nivel 114"]
    assert por_texto["(b) todos en el piso: parte 0"]
    assert not por_texto["(b) todos en el piso: cada precio en 114"]
    assert "lectura (b)" not in MG.lectura(juicio)


# ═══════════════ tarea 4d: el pool que pierde un trabajador ═══════════════
# La noche del 2026-09-18, M-A, M-B y M-C murieron con `BrokenProcessPool`
# (un trabajador «terminated abruptly», probable falta de memoria) y la
# medicion entera salio con 1. Estas pruebas abren pools de verdad, de un
# proceso, con un trabajador falso que muere con os._exit(1).
import json as _json                                      # noqa: E402
from concurrent.futures import Future as _Future          # noqa: E402
from concurrent.futures.process import BrokenProcessPool  # noqa: E402

import _trabajador_falso_consenso as TF                   # noqa: E402


def _main_falso(tmp_path, monkeypatch, plan, procesos=1):
    """`corre_mediciones.main` con la medicion y el trabajador falsos."""
    monkeypatch.setattr(TF, "PLAN", plan)
    monkeypatch.setattr(CM, "trabajo", TF.trabaja)
    salida = tmp_path / "m_x.json"
    codigo = CM.main(["--medicion", "_trabajador_falso_consenso",
                      "--salida", str(salida), "--procesos", str(procesos),
                      "--horas", str(tmp_path), "--memoria-por-proceso", "0"])
    return codigo, _json.loads(salida.read_text(encoding="utf-8"))


def test_4d_una_victima_de_rebote_se_rehace_y_termina_bien(tmp_path,
                                                         monkeypatch, capsys):
    """La corrida 0 mata el pool la primera vez y a la segunda no (decision
    del controlador: reencolar una vez). Las que estaban en vuelo vuelven a la
    cola, se rehacen y la medicion termina bien, sin ninguna FALLA."""
    marca = tmp_path / "marca_0"
    codigo, registros = _main_falso(
        tmp_path, monkeypatch,
        TF.plan(mueren=set(), n=6, una_vez={0: str(marca)}))
    salida = capsys.readouterr().out
    assert marca.exists()                     # la primera vez murio
    assert codigo == 0
    assert sorted(r["plan_indice"] for r in registros) == list(range(6))
    assert not any(V.es_falla(r) for r in registros)
    assert "EL POOL MURIO (1 de 3" in salida
    assert "=== REENCOLADA [0/6]" in salida
    assert "el pool murio 1 veces" in salida
    assert "anotadas como FALLA" not in salida


def test_4d_la_que_mata_siempre_falla_a_la_segunda_sin_llegar_a_tres(
        tmp_path, monkeypatch, capsys):
    """La corrida 0 mata el pool siempre: se reencola una vez, en la segunda
    muerte queda como FALLA y no se reencola mas. Las victimas de rebote se
    rehacen, y la medicion termina (con 0) sin llegar a la tercera muerte."""
    codigo, registros = _main_falso(tmp_path, monkeypatch,
                                    TF.plan(mueren={0}, n=6))
    salida = capsys.readouterr().out
    assert codigo == 0
    assert sorted(r["plan_indice"] for r in registros) == list(range(6))
    por_indice = {r["plan_indice"]: r for r in registros}
    muerta = por_indice[0]
    assert V.es_falla(muerta) and V.es_muerto(muerta)
    assert CM.CAUSA_MUERTE in muerta["msg"]
    assert "en vuelo en dos muertes del pool" in muerta["msg"]
    assert muerta["trabajador_muerto"] == 2
    assert muerta["muertes_en_vuelo"] == 2
    # Las demas, tambien las victimas de rebote, corrieron.
    assert all(por_indice[i]["msg"] == "sin mercado" for i in range(1, 6))
    assert "EL POOL MURIO (2 de 3" in salida
    assert "EL POOL MURIO (3 de 3" not in salida
    assert "1 corridas anotadas como FALLA porque murio su trabajador" in salida
    assert "MEDICION INCOMPLETA" not in salida


def test_4d_tres_que_matan_el_pool_paran_la_medicion_con_1(tmp_path,
                                                          monkeypatch, capsys):
    """Tres corridas distintas que matan el pool: a la tercera muerte se para
    en voz alta, con 1, con el JSON escrito y la orden de retomar."""
    codigo, registros = _main_falso(tmp_path, monkeypatch,
                                    TF.plan(mueren={0, 2, 4}, n=8))
    salida = capsys.readouterr().out
    assert codigo == 1
    por_indice = {r["plan_indice"]: r for r in registros}
    # La 0 cae en dos muertes y la 2 en la segunda y la tercera: FALLA las dos.
    assert V.es_muerto(por_indice[0]) and V.es_muerto(por_indice[2])
    # Las victimas de la primera muerte que no volvieron a caer, corrieron.
    assert por_indice[1]["msg"] == "sin mercado"
    assert por_indice[3]["msg"] == "sin mercado"
    assert 7 not in por_indice                # no llego a someterse
    assert "EL POOL MURIO 3 VECES EN ESTA MEDICION" in salida
    assert "DETENIDA: el pool murio 3 veces" in salida
    assert "RETOMA con:  --desde " in salida
    # M3 de la revision de 4d: la parada dice que indices faltan.
    assert "corridas sin hacer: indices " in salida
    assert "FALTAN los indices: " in salida
    faltan = sorted(set(range(8)) - set(por_indice))
    assert f"FALTAN los indices: {CM.tramos(faltan)}" in salida


def test_4d_m1_solo_son_sospechosas_las_que_podian_correr(tmp_path):
    """M1 de la revision de 4d: con 2 procesos la ventana es de 4, y el pool
    alimenta a sus trabajadores en FIFO: tras una muerte solo las 3 primeras en
    vuelo (n_proc + 1) podian estar corriendo. Esas son sospechosas y vuelven
    una vez; la cuarta estaba en espera y vuelve sin contarle nada."""
    marca = tmp_path / "marca_0"
    plan = list(enumerate(TF.plan(mueren=set(), n=6, duerme=0.5,
                                  una_vez={0: str(marca)})))
    r = CM.corre_plan(plan, 6, 2, tmp_path / "x.json", trabajo_fn=TF.trabaja,
                      por_proceso_gb=0, muestreo_s=0.2)
    assert r["muertes"] == 1 and not r["detenida"]
    assert r["sospechosas"] == [[0, 1, 2]]
    assert r["reencoladas"] == [0, 1, 2]
    assert r["devueltas"] == [3]
    assert r["perdidas"] == []
    assert sorted(x["plan_indice"] for x in r["resultados"]) == list(range(6))
    assert not any(V.es_falla(x) for x in r["resultados"])


def test_4d_tramos_de_indices():
    assert CM.tramos([3, 4, 5, 9, 12, 13]) == "3-5, 9, 12-13"
    assert CM.tramos([7]) == "7"
    assert CM.tramos([]) == "ninguno"


def test_4d_m3_me_se_queda_con_la_corrida_quieta_de_cada_mu():
    """M3 de la revision de 4d: si un mu tiene varias corridas (una rehecha,
    o una hora en dos grupos), `entre_mus` se queda con la quieta; si no la
    hay, con la primera que no sea FALLA; solo si no hay otra, con la FALLA.
    Antes se quedaba con la primera, aunque fuera una FALLA."""
    igual = ([1.0, 1.0], [700.0, 710.0])
    otro = ([1.9, 0.1], [700.0, 710.0])
    quietas = _me("h", [igual] * 3)
    lenta_mu1 = _me("h", [otro] * 3, quietos=(False,) * 3)[1]
    falla_mu1 = _falla("M-E", "mu 1", "h")
    falla_mu1["spec"]["var"]["mu_ent"] = 1.0
    r = ME.entre_mus([falla_mu1, lenta_mu1] + quietas)
    assert r["llegaron"] == [0.3, 1.0, 3.0] and r["coinciden"]
    # Sin la quieta de mu 1, la que queda no llego (la lenta, no la FALLA).
    r = ME.entre_mus([falla_mu1, lenta_mu1, quietas[0], quietas[2]])
    assert r["llegaron"] == [0.3, 3.0] and r["no_llegaron"] == [1.0]
    # Con solo la FALLA, tampoco.
    r = ME.entre_mus([falla_mu1, quietas[0], quietas[2]])
    assert r["no_llegaron"] == [1.0]


class _PoolFalso:
    """Un pool sin procesos: su primer `submit` falla como el de un pool roto
    (si se le pide), y los demas devuelven futuros ya resueltos."""

    abiertos = []

    def __init__(self, n, roto_al_empezar):
        self.n, self.roto = n, roto_al_empezar
        _PoolFalso.abiertos.append(self)

    def submit(self, fn, sp):
        if self.roto:
            raise BrokenProcessPool("prueba: el pool ya estaba roto")
        fu = _Future()
        fu.set_result(fn(sp))
        return fu

    def shutdown(self, wait=True, cancel_futures=False):
        pass


def _registro_falso(sp):
    return dict(spec=sp, msg="sin mercado", filas=[], avisos=[], cerrada={},
                veredicto={}, seg=0.0)


def test_4d_el_submit_roto_vuelve_a_la_cola(tmp_path):
    """Si el pool se rompe en el `submit` (asi murio la noche), la corrida que
    no llego a someterse no se pierde ni se anota: corre en el pool nuevo."""
    _PoolFalso.abiertos = []

    def fabrica(n):
        return _PoolFalso(n, roto_al_empezar=not _PoolFalso.abiertos)

    plan = list(enumerate(TF.plan(mueren=set(), n=3)))
    r = CM.corre_plan(plan, 3, 2, tmp_path / "x.json",
                      trabajo_fn=_registro_falso, fabrica=fabrica,
                      por_proceso_gb=0, muestreo_s=0.1)
    assert r["muertes"] == 1 and r["perdidas"] == [] and not r["detenida"]
    assert len(_PoolFalso.abiertos) == 2
    assert sorted(x["plan_indice"] for x in r["resultados"]) == [0, 1, 2]
    assert not any(V.es_falla(x) for x in r["resultados"])


def _meminfo(tmp_path, disponible_gb, total_gb=31.0):
    f = tmp_path / "meminfo"
    f.write_text(f"MemTotal:       {int(total_gb * 2**20)} kB\n"
                 f"MemFree:          123456 kB\n"
                 f"MemAvailable:   {int(disponible_gb * 2**20)} kB\n"
                 f"SwapTotal:       2097148 kB\n"
                 f"SwapFree:              0 kB\n", encoding="ascii")
    return f


@pytest.mark.parametrize("disponible,pedidos,esperados,reduce", [
    (40.0, 16, 16, False),       # sobra: se quedan los pedidos
    (24.0, 16, 16, False),       # justo 1,5 GB por proceso
    (6.0, 16, 4, True),          # 6 GB / 16 = 0,375: caben 4
    (1.0, 16, 1, True),          # ni uno cabe: se corre con 1, con aviso
])
def test_4d_los_procesos_se_reducen_a_los_que_caben(tmp_path, disponible,
                                                    pedidos, esperados,
                                                    reduce):
    ruta = _meminfo(tmp_path, disponible)
    # Sin cgroup (tarea 4f): la prueba no depende de donde corra.
    n, texto = CM.procesos_por_memoria(pedidos, 1.5, ruta, entorno={},
                                       proc_cgroup=tmp_path / "no_esta")
    assert n == esperados
    assert ("SE REDUCEN A" in texto) is reduce
    assert "MemAvailable" in texto
    assert ("Ni uno cabe" in texto) is (disponible < 1.5)


def test_4d_sin_meminfo_o_sin_tope_no_se_reduce(tmp_path):
    n, texto = CM.procesos_por_memoria(16, 1.5, tmp_path / "no_esta",
                                       entorno={},
                                       proc_cgroup=tmp_path / "no_esta")
    assert n == 16 and "no se puede leer MemAvailable" in texto
    assert "sin tope de cgroup" in texto
    n, texto = CM.procesos_por_memoria(16, 0, _meminfo(tmp_path, 1.0))
    assert n == 16 and "sin tope" in texto


def test_4d_el_pool_se_abre_con_los_que_caben(tmp_path, capsys):
    """El tope de memoria manda sobre los procesos pedidos al abrir el pool."""
    _PoolFalso.abiertos = []

    def fabrica(n):
        return _PoolFalso(n, roto_al_empezar=False)

    plan = list(enumerate(TF.plan(mueren=set(), n=2)))
    CM.corre_plan(plan, 2, 16, tmp_path / "x.json",
                  trabajo_fn=_registro_falso, fabrica=fabrica,
                  por_proceso_gb=1.5, meminfo=_meminfo(tmp_path, 6.0),
                  muestreo_s=0.1)
    assert [p.n for p in _PoolFalso.abiertos] == [4]
    assert "SE REDUCEN A 4 PROCESOS" in capsys.readouterr().out


def test_4d_la_muerte_informa_memoria_y_rss(tmp_path):
    """En cada muerte: MemAvailable, la swap y el RSS de los trabajadores del
    ultimo muestreo, leidos de /proc (aqui, uno falso)."""
    for pid, kb in ((101, 900 * 1024), (102, 700 * 1024)):
        (tmp_path / str(pid)).mkdir()
        (tmp_path / str(pid) / "status").write_text(
            f"Name:\tpython\nVmRSS:\t  {kb} kB\n", encoding="ascii")

    class _ConProcesos:
        _processes = {101: None, 102: None, 103: None}   # 103 ya no esta

    rss = CM.rss_trabajadores(_ConProcesos(), proc=tmp_path)
    assert rss == {101: 900 * 1024, 102: 700 * 1024}
    texto = CM.informe_muerte(2, rss, None, _meminfo(tmp_path, 0.8))
    assert "EL POOL MURIO (2 de 3" in texto
    assert "MemAvailable 0.8 GB de 31.0" in texto
    assert "swap libre 0.0 GB de 2.0" in texto
    assert "101: 900 MB" in texto and "suma 1600 MB" in texto
    assert "no se pudo leer" in CM.informe_muerte(1, {}, None,
                                                  tmp_path / "no_esta")


def test_4d_el_veredicto_dice_cuantas_fallidas_son_de_la_maquina():
    """Las FALLA por trabajador muerto siguen en el denominador (N2 y m-b);
    la tabla y los juicios propios dicen cuantas son (decision del
    controlador sobre 4d)."""
    muerta = _falla("M-A", "V3a acelerada", "m0")
    muerta["msg"] = f"FALLA BrokenProcessPool: {CM.CAUSA_MUERTE}"
    muerta["trabajador_muerto"] = 2
    otra = _falla("M-A", "V3a acelerada", "f0")
    assert V.es_muerto(muerta) and not V.es_muerto(otra)
    bien = dict(dq=1e-5, dp=0.01, dP=1e-5, dsj=1e-5)
    res = [_registro("M-A", "V3a acelerada", "E0", f"b{h}", 100.0,
                     "interiores", 1.0, dict(cerrada=bien), grupo="interiores")
           for h in range(3)] + [muerta, otra]
    horas = {"E0": {"interiores": [dict(fecha=f, regimen="interiores")
                                   for f in ("m0", "f0")]}}
    texto = V.tabla(res, horas=horas)
    fila = next(l for l in texto.splitlines() if "V3a acelerada" in l)
    # horas 5, juzg 3, nolleg 0, falla 2, muerto 1: siguen en el denominador.
    assert fila.split()[4:9] == ["5", "3", "0", "2", "1"]
    assert "regla declarada (60 %, n = 5)" in fila
    assert "muerto = de las falla" in texto
    # Los juicios propios: M-C, M-B, M-E y M-G.
    a = ([1.0, 1.0], [700.0, 710.0])
    mc = _cuatro("A", 2.0, a, a)
    rota = [dict(_falla("M-C", MC.FAMILIA, "Z", grupo="suma_no_cabe"),
                 msg=f"FALLA BrokenProcessPool: {CM.CAUSA_MUERTE}",
                 trabajador_muerto=1) for _ in range(4)]
    for c, (oferta, nivel) in zip(rota, MC.ARRANQUES):
        c["spec"].update(nivel=nivel)
        c["spec"]["var"]["arranque"] = oferta
    texto = MC.veredicto(mc + rota)
    assert ("1 FALLARON en todas sus corridas (1 por trabajador muerto: "
            "fallo de la maquina)") in texto
    assert "1 que fallaron (1 por trabajador muerto" in texto
    mb = _mb_horas(6, 6) + [dict(_falla("M-B", "costo alternativa", "zz",
                                        caso="E4"),
                                 trabajador_muerto=1)]
    assert ("1 con todas sus corridas FALLIDAS (1 por trabajador muerto"
            in MB.veredicto(mb))
    me = _me("h", [([1.0, 1.0], [700.0, 710.0])] * 3)
    me += [dict(_falla("M-E", f"mu {mu:g}", "rota"), trabajador_muerto=1)
           for mu in ME.MUS]
    assert ("1 FALLARON en todos sus mu (1 por trabajador muerto"
            in ME.veredicto(me))
    mg = [dict(_falla("M-G", MG.BARRERA, "22", caso="CHACON", grupo="chacon"),
               msg=f"FALLA BrokenProcessPool: {CM.CAUSA_MUERTE}",
               trabajador_muerto=1)]
    texto = MG.veredicto(mg)
    assert "fallo de la maquina, no del modelo" in texto
    assert ("NO LLEGO: fallaron todos sus brazos (por trabajador muerto"
            in texto)


# ═══════════════ tarea 4f: integrar sin acumular los pasos ════════════════
# El relanzamiento del 2026-09-18 (ec6ac35) llevo cada trabajador a ~3,3 GB:
# `integra_tramos` llamaba a `solve_ivp` sin `t_eval`, que guarda cada paso
# aceptado, y solo se usaba el ultimo. Ahora avanza el resolvedor con step().
import time as _time                                  # noqa: E402
import tracemalloc as _tracemalloc                    # noqa: E402


def _integra_tramos_con_solve_ivp(rhs, X0, cortes, tope_s=300.0,
                                  method="LSODA"):
    """La version de `arnes.integra_tramos` de ec6ac35, copiada tal cual:
    la referencia contra la que la nueva tiene que dar lo mismo al bit."""
    t_ini = _time.perf_counter()
    nf = [0]

    def f(t, Y):
        nf[0] += 1
        if nf[0] % 2000 == 0 and _time.perf_counter() - t_ini > tope_s:
            raise A._Tope()
        return rhs(t, Y)
    X = np.array(X0, float)
    out = [(cortes[0], X.copy(), 0, 0.0)]
    msg = "ok"
    for ta, tb in zip(cortes[:-1], cortes[1:]):
        try:
            sol = A._solve_ivp_real(f, (ta, tb), X, method=method, rtol=1e-6,
                                    atol=1e-6)
        except A._Tope:
            msg = f"tope {tope_s:.0f} s en [{ta}; {tb}]"
            break
        except Exception as exc:                       # noqa: BLE001
            msg = f"excepcion {type(exc).__name__}: {exc} en [{ta}; {tb}]"
            break
        if not sol.success:
            msg = f"sin exito en [{ta}; {tb}]: {sol.message}"
            break
        if not np.all(np.isfinite(sol.y[:, -1])):
            msg = f"no finito en [{ta}; {tb}]"
            break
        X = sol.y[:, -1].copy()
        out.append((tb, X.copy(), nf[0], _time.perf_counter() - t_ini))
    return out, msg


def _iguales_al_bit(viejo, nuevo):
    (ov, mv), (on, mn) = viejo, nuevo
    assert mv == mn
    assert len(ov) == len(on)
    for a, b in zip(ov, on):
        assert a[0] == b[0]                       # el corte
        assert np.array_equal(a[1], b[1])         # el estado, al bit
        assert a[2] == b[2]                       # las evaluaciones


_CONFIG_AUTORA = dict(mu_ent=1.0, k_lento=100.0, comp="matlab",
                      arranque="iguales")


@pytest.mark.parametrize("caso,fecha,var,cortes", [
    ("CHACON", "22", _CONFIG_AUTORA, [0, 0.0005, 0.001, 0.002]),
    ("CHACON", "22", dict(k_lento=1000.0), [0, 0.0002, 0.0005]),
    ("SINTETICA", "-", dict(mu_ent=1.0, k_lento=100.0), [0, 0.0001, 0.0003]),
])
def test_4f_integra_tramos_al_bit_con_solve_ivp(caso, fecha, var, cortes):
    """El estado de cada corte y las evaluaciones, iguales al bit que con
    `solve_ivp`, sobre el caso publicado y la hora sintetica (sin datos
    reales). Es el mismo bucle que `solve_ivp` hace por dentro."""
    e = A.hora_de(caso, fecha)
    rhs, X0, _ix = A.construye(e, **var)
    viejo = _integra_tramos_con_solve_ivp(rhs, X0, cortes, tope_s=1e9)
    nuevo = A.integra_tramos(rhs, X0, cortes, tope_s=1e9)
    assert nuevo[1] == "ok"
    _iguales_al_bit(viejo, nuevo)


def test_4f_integra_tramos_al_bit_tambien_cuando_falla():
    """El resolvedor que falla (RK45 ante una explosion) y la excepcion del
    lado derecho dan el mismo mensaje y el mismo estado hasta ahi."""
    def explota(t, y):
        return y ** 2

    def rompe(t, y):
        if t > 0.7:
            raise ValueError("prueba")
        return -y
    X0 = np.array([1.0, 0.5])
    for rhs, method in ((explota, "RK45"), (rompe, "LSODA")):
        viejo = _integra_tramos_con_solve_ivp(rhs, X0, [0, 0.5, 2.0],
                                              tope_s=1e9, method=method)
        nuevo = A.integra_tramos(rhs, X0, [0, 0.5, 2.0], tope_s=1e9,
                                 method=method)
        _iguales_al_bit(viejo, nuevo)
    assert nuevo[1] == "excepcion ValueError: prueba en [0.5; 2.0]"
    assert viejo[1].startswith("excepcion")


def test_4f_integra_tramos_no_acumula_los_pasos():
    """Con `solve_ivp` la memoria crece con los pasos aceptados (unos 680 B
    cada uno, con el apilado del final); con `step()`, no. En un tramo de la
    hora de las 22 con unos cientos de pasos la diferencia ya es de un orden de
    magnitud; en los tramos rigidos de la noche eran millones."""
    e = A.hora_de("CHACON", "22")
    rhs, X0, _ix = A.construye(e, **_CONFIG_AUTORA)
    picos = []
    for fn in (_integra_tramos_con_solve_ivp, A.integra_tramos):
        _tracemalloc.start()
        fn(rhs, X0, [0, 0.002], tope_s=1e9)
        picos.append(_tracemalloc.get_traced_memory()[1])
        _tracemalloc.stop()
    viejo, nuevo = picos
    assert nuevo * 10 < viejo, picos


# ── tarea 4f: los procesos, tambien por el tope del cgroup ─────────────────
@pytest.mark.parametrize("texto,esperado", [
    ("16G", 16 * 2**30), ("16384M", 16 * 2**30), ("17179869184", 16 * 2**30),
    ("16GiB", 16 * 2**30), ("1.5G", int(1.5 * 2**30)), ("max", None),
    ("infinity", None), ("9223372036854771712", None), ("nada", None),
    ("", None),
])
def test_4f_bytes_de_lee_los_tamanos_de_systemd(texto, esperado):
    assert CM.bytes_de(texto) == esperado


def test_4f_bytes_de_con_porcentaje_usa_la_memoria_total():
    assert CM.bytes_de("50%", total_kb=32 * 2**20) == 16 * 2**30
    assert CM.bytes_de("50%") is None


def _cgroup_v2(tmp_path, tope_scope="17179869184", tope_padre="max"):
    """Un /proc/self/cgroup y un /sys/fs/cgroup falsos, de cgroup v2, con el
    scope de systemd-run dentro de su slice de usuario."""
    rel = "user.slice/user-1000.slice/user@1000.service/app.slice/run-r1.scope"
    tmp_path.mkdir(parents=True, exist_ok=True)
    proc = tmp_path / "cgroup"
    proc.write_text(f"0::/{rel}\n", encoding="ascii")
    raiz = tmp_path / "sys_fs_cgroup"
    scope = raiz / rel
    scope.mkdir(parents=True)
    (scope / "memory.max").write_text(tope_scope + "\n", encoding="ascii")
    (scope.parent / "memory.max").write_text(tope_padre + "\n",
                                             encoding="ascii")
    return proc, raiz


def test_4f_el_tope_del_cgroup_se_lee_de_memory_max(tmp_path):
    proc, raiz = _cgroup_v2(tmp_path)
    tope, fuente = CM.tope_cgroup({}, proc, raiz, tmp_path / "no_esta")
    assert tope == 16 * 2**30 and "memory.max" in fuente
    # Manda el menor: un ancestro mas estrecho, o MEMORIA_TESIS.
    proc, raiz = _cgroup_v2(tmp_path / "b", tope_padre="8G")
    assert CM.tope_cgroup({}, proc, raiz, tmp_path / "x")[0] == 8 * 2**30
    proc, raiz = _cgroup_v2(tmp_path / "c")
    tope, fuente = CM.tope_cgroup({"MEMORIA_TESIS": "12G"}, proc, raiz,
                                  tmp_path / "x")
    assert tope == 12 * 2**30 and fuente == "MEMORIA_TESIS=12G"
    # Sin nada: sin tope.
    tope, fuente = CM.tope_cgroup({}, tmp_path / "no_esta", raiz,
                                  tmp_path / "x")
    assert tope is None and "sin tope de cgroup" in fuente


def test_4f_el_tope_del_cgroup_v1(tmp_path):
    proc = tmp_path / "cgroup"
    proc.write_text("7:cpu,cpuacct:/tesis\n5:memory:/tesis\n",
                    encoding="ascii")
    d = tmp_path / "raiz" / "memory" / "tesis"
    d.mkdir(parents=True)
    (d / "memory.limit_in_bytes").write_text(str(8 * 2**30), encoding="ascii")
    (d.parent / "memory.limit_in_bytes").write_text("9223372036854771712",
                                                    encoding="ascii")
    tope, fuente = CM.tope_cgroup({}, proc, tmp_path / "raiz", tmp_path / "x")
    assert tope == 8 * 2**30 and "memory.limit_in_bytes" in fuente


def test_4f_con_16g_y_1_5_gb_salen_10_procesos(tmp_path):
    """El ejemplo del encargo: MEMORIA_TESIS=16G y 1,5 GB por proceso dan 10,
    aunque MemAvailable diera para 16; y el registro lo dice."""
    n, texto = CM.procesos_por_memoria(
        16, 1.5, _meminfo(tmp_path, 40.0), entorno={"MEMORIA_TESIS": "16G"},
        proc_cgroup=tmp_path / "no_esta")
    assert n == 10
    assert "el tope del cgroup es 16.0 GB (MEMORIA_TESIS=16G" in texto
    # Menor de la revision de 4f: pedido pero sin cgroup que lo aplique, se dice.
    assert "ningun memory.max del cgroup lo aplica" in texto
    assert "SE REDUCEN A 10 PROCESOS" in texto
    # Leido del memory.max del scope, lo mismo.
    proc, raiz = _cgroup_v2(tmp_path)
    n, texto = CM.procesos_por_memoria(16, 1.5, _meminfo(tmp_path, 40.0),
                                       entorno={}, proc_cgroup=proc,
                                       raiz_cgroup=raiz)
    assert n == 10 and "memory.max de" in texto
    # Si MemAvailable es aun menor, manda MemAvailable.
    n, _t = CM.procesos_por_memoria(16, 1.5, _meminfo(tmp_path, 6.0),
                                    entorno={"MEMORIA_TESIS": "16G"},
                                    proc_cgroup=tmp_path / "no_esta")
    assert n == 4
    # Y con los pedidos por debajo del tope, se quedan los pedidos.
    n, texto = CM.procesos_por_memoria(8, 1.5, _meminfo(tmp_path, 40.0),
                                       entorno={"MEMORIA_TESIS": "16G"},
                                       proc_cgroup=tmp_path / "no_esta")
    assert n == 8 and "caben 10 procesos de 1.5 GB, se usan 8" in texto


def test_4f_con_empate_manda_el_memory_max_que_el_nucleo_aplica(tmp_path):
    """Menor de la revision de 4f: MEMORIA_TESIS=16G y un memory.max de 16 GiB
    empatan; la fuente es el memory.max (lo que se APLICA), sin aviso."""
    proc, raiz = _cgroup_v2(tmp_path)
    tope, fuente = CM.tope_cgroup({"MEMORIA_TESIS": "16G"}, proc, raiz,
                                  tmp_path / "no_esta")
    assert tope == 16 * 2**30
    assert fuente.startswith("memory.max de ")
    assert "AVISO" not in fuente


# ═══════════════ tarea 4e: el censo de horas frágiles y M-D corregido ══════
# Sin datos reales: las horas son los literales de tests/test_reposo_mercado.py
# (copiados al bit de los almacenes) y un almacen sintetico armado con ellos.
import pandas as _pd                                      # noqa: E402
import test_reposo_mercado as TRM                         # noqa: E402
import censo_fragiles as CF                               # noqa: E402
from core.reposo_mercado import resuelve_reposo as _rr    # noqa: E402

_FECHAS_LIT = {12: "2025-04-04 12:00", 853: "2025-05-09 13:00",
               874: "2025-05-10 10:00", 2120: "2025-07-01 08:00"}


def test_4e_la_respuesta_cuantal_con_precios_iguales_es_el_llenado():
    q = CF.respuesta_cuantal(4.0, [1.0, 5.0], [700.0, 700.0])
    assert np.allclose(q, [1.0, 3.0], atol=1e-9)
    # Con precios distintos, reparte con pesos exp(dz/mu).
    q = CF.respuesta_cuantal(2.0, [5.0, 5.0], [700.0, 700.0 + np.log(3.0)])
    assert np.allclose(q, [0.5, 1.5], atol=1e-9)
    # Si la energia cubre todas las capacidades, son las capacidades.
    assert np.allclose(CF.respuesta_cuantal(10.0, [1.0, 2.0], [0.0, 5.0]),
                       [1.0, 2.0])


@pytest.mark.parametrize("hora,fragil", [
    (12, True), (853, False), (874, False), (2120, False), (3804, False),
    (3086, False), (877, False), (58, False), (540, False), (4766, False),
    (226, False), ("E4-133", False)])
def test_4e_el_censo_marca_solo_la_hora_12_de_los_literales(hora, fragil):
    """La hora 12 (excluidos, brecha de 1,59 (COP/kWh)) sale frágil, con el
    29 % de E; las demas horas literales con mercado, no (sec. 1.f de la
    investigacion). El censo anterior las marcaba todas. D71: la fragilidad
    se mide sobre la FORMA CERRADA (`mu_cuantal=0.0`)."""
    s, d, b, techo, piso_j = TRM._entradas(hora)
    r = _rr(s, d, b, techo, piso_j, mu_cuantal=0.0)
    f = CF.fragilidad(r, s, d, piso_j)
    assert f["fragil"] is fragil
    if fragil:
        assert f["dq"] / r.E == pytest.approx(0.289, abs=0.002)
        assert f["lado"] == "compradores"
    else:
        assert max(f["dq"], f["ds"]) < 1e-9 * max(1.0, r.E)


def test_4e_un_empate_exacto_de_techos_no_es_fragil():
    """Techos iguales al bit (los de ASC): la forma cerrada llena por niveles,
    que es la respuesta cuantal con precios iguales. Inocuo."""
    s, d, techo, piso = np.array([6.0]), np.array([5.0, 5.0]), \
        np.array([800.0, 800.0]), np.array([700.0])
    r = _rr(s, d, np.zeros(1), techo, piso, mu_cuantal=0.0)
    assert not CF.fragilidad(r, s, d, piso)["fragil"]
    assert _rr(s, d, np.zeros(1), techo, piso).regimen != "cuantal"


def _almacen_de_literales(horas, estropea=None, mu=0.0):
    """(agentes, flujos, horas) de un almacen sintetico con las horas
    literales dadas, con la forma que escribe `core.almacen`. D71: con
    `mu=0.0` (defecto) es un almacen de ANTES de la rama cuantal, como la
    matriz del 17: la forma cerrada y sin las columnas de D71; con `mu` > 0,
    uno de la rama cuantal, con `regimen_cerrado`, `apartamiento` y
    `mu_cuantal` en la tabla de horas."""
    ag, fl, hs = [], [], []
    for h in horas:
        lit = TRM.HORAS[h]
        s, d, b, techo, piso_j = TRM._entradas(h)
        r = _rr(s, d, b, techo, piso_j, mu_cuantal=mu)
        fecha = _pd.Timestamp(_FECHAS_LIT[h])
        base = dict(cobertura="m1", hora=h, fecha=fecha,
                    mes=fecha.strftime("%Y-%m"))
        for j, nom in enumerate(lit["vendedores"]):
            ag.append(dict(base, agente=nom, papel="vendedor",
                           sobrante=float(s[j]), faltante=0.0,
                           generacion=float(s[j]), techo=float(techo.max()),
                           piso=float(piso_j[j])))
        for i, nom in enumerate(lit["compradores"]):
            ag.append(dict(base, agente=nom, papel="comprador", sobrante=0.0,
                           faltante=float(d[i]), generacion=0.0,
                           techo=float(techo[i]), piso=float(piso_j.min())))
            for j, vn in enumerate(lit["vendedores"]):
                kwh = float(r.P[j, i])
                if estropea == (h, nom):
                    kwh += 0.5
                fl.append(dict(base, vendedor=vn, comprador=nom, kwh=kwh,
                               precio_reposo=float(r.pi_reposo[i])))
        fila = dict(base, resuelta=True, regimen=r.regimen,
                    volumen=float(r.E))
        if mu > 0.0:
            fila.update(regimen_cerrado=r.regimen_cerrado,
                        apartamiento=float(r.apartamiento),
                        mu_cuantal=float(r.mu_cuantal))
        hs.append(fila)
    return _pd.DataFrame(ag), _pd.DataFrame(fl), _pd.DataFrame(hs)


def test_4e_censo_de_un_almacen_sintetico():
    """Horas, energia frágil, su fraccion, el desglose por regimen y por mes,
    y la comprobacion contra lo que guardo el almacen."""
    tablas = _almacen_de_literales([12, 853, 874, 2120])
    c = CF.censo_almacen("sintetico", tablas=tablas)
    E = {h: _rr(*TRM._entradas(h)).E for h in (12, 853, 874, 2120)}
    assert c["horas_con_mercado"] == 4 and c["horas_fragiles"] == 1
    assert c["energia_fragil"] == pytest.approx(E[12])
    assert c["fraccion"] == pytest.approx(E[12] / sum(E.values()))
    assert c["pasa_del_2"] is True
    assert c["por_regimen"]["excluidos"]["fragiles"] == 1
    assert c["por_regimen"]["excluidos"]["horas"] == 2
    assert c["por_mes"]["2025-04"]["fragiles"] == 1
    assert c["por_hora"][12]["fragil"] and not c["por_hora"][853]["fragil"]
    assert c["no_reproduce"] == 0
    # Una hora cuyo reparto guardado no se reproduce no se juzga.
    tablas = _almacen_de_literales([12, 853], estropea=(853, "UCC"))
    c = CF.censo_almacen("sintetico", tablas=tablas)
    assert c["no_reproduce"] == 1 and c["horas_con_mercado"] == 1
    assert "UCC recibe" in c["no_reproduce_ejemplos"][0]["motivo"]


def test_4e_la_hora_del_almacen_tiene_la_forma_del_arnes():
    ag, _fl, _hs = _almacen_de_literales([12])
    e0 = CF.hora_del_almacen(ag, "2025-04-04 12:00")
    s, d, b, techo, piso_j = TRM._entradas(12)
    assert e0["vend"] == TRM.HORAS[12]["vendedores"]
    assert e0["comp"] == TRM.HORAS[12]["compradores"]
    assert np.array_equal(e0["gn"], s) and np.array_equal(e0["dn"], d)
    assert np.array_equal(e0["techo"], techo)
    assert np.array_equal(e0["piso_j"], piso_j)
    assert e0["piso"] == float(piso_j.min())
    # El costo es el de los datos reales por nombre, el del arnes.
    from data.xm_prices import get_b_for_real_data
    nombres = list(ag["agente"])
    b_all = get_b_for_real_data(len(nombres), nombres)
    assert np.allclose(e0["b"], [b_all[nombres.index(v)] for v in e0["vend"]])


def _e0_literal(h):
    """La hora literal con la forma de `arnes.entradas`."""
    lit = TRM.HORAS[h]
    s, d, b, techo, piso_j = TRM._entradas(h)
    J, I = s.size, d.size
    return dict(s=list(range(J)), bb=list(range(J, J + I)),
                vend=list(lit["vendedores"]), comp=list(lit["compradores"]),
                gn=s, dn=d, a=np.zeros(J), b=b, gk=np.zeros(I), techo=techo,
                piso_j=piso_j, piso=float(piso_j.min()), fecha=str(h))


@pytest.mark.parametrize("hora,arranque_grande", [
    (874, True), (3086, True), (4766, True), (853, False)])
def test_4e_md_con_los_filtros_en_su_reposo_el_residuo_desaparece(
        hora, arranque_grande):
    """En el arranque de antes (lambda_filt = beta_filt = 0, y_filt = 1) el
    residuo de la 874 era 86,3 y daba inestables espurios; con los filtros en
    su reposo, el residuo es de 1e-10 y la hora es estable (sec. 2.c)."""
    r = MD.analiza(dict(caso="LIT", fecha=str(hora), nivel="sigma",
                        piso_juego="marginal"), e0=_e0_literal(hora))
    assert (r["residuo_P_arranque"] > 1.0) is arranque_grande
    assert r["residuo_P"] < 1e-8
    assert r["quieta"] and r["estable"] and not r["fragil"]
    assert r["admisibilidad"]["cuantal_rel"] < 1e-9
    assert r["admisibilidad"]["multiplicador_negativo"] == 0.0


def test_4e_md_el_suelo_del_recorte_no_quita_la_quietud():
    """La 2120 (excluidos) tiene compradores sin energia: el recorte de P a
    1e-10 deja un residuo de unos 3e-4 (kWh por unidad de tiempo), que es el
    suelo, no un movimiento. Con E pequeno, sin descontarlo saldria «no
    quieta»."""
    r = MD.analiza(dict(caso="LIT", fecha="2120", nivel="sigma",
                        piso_juego="marginal"), e0=_e0_literal(2120))
    assert r["residuo_P"] == pytest.approx(r["suelo_P"], rel=0.05)
    assert r["suelo_P"] > 1e-4
    assert r["quieta"] and r["estable"] and not r["fragil"]


def test_4e_md_la_hora_12_es_inestable_y_fragil():
    """La unica hora literal fragil es tambien la unica inestable en el
    reposo verdadero: sus cuatro entradas nulas crecen con la regularizacion.
    Es lo esperado: estable salvo en las horas frágiles. D71: es el punto de
    la FORMA CERRADA, que M-D analiza con `cerrada=dict(mu_cuantal=0.0)`; el
    de la rama cuantal, en `test_q_md_el_punto_cuantal_de_la_hora_12`."""
    r = MD.analiza(dict(caso="LIT", fecha="12", nivel="sigma",
                        piso_juego="marginal",
                        cerrada=dict(mu_cuantal=0.0)), e0=_e0_literal(12))
    assert r["fragil"] and not r["estable"] and r["n_inestables"] == 4
    assert r["mayores"][0]["re"] == pytest.approx(6.8, abs=0.3)
    assert r["admisibilidad"]["cuantal_rel"] == pytest.approx(0.289,
                                                               abs=0.002)
    assert r["quieta"]                  # su residuo es el suelo del recorte


def test_4e_md_filtros_de_reposo_admisibles_y_el_bloque_del_costo():
    e = _e0_literal(874)
    r = _rr(e["gn"], e["dn"], e["b"], e["techo"], e["piso_j"])
    cerrada = dict(p=r.pi_reposo, P=r.P, q=r.q, E=r.E, regimen=r.regimen)
    f = MD.filtros_de_reposo(e, cerrada)
    assert np.all(f["lam_filt"] >= 0) and np.all(f["bet_filt"] >= 0)
    assert np.all(f["y_filt"] == 0)
    # gamma anula el bloque del costo: VEL_GPC·gamma·(b·s - p·P) + 1000 = 0.
    re = r.P @ r.pi_reposo
    sj = r.P.sum(axis=1)
    assert np.allclose(A.VEL_GPC * f["gamma"] * (e["b"] * sj - re) + 1000.0,
                       0.0, atol=1e-6)
    # El estado de arranque de antes sigue disponible para comparar.
    X = MD.estado_en_el_reposo(e, cerrada, None, filtros="arranque")
    J = len(e["gn"])
    I = len(e["dn"])
    assert np.all(X[I + 1 + J:I + 1 + 2 * J] == 1.0)       # y_filt = 1
    with pytest.raises(ValueError):
        MD.estado_en_el_reposo(e, cerrada, None, filtros="otro")


# ═══════════════ tarea Q: la rama cuantal del nucleo (D71) ═════════════════
# El diseno: .superpowers/sdd/2026-09-16-reposo/diseno-rama-cuantal.md, sec. 6.


def test_q_el_censo_y_la_rama_dan_la_misma_respuesta_cuantal():
    """Sec. 6.1: la respuesta cuantal del censo, con la forma cerrada, es la
    del nucleo en la hora 12 (misma biseccion; el reparto del resto del
    nucleo es de 1e-11 y se admite 1e-9 relativo). Y el apartamiento del
    nucleo es el del censo."""
    s, d, b, techo, piso_j = TRM._entradas(12)
    cerrado = _rr(s, d, b, techo, piso_j, mu_cuantal=0.0)
    rama = _rr(s, d, b, techo, piso_j)
    f = CF.fragilidad(cerrado, s, d, piso_j)
    assert f["fragil"] and rama.regimen == "cuantal"
    assert np.allclose(f["q_cuantal"], rama.q, rtol=1e-9, atol=0.0)
    assert rama.apartamiento == pytest.approx(f["dq"] / cerrado.E, rel=1e-9)


def test_q_md_el_punto_cuantal_de_la_hora_12():
    """Sec. 6.3: con la rama (el defecto), M-D analiza el reposo cuantal de la
    hora 12: estable, sin inestables, quieto, con el residuo del reparto de
    7,5e-11 (sin el reparto del resto de la biseccion seria 6e-5) y sin
    residuo de admisibilidad. La hora sigue siendo FRAGIL: se decide con la
    forma cerrada."""
    r = MD.analiza(dict(caso="LIT", fecha="12", nivel="sigma",
                        piso_juego="marginal"), e0=_e0_literal(12))
    assert r["regimen"] == "cuantal" and r["regimen_cerrado"] == "excluidos"
    assert r["estable"] and r["n_inestables"] == 0 and r["quieta"]
    assert r["mayor_fuera_de_neutras"] == pytest.approx(-0.615, abs=0.05)
    assert r["residuo_P"] < 1e-8
    adm = r["admisibilidad"]
    assert adm["dispersion_compradores"] == 0.0
    assert adm["multiplicador_negativo"] == 0.0
    assert adm["cuantal_rel"] < 1e-9
    assert r["fragil"] and r["lado_fragil"] == "compradores"
    assert r["apartamiento_cerrado"] == pytest.approx(0.289, abs=0.002)
    assert r["costo_vendedor"] == "lcoe"
    # Y la forma cerrada, la de antes, con su mayor Re fuera de las neutras.
    c = MD.analiza(dict(caso="LIT", fecha="12", nivel="sigma",
                        piso_juego="marginal",
                        cerrada=dict(mu_cuantal=0.0)), e0=_e0_literal(12))
    assert c["mayor_fuera_de_neutras"] == pytest.approx(6.84, abs=0.05)
    assert c["regimen"] == c["regimen_cerrado"] == "excluidos"


def _e0_sintetica(s, d, b, techo, piso_j, fecha="sintetica"):
    s, d, b, techo, piso_j = (np.asarray(x, float)
                              for x in (s, d, b, techo, piso_j))
    J, I = s.size, d.size
    return dict(s=list(range(J)), bb=list(range(J, J + I)),
                vend=[f"V{j}" for j in range(J)],
                comp=[f"C{i}" for i in range(I)], gn=s, dn=d, a=np.zeros(J),
                b=b, gk=np.zeros(I), techo=techo, piso_j=piso_j,
                piso=float(piso_j.min()), fecha=fecha)


_TA, _TC, _PA, _BB = 734.30, 794.62, 734.30 - 38.62, 241.07


@pytest.mark.parametrize("caso, cerrado, cuantal", [
    # k = 3 excluidos: cerrado 3 inestables en +4,30; cuantal estable
    # (-0,797), residuo 5e-10.
    (([5.0], [8.0, 9.0, 7.0, 6.0], [_BB], [_TA, _TA, _TA, _TC], [_PA]),
     dict(estable=False, n=3, re=4.30, quieta=True),
     dict(re=-0.797, residuo=1e-9)),
    # topados fragil (Cesmag con 0,86·E): el cerrado NO esta quieto (|dP| =
    # 0,66 y un multiplicador que tendria que ser negativo, 0,92).
    (([6.0], [8.0, 9.0, 5.16], [_BB], [_TA, _TA, _TC], [_PA]),
     dict(estable=True, n=0, re=-0.213, quieta=False, dP=0.66, neg=0.92),
     dict(re=-0.548, residuo=1e-9)),
])
def test_q_md_los_sinteticos_del_lado_comprador(caso, cerrado, cuantal):
    e0 = _e0_sintetica(*caso)
    base = dict(caso="S", fecha="x", nivel="sigma", piso_juego="marginal")
    c = MD.analiza(dict(base, cerrada=dict(mu_cuantal=0.0)), e0=e0)
    assert c["fragil"] and c["lado_fragil"] == "compradores"
    assert c["estable"] is cerrado["estable"]
    assert c["n_inestables"] == cerrado["n"]
    assert c["mayor_fuera_de_neutras"] == pytest.approx(cerrado["re"],
                                                        abs=0.01)
    assert c["quieta"] is cerrado["quieta"]
    if "dP" in cerrado:
        assert c["residuo_P"] == pytest.approx(cerrado["dP"], abs=0.01)
        assert c["admisibilidad"]["multiplicador_negativo"] == \
            pytest.approx(cerrado["neg"], abs=0.01)
    q = MD.analiza(base, e0=e0)
    assert q["regimen"] == "cuantal" and q["fragil"]
    assert q["estable"] and q["n_inestables"] == 0 and q["quieta"]
    assert q["mayor_fuera_de_neutras"] == pytest.approx(cuantal["re"],
                                                        abs=0.01)
    assert q["residuo_P"] < cuantal["residuo"]
    assert q["admisibilidad"]["multiplicador_negativo"] == 0.0


def test_q_md_el_sintetico_del_lado_vendedor_corre_con_el_costo_en_el_piso():
    """Sec. 6.3 y 8.2: compradores cortos con dos vendedores de pisos a 2
    (COP/kWh). Fragil del lado vendedor (0,0192·E), y M-D corre con el costo
    del vendedor en su piso (D68): el cerrado no esta quieto (|dP| = 0,053,
    multiplicador negativo 0,197) y el cuantal si (3e-10), estable
    (-0,167). Con el costo nivelado b los dos puntos salen inestables: es la
    pregunta de M-B (H-89), no la de la rama."""
    e0 = _e0_sintetica([4.5, 4.0], [2.0, 3.0], [_BB, _BB], [_TA, _TC],
                       [_PA - 2.0, _PA])
    base = dict(caso="S", fecha="x", nivel="sigma", piso_juego="marginal")
    c = MD.analiza(dict(base, cerrada=dict(mu_cuantal=0.0)), e0=e0)
    q = MD.analiza(base, e0=e0)
    for r in (c, q):
        assert r["fragil"] and r["lado_fragil"] == "vendedores"
        assert r["costo_vendedor"] == "alternativa"
        assert r["apartamiento_cerrado"] == pytest.approx(0.0192, abs=1e-4)
    assert not c["quieta"]
    assert c["residuo_P"] == pytest.approx(0.053, abs=0.002)
    assert c["admisibilidad"]["multiplicador_negativo"] == pytest.approx(
        0.197, abs=0.002)
    assert q["regimen"] == "cuantal" and q["quieta"] and q["estable"]
    assert q["residuo_P"] < 1e-8
    assert q["mayor_fuera_de_neutras"] == pytest.approx(-0.167, abs=0.01)
    # Con el costo nivelado b (el de la dinamica por defecto), inestables.
    for mu in (0.0, 1.0):
        pre = PR.prepara(dict(base, cerrada=dict(mu_cuantal=mu)), e0=e0)
        e, cerr = pre["e"], pre["referencias"]["cerrada"]
        rhs, _X0, ix = A.construye(e, mu_ent=1.0, precios0=pre["precios0"])
        X = MD.estado_en_el_reposo(e, cerr, pre["precios0"])
        Jac, _ = MD.jacobiano_reducido(rhs, X, ix)
        assert MD.clasifica_valores_propios(Jac, ix["I"],
                                            ix["J"])["inestables"]


def test_q_el_censo_de_un_almacen_de_la_rama_cuantal():
    """Un almacen de la rama cuantal (trae `mu_cuantal`): la guarda lo compara
    con el nucleo con esa mu, y se reproduce; el censo mide con la forma
    cerrada (la hora 12 sigue en «excluidos» y fragil) y cruza con el nucleo
    sin discrepancias."""
    tablas = _almacen_de_literales([12, 853, 874, 2120], mu=1.0)
    assert (tablas[2]["regimen"] == "cuantal").sum() == 1
    c = CF.censo_almacen("sintetico", tablas=tablas)
    assert c["almacen_cuantal"] and c["no_reproduce"] == 0
    assert c["horas_con_mercado"] == 4 and c["horas_fragiles"] == 1
    assert c["discrepancias"] == 0
    h12 = c["por_hora"][12]
    assert h12["regimen"] == "excluidos" and h12["fragil"]
    assert h12["regimen_nucleo"] == "cuantal"
    assert h12["apartamiento_nucleo"] == pytest.approx(0.289056, abs=1e-5)
    # El de antes (la forma cerrada, sin las columnas de D71), tambien.
    c = CF.censo_almacen("sintetico",
                         tablas=_almacen_de_literales([12, 853, 874, 2120]))
    assert not c["almacen_cuantal"] and c["no_reproduce"] == 0
    assert c["horas_fragiles"] == 1 and c["discrepancias"] == 0
    # La sensibilidad: con 5e-3 la 12 (0,289·E) sigue fragil; con mu = 0,5
    # tambien (0,076·E); todas las horas cuentan en cada fila.
    assert c["sensibilidad_umbral"]["0.005"]["fragiles"] == 1
    assert c["sensibilidad_mu"]["0.5"]["fragiles"] == 1
    assert c["sensibilidad_mu"]["1"]["movida"] == pytest.approx(
        c["energia_movida"])
    assert all(x["horas"] == 4 for x in c["sensibilidad_mu"].values())


def test_q_el_cruce_del_censo_con_el_nucleo_detecta_una_discrepancia(
        monkeypatch):
    """Si el nucleo y el censo no dijeran lo mismo, la hora va a
    `discrepancias` (un hallazgo, que la linea del censo grita)."""
    import core.reposo_mercado as RM
    original = RM.resuelve_reposo

    def sin_rama(*a, **kw):
        # Un nucleo que no publicara la rama cuantal en ninguna hora.
        kw["mu_cuantal"] = 0.0
        return original(*a, **kw)

    monkeypatch.setattr(RM, "resuelve_reposo", sin_rama)
    c = CF.censo_almacen("sintetico", tablas=_almacen_de_literales([12]))
    assert c["discrepancias"] == 1
    assert c["discrepancias_ejemplos"][0]["regimen_nucleo"] == "excluidos"
    assert any("HALLAZGO" in x for x in CF.desglose(c))


def test_q_la_rigidez_de_una_hora_cuantal_es_la_de_su_familia():
    assert PR.tolerancias("cuantal", 1.0, regimen_cerrado="topados")[
        "clase"] == "floja"
    assert PR.tolerancias("cuantal", 1.0, regimen_cerrado="excluidos")[
        "clase"] == "estricta"
    assert "topados (cuantal)" in PR.tolerancias(
        "cuantal", 1.0, regimen_cerrado="topados")["motivo"]
    with pytest.raises(ValueError, match="cuantal"):
        PR.tolerancias("cuantal", 1.0)
    # La declarada manda, sea cual sea el regimen.
    assert PR.tolerancias("cuantal", 1.0, declarada=dict(
        tol_q_rel=0.1, tol_p=1.0))["clase"] == "declarada"
    # Y la hora preparada lleva su regimen cerrado.
    pre = PR.prepara(dict(caso="LIT", fecha="12", nivel="sigma",
                          piso_juego="marginal"), e0=_e0_literal(12))
    base = pre["base"]
    assert base["regimen"] == "cuantal"
    assert base["regimen_cerrado"] == "excluidos"
    assert base["apartamiento"] == pytest.approx(0.289, abs=0.001)
    assert base["mu_cuantal"] == 1.0
