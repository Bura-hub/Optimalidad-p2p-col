"""
main_simulation.py  — Tesis Brayan López, Udenar 2026

Implementa el EMS completo de Chacón et al. (2025):
  Algoritmo 1: G_klim + DR program (D* = D cuando alpha=0 para datos reales)
  Algoritmos 2-3: RD + Stackelberg (vendedores y compradores)

Modos:
  python main_simulation.py                              # datos sintéticos (24h)
  python main_simulation.py --data real                  # datos MTE, perfil diario promedio (24h)
  python main_simulation.py --day YYYY-MM-DD             # datos MTE, un día real específico (24h)
  python main_simulation.py --day YYYY-MM-DD --analysis  # día específico + sensibilidad/factibilidad
  python main_simulation.py --data real --full           # datos MTE, 6144h completas
  python main_simulation.py --data real --analysis       # perfil diario + sensibilidad y factibilidad
  python main_simulation.py --data real --analysis --full  # todo, horizonte completo
  python main_simulation.py --data real --full --analisis-ligero  # D27: solo FA-1 a FA-4 y Fig. 14/20 (corridas del servidor)
  python main_simulation.py --gsa [--n-base N]           # análisis de sensibilidad global Sobol/Saltelli

Notas:
  --day implica --data real y horizonte de 24h (no requiere --data real explícito).
  D48: con datos reales (--data real o --day) y sin --metodo, el mercado se
  resuelve por reposo en forma cerrada; el caso sintético sigue en alternado.
  En los modos de 24h (sintético, perfil diario o --day) NO se genera reporte
  mensual ni series diarias para bootstrap (requieren T>=48h con --full).
"""
import sys, os, time, argparse, warnings, math
# C-219: aqui habia un `warnings.filterwarnings("ignore")` global que callaba
# todos los avisos del proceso, incluido un RuntimeWarning de division por
# cero que deja un NaN (fallo mudo). Si hace falta callar un aviso concreto,
# se filtra solo ese, con `warnings.catch_warnings()` local.
# El unico que se calla, por su mensaje exacto: pandas avisa al convertir la
# hora local (America/Bogota) a etiqueta de mes que descarta la zona, pero la
# conversion conserva la fecha y la hora locales (comprobado el 2026-09-27:
# 2025-04-30 23:00-05:00 queda en abril y 2025-05-01 00:00-05:00 en mayo), de
# modo que los meses salen bien. Aparece en una docena de sitios de `data/`.
warnings.filterwarnings(
    "ignore", message="Converting to PeriodArray/Index representation will "
                      "drop timezone information")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Windows: forzar UTF-8 en stdout para soportar caracteres Unicode (█, etc.)
# CAL-39: reconfigure() EN SITIO en vez de reemplazar sys.stdout — el
# reemplazo dejaba huérfano al wrapper original y su buffer compartido se
# cerraba por GC, matando a quien conservara la referencia vieja (pytest:
# "I/O operation on closed file"; descubierto 2026-06-10 al correr tests/
# entero de una sola pasada).
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

import numpy as np
import pandas as pd

from core.ems_p2p  import EMSP2P, AgentParams, GridParams, SolverParams
from scenarios     import (run_comparison, print_comparison_report,
                           print_flow_breakdown, print_welfare_decomposition)
from data.base_case_data import (
    get_generation_profiles, get_demand_profiles,
    get_agent_params, get_pde_weights,
    GRID_PARAMS, GRID_PARAMS_REAL, PGS, PGB, PGS_COP, PGB_COP,
)
from data.xm_prices import get_pi_bolsa, get_b_for_real_data
from data.cedenar_tariff import (
    community_effective_pi_gs, cvm_per_agent_hourly,
    effective_pi_gs_per_agent, pi_gs_per_agent_hourly,
    g_component_per_agent_hourly,                     # CAL-12 (ADR-0012)
    g_plus_commercialization_per_agent_hourly,        # CAL-13 (ADR-0013)
    cu_components_per_agent_hourly,                   # CAL-16 (ADR-0016)
    mem_costs_per_agent_hourly,                       # CAL-16 (ADR-0016)
    tariff_coverage, INSTITUTION_PROFILE,
)


def _procesos_pedidos(args):
    """Cuantos procesos se piden: la bandera manda, el entorno respalda.

    C-169. El lanzador del servidor calcula su cuenta de nucleos con cuidado
    —esquivando una trampa por la que `nproc` obedece a la variable de hilos y
    devolvia uno— y la exporta. Sin esta lectura esa cuenta **no llegaba al
    mercado**, y el ejecutor abria los procesos por su cuenta con un numero que
    no respeta la afinidad.

    Con None, el motor toma todos los nucleos utiles.
    """
    import os as _os

    if getattr(args, "procesos", None):
        return int(args.procesos)
    v = _os.environ.get("PROCS", "").strip()
    if v.isdigit() and int(v) > 0:
        print(f"    [C-169] procesos tomados del entorno: {v}")
        return int(v)
    return None


def cuenta_para_salida(p2p_results) -> tuple:
    """Los cuatro conteos de D38, sacados de las horas del mercado.

    Devuelve `(n_horas_mercado, n_vencidas, n_excepciones, n_sin_exito)`.

    D44 (2026-09-14): `n_sin_exito` cuenta las horas cuyo motivo empieza por
    «integrador sin exito» (D37). Con el corte de D41 (C-192), una hora del
    acoplado que explota ya no vence el plazo: se corta en seguida y queda sin
    mercado con ese motivo. Sin contarla, la hora que antes detenia la matriz
    como vencida dejaria de detenerla.

    EL DENOMINADOR. Las T horas del horizonte pasan todas por
    `_run_hour_worker`, pero la que no tiene vendedores y compradores a la vez
    sale en su primera linea sin tocar el integrador: no puede vencer ni
    reventar. `n_horas_mercado` cuenta las demas, las horas en que el juego
    de verdad se planteo: las que traen vendedores y compradores (resueltas,
    con excepcion o sin exito del integrador) y las vencidas por el plazo,
    que el plazo devuelve sin ids pero que por fuerza se estaban resolviendo.
    Es el numero de horas que PODIAN vencer, y es contra el que tiene sentido
    el 1 % de D38; contra todas las horas del horizonte el umbral seria unas
    cinco veces mas laxo en la frontera base, donde solo alrededor de una de
    cada cinco horas tiene mercado (1126 horas activas en la frontera
    principal, H-52).
    """
    n_mercado = n_vencidas = n_excepciones = n_sin_exito = 0
    for r in p2p_results:
        motivo = getattr(r, "motivo", "") or ""
        if motivo or (r.seller_ids and r.buyer_ids):
            n_mercado += 1
        if motivo.startswith("vencio el plazo"):
            n_vencidas += 1
        elif motivo.startswith("excepcion"):
            n_excepciones += 1
        elif motivo.startswith("integrador sin exito"):
            n_sin_exito += 1
    return n_mercado, n_vencidas, n_excepciones, n_sin_exito


def cuenta_retiros_reposo(p2p_results) -> int:
    """D67: los vendedores que la participacion retiro por la via del reposo,
    sumados sobre TODAS las horas (tambien las que acabaron con motivo).

    Con el piso del vendedor marginal (D63) todo despachado cobra al menos su
    piso, de modo que la cuenta debe dar 0; uno solo es un hallazgo y hace
    salir la corrida con el codigo 3 (D38). Se lee el campo `retiros_reposo`
    del resultado de la hora, que el motor llena solo por esa via."""
    return int(sum(int(getattr(r, "retiros_reposo", 0) or 0)
                   for r in p2p_results))


def resuelve_metodo(metodo, datos_reales: bool, gsa: bool = False) -> tuple:
    """D48: la via del mercado cuando la linea de ordenes no la pide.

    Devuelve `(metodo, aviso)`. Con `--metodo` explicito, ese y ningun aviso:
    nada cambia. Sin el (`metodo=None`), con datos reales (`--data real` o
    `--day`) la via es 'reposo', la de produccion desde el 2026-09-17, y el
    aviso lo dice; con el caso sintetico, o con `--gsa`, que no usa la via,
    es 'alternado', el comportamiento historico, sin aviso.
    """
    if metodo is not None:
        if metodo not in ("alternado", "acoplado", "reposo"):
            raise ValueError(f"metodo={metodo!r}; use 'alternado', "
                             f"'acoplado' o 'reposo'")
        return metodo, None
    if datos_reales and not gsa:
        return "reposo", ("Datos reales sin --metodo: el mercado se resuelve "
                          "por REPOSO en forma cerrada, la via de produccion "
                          "desde el 2026-09-17. Pida --metodo acoplado o "
                          "--metodo alternado para las otras vias")
    return "alternado", None


def error_costo_cuadratico(metodo, a):
    """CAL-32 y D48: el mensaje de error si la via por reposo recibe un costo
    cuadratico no nulo, o None si no hay nada que objetar.

    El nucleo del reposo supone costos lineales (a_j = 0, CAL-32): con el
    despacho por costo ordena solo por b_j. Con datos reales `main` arma a = 0,
    pero el caso
    sintetico del modelo base trae a no nulos, y resolverlo por reposo
    ignoraria ese termino sin decirlo.
    """
    if metodo != "reposo":
        return None
    a = np.asarray(a, dtype=float)
    if np.all(a == 0.0):
        return None
    return (f"CAL-32: la via por reposo supone costo cuadratico nulo (a = 0) "
            f"y este caso trae a = {np.round(a, 4).tolist()}; resolverlo por "
            f"reposo ignoraria ese termino. Use --metodo acoplado o "
            f"alternado, o un caso con a = 0")


def linea_inicio_reposo(solver) -> str:
    """D48: la linea con que empieza el mercado por la via por reposo.

    Dice las cuatro reglas con que se resuelve cada hora, para que el registro
    de la corrida baste para saber que se publico.
    """
    if solver.modo_presupuesto != "sigma":
        sigma = "no aplica"
    elif solver.sigma_nivel is None:
        sigma = "base ((I-1)/I)"
    else:
        sigma = f"{float(solver.sigma_nivel):g}"
    # D71: la rama cuantal de las horas fragiles, con su mu, o apagada.
    mu = float(getattr(solver, "mu_cuantal", 0.0))
    if mu > 0.0:
        cuantal = (f"reparto cuantal en las horas fragiles, mu = {mu:g} "
                   f"(COP/kWh), las que se apartan de la forma cerrada en "
                   f"mas de 1e-3·E (D71)")
    else:
        cuantal = ("rama cuantal apagada (mu = 0): la forma cerrada en todas "
                   "las horas (D71)")
    # R2 (20-dic-2026): solo se anuncia encendida, para que la linea del
    # defecto siga siendo la de antes.
    r2 = ""
    if getattr(solver, "condiciones_estado", "simplificadas") == "exactas":
        r2 = ("; condiciones de estado EXACTAS (R2): los compradores se "
              "comparan por kappa_i·q_i en la rama «sobra demanda»")
    return (f"Mercado por reposo en forma cerrada: presupuesto "
            f"{solver.modo_presupuesto}, sigma {sigma}, liquidacion "
            f"{solver.regla_precio}, despacho {solver.despacho_vendedores}; "
            f"{cuantal}{r2}")


def linea_dinamica_regularizada(solver):
    """D49 / D50: la linea [D49] de la via acoplada cuando la dinamica
    regularizada esta activa (exploracion entropica con mu > 0, o arranque de
    precios con el presupuesto sigma). None si las dos estan apagadas, que es
    el defecto y no se anuncia."""
    mu = float(getattr(solver, "mu_entropia", 0.0))
    nivel = getattr(solver, "nivel_acoplado", "c136")
    if mu <= 0.0 and nivel == "c136":
        return None
    partes = []
    if mu > 0.0:
        partes.append(f"exploracion entropica del replicador del vendedor, "
                      f"mu = {mu:g} (COP/kWh)")
    if nivel == "sigma":
        partes.append("precios que arrancan en el presupuesto sigma "
                      "(piso + (I-1)/I·(techo - piso), virtual en su techo)")
    return ("Dinamica regularizada del acoplado: " + "; ".join(partes)
            + ". Apartamiento declarado de JoinFinal.m para validar el reposo "
              "en forma cerrada y dibujar la convergencia; no es la via de "
              "produccion (D48)")


def linea_palancas_del_piso(solver):
    """D68: la linea [D68] de la via acoplada cuando alguna de las dos palancas
    del piso marginal esta activa (el costo del vendedor, o el escalar de piso
    que recibe el juego). None si las dos estan apagadas, que es el defecto y
    no se anuncia."""
    costo = getattr(solver, "costo_vendedor", "lcoe")
    piso = getattr(solver, "piso_juego", "minimo")
    if costo == "lcoe" and piso == "minimo":
        return None
    partes = []
    if costo == "alternativa":
        partes.append("el costo del vendedor es su alternativa piso_j, no su "
                      "costo nivelado b_j, en la aptitud del replicador y en "
                      "el termino de la ecuacion 16 (D64)")
    if piso == "marginal":
        # N5 (tarea 5b): la caminata corre con la regla de despacho del reposo
        # (menor 5), y el piso que sale depende de ella: con "piso" es el p*
        # de la caminata competitiva; con "costo" o "llenado" es el maximo de
        # los pisos de los despachados. La linea dice cual fue.
        regla = getattr(solver, "despacho_vendedores", "piso")
        if regla == "piso":
            que = "el p* de la caminata competitiva del nucleo"
        else:
            que = "el maximo de los pisos de los despachados"
        partes.append(f"el piso del juego es el del vendedor marginal, {que} "
                      f"con el despacho '{regla}', no el menor de los pisos "
                      f"(D63)")
    return ("Palancas del piso marginal en el acoplado: " + "; ".join(partes)
            + ". Sirven para preguntarle a la dinamica si llega al reposo de "
              "produccion (M-A, M-B); no cambian la via de produccion, que "
              "resuelve en forma cerrada (D48)")


def columnas_reposo(r, nombres) -> dict:
    """D48: las columnas del reposo para la tabla de horas del almacen.

    Se escriben en todas las vias: con la acoplada o la alternada el resultado
    de la hora trae los valores neutros de `HourlyResult` (regimen vacio,
    ceros y listas vacias), y un objeto de antes de D48 sin esos campos da lo
    mismo. Las listas de agentes van como texto, los nombres separados por
    punto y coma, en el orden del resultado (el de merito, en `orden_merito`).
    """
    def _texto(campo):
        return ";".join(nombres[int(n)] for n in (getattr(r, campo, None)
                                                   or ()))

    return dict(
        regimen=str(getattr(r, "regimen", "") or ""),
        presupuesto=float(getattr(r, "presupuesto", 0.0)),
        precio_comun=float(getattr(r, "precio_comun", 0.0)),
        precio_uniforme=float(getattr(r, "precio_uniforme", 0.0)),
        piso_juego=float(getattr(r, "piso_juego", 0.0)),
        # D63 y D69 (2026-09-17): el piso del vendedor marginal y la prima
        # descompuesta, con los mismos valores neutros fuera del reposo.
        piso_marginal=float(getattr(r, "piso_marginal", 0.0)),
        renta_inframarginal=float(getattr(r, "renta_inframarginal", 0.0)),
        parte_juego=float(getattr(r, "parte_juego", 0.0)),
        # D71: la rama cuantal de las horas fragiles, con los mismos valores
        # neutros fuera del reposo.
        regimen_cerrado=str(getattr(r, "regimen_cerrado", "") or ""),
        apartamiento=float(getattr(r, "apartamiento", 0.0)),
        mu_cuantal=float(getattr(r, "mu_cuantal", 0.0)),
        n_soluciones=int(getattr(r, "n_soluciones", 0)),
        excedente_optimo=float(getattr(r, "excedente_optimo", 0.0)),
        excedente_peor=float(getattr(r, "excedente_peor", 0.0)),
        captura=float(getattr(r, "captura", 0.0)),
        excluidos=_texto("excluidos"),
        excluidos_bajo_piso=_texto("excluidos_bajo_piso"),
        vendedores_excluidos=_texto("vendedores_excluidos"),
        # D65: los que la caminata competitiva deja fuera por su piso.
        vendedores_no_despachados=_texto("vendedores_no_despachados"),
        orden_merito=_texto("orden_merito"))


def _por_agente(valor: np.ndarray, n: int, k: int) -> float:
    """El valor del agente n en la hora k de un escalar, un vector (N,) o una
    matriz (N, T)."""
    if valor.ndim == 0:
        return float(valor)
    if valor.ndim == 1:
        return float(valor[n])
    return float(valor[n, k])


def resumen_reposo(p2p_results, techo, dt: float = 1.0,
                   tol_precio: float = 1e-6, piso=None) -> dict:
    """D48: los conteos de la linea final de la via por reposo.

    `techo` es el techo de cada agente tal como entra al juego, y `piso` el
    piso de cada vendedor: un escalar, un vector (N,) o una matriz (N, T). El
    piso solo hace falta si hay retirados, para medir su energia comerciable;
    si los hay y falta, ValueError. `dt` es la duracion del paso en horas
    (CAL-46), para que la energia salga en (kWh).

    QUE HORAS CUENTAN. En los regimenes y en las energias, solo las que la via
    por reposo resolvio sin error: con `regimen` y sin `motivo`. Una hora con
    `motivo` no resolvio, aunque traiga regimen (la excepcion pudo llegar
    despues del nucleo, en las cotas); no entra en ningun regimen y se cuenta
    solo en `horas_excepcion` si su motivo es del reposo, que es la misma hora
    que la linea [C-190] lista con su causa.

    Devuelve un diccionario con:
      regimenes            {regimen: [horas, energia]}, todos los de
                           `REGIMENES`, tambien en cero. La energia es la
                           transada; en TODA hora sin mercado, es decir sin
                           `P_star` («sin_ganancia» de D61, y la que lo perdio
                           porque la participacion retiro a los vendedores que
                           hacian falta), es la energia POSIBLE,
                           min(excedente, deficit), que no se transo
      horas_excepcion      horas del reposo que acabaron en excepcion
      excluidos            [horas, deficit sin recibir] de los compradores en
                           su techo sin energia
      excluidos_bajo_piso  [horas, deficit] de los que salen por el piso (D61)
      vendedores_excluidos [horas, excedente] de los vendedores sin ganancia
      al_techo, al_piso    energia de los compradores LIQUIDADOS a su techo
                           (ahorro cero) o al piso del juego (si coinciden,
                           cuenta al techo)
      topada_reposo        energia de los compradores cuyo precio DEL REPOSO
                           (el de puja) es su techo, con energia recibida; con
                           la liquidacion uniforme casi nunca pagan ese techo
      transada             la energia transada de esas horas
      un_comprador         la energia de las horas de un solo comprador (D54)
      retiros, horas_retiro  vendedores retirados por la participacion
                           (C-151) y horas con algun retiro
      retirada_ofrecida    la energia que OFRECIAN los retirados, es decir su
                           excedente neto de la hora, que no se transo
      retirada_comerciable la parte de esa energia que algun comprador habria
                           comprado: con deficit sin cubrir en la hora y techo
                           por encima del piso del retirado. Por hora es el
                           minimo entre la oferta retirada y ese deficit; con
                           varios retirados, cada uno toma del deficit de los
                           compradores que lo aceptan empezando por el de piso
                           mas alto. Como los que aceptan a un piso alto
                           aceptan tambien a uno mas bajo (los conjuntos estan
                           anidados), ese orden da el maximo comerciable
      retiros_reposo       D67: vendedores retirados por la via del reposo en
                           TODAS las horas, tambien las que acabaron con
                           motivo (`cuenta_retiros_reposo`); debe ser 0
      renta_inframarginal, parte_juego  D69: la prima de los vendedores de
                           las horas con mercado, descompuesta (COP), con la
                           duracion del paso
      sin_mercado_tras_retiro  [horas, energia posible] de las horas que
                           tenian mercado y lo perdieron tras un retiro: su
                           energia no se transo y no esta en `transada`
    """
    from core.ems_p2p import PREFIJO_EXCEPCION_REPOSO
    from core.reposo_mercado import REGIMENES

    te = np.asarray(techo, dtype=float)
    pj = None if piso is None else np.asarray(piso, dtype=float)
    s = dict(regimenes={g: [0, 0.0] for g in REGIMENES}, horas_excepcion=0,
             excluidos=[0, 0.0], excluidos_bajo_piso=[0, 0.0],
             vendedores_excluidos=[0, 0.0], al_techo=0.0, al_piso=0.0,
             topada_reposo=0.0, transada=0.0, un_comprador=0.0, retiros=0,
             horas_retiro=0, retirada_ofrecida=0.0,
             retirada_comerciable=0.0,
             retiros_reposo=cuenta_retiros_reposo(p2p_results),
             renta_inframarginal=0.0, parte_juego=0.0,
             sin_mercado_tras_retiro=[0, 0.0])
    for r in p2p_results:
        motivo = getattr(r, "motivo", "") or ""
        if motivo:
            if motivo.startswith(PREFIJO_EXCEPCION_REPOSO):
                s["horas_excepcion"] += 1
            continue
        regimen = getattr(r, "regimen", "") or ""
        if not regimen:
            continue
        if regimen not in s["regimenes"]:
            raise ValueError(f"la hora {r.k} trae el regimen {regimen!r}, "
                             f"que no esta entre {REGIMENES}")
        k = int(r.k)
        G = np.asarray(r.G_klim_k, dtype=float)
        D = np.asarray(r.D_k, dtype=float)
        sobra = {int(j): float(G[j] - D[j]) for j in r.seller_ids}
        falta = {int(i): float(D[i] - G[i]) for i in r.buyer_ids}
        q = np.zeros(len(r.buyer_ids))
        if r.P_star is None:
            # La hora no transo nada: ni «sin_ganancia» (D61) ni la que perdio
            # el mercado porque la participacion retiro a los vendedores que
            # hacian falta (C-151). Lo que se cuenta en su regimen es la
            # energia POSIBLE, min(excedente, deficit), y nunca entra en
            # `transada`; la que perdio el mercado se cuenta ademas aparte,
            # para que no se lea como energia del mercado (revision final,
            # menor 1).
            e = min(sum(sobra.values()), sum(falta.values())) * dt
            if getattr(r, "retirados", None):
                s["sin_mercado_tras_retiro"][0] += 1
                s["sin_mercado_tras_retiro"][1] += e
        else:
            P = np.asarray(r.P_star, dtype=float)
            e = float(P.sum()) * dt
            s["transada"] += e
            # D69: la prima descompuesta de las horas con mercado.
            s["renta_inframarginal"] += float(
                getattr(r, "renta_inframarginal", 0.0)) * dt
            s["parte_juego"] += float(getattr(r, "parte_juego", 0.0)) * dt
            q = P.sum(axis=0)
            pi = np.asarray(r.pi_star, dtype=float)
            pr = getattr(r, "pi_reposo", None)
            pr = None if pr is None else np.asarray(pr, dtype=float)
            piso = float(getattr(r, "piso_juego", 0.0))
            for b, i in enumerate(r.buyer_ids):
                if q[b] <= 0.0:
                    continue
                t_i = _por_agente(te, int(i), k)
                if abs(pi[b] - t_i) <= tol_precio:
                    s["al_techo"] += float(q[b]) * dt
                elif abs(pi[b] - piso) <= tol_precio:
                    s["al_piso"] += float(q[b]) * dt
                if pr is not None and abs(pr[b] - t_i) <= tol_precio:
                    s["topada_reposo"] += float(q[b]) * dt
            if regimen == "un_comprador":
                s["un_comprador"] += e
        s["regimenes"][regimen][0] += 1
        s["regimenes"][regimen][1] += e
        for campo, cantidades in (("excluidos", falta),
                                  ("excluidos_bajo_piso", falta),
                                  ("vendedores_excluidos", sobra)):
            ids = getattr(r, campo, None) or ()
            if ids:
                s[campo][0] += 1
                s[campo][1] += sum(cantidades[int(n)] for n in ids) * dt
        retirados = getattr(r, "retirados", None) or ()
        if retirados:
            s["retiros"] += len(retirados)
            s["horas_retiro"] += 1
            if pj is None:
                raise ValueError(
                    f"la hora {r.k} tiene vendedores retirados y no se dio el "
                    f"piso de cada vendedor: sin el no se puede medir su "
                    f"energia comerciable")
            oferta = {int(j): max(sobra[int(j)], 0.0) for j in retirados}
            s["retirada_ofrecida"] += sum(oferta.values()) * dt
            sin_cubrir = {int(i): max(falta[int(i)] - float(q[b]), 0.0)
                          for b, i in enumerate(r.buyer_ids)}
            for j in sorted(oferta, key=lambda j: -_por_agente(pj, j, k)):
                piso_j = _por_agente(pj, j, k)
                aceptan = [i for i in sin_cubrir
                           if _por_agente(te, i, k) > piso_j
                           and sin_cubrir[i] > 0.0]
                toma = min(oferta[j], sum(sin_cubrir[i] for i in aceptan))
                s["retirada_comerciable"] += toma * dt
                for i in aceptan:
                    parte = min(toma, sin_cubrir[i])
                    sin_cubrir[i] -= parte
                    toma -= parte
    return s


def linea_resumen_reposo(s: dict) -> str:
    """D48: la linea final de la via por reposo, a partir de `resumen_reposo`."""
    reg = ", ".join(f"{g} {n} h ({e:.2f} kWh)"
                    for g, (n, e) in s["regimenes"].items())
    exc, bajo, vend = (s["excluidos"], s["excluidos_bajo_piso"],
                       s["vendedores_excluidos"])
    sin_m = s["sin_mercado_tras_retiro"]
    return (f"Horas por regimen: {reg} (en las horas SIN MERCADO, la energia "
            f"POSIBLE, no transada); horas que perdieron el mercado tras un "
            f"retiro: {sin_m[0]} h ({sin_m[1]:.2f} kWh posibles, sin "
            f"transar); "
            f"horas del reposo con excepcion, fuera de los regimenes: "
            f"{s['horas_excepcion']} (ver [C-190]); "
            f"compradores excluidos: {exc[0]} h ({exc[1]:.2f} kWh de deficit "
            f"sin recibir), excluidos_bajo_piso: {bajo[0]} h ({bajo[1]:.2f} "
            f"kWh); vendedores_excluidos: {vend[0]} h ({vend[1]:.2f} kWh de "
            f"excedente); energia liquidada al techo (ahorro cero) "
            f"{s['al_techo']:.2f} kWh y al piso {s['al_piso']:.2f} kWh de "
            f"{s['transada']:.2f} kWh transados; energia topada en el reposo "
            f"(precio del reposo igual al techo, antes de la liquidacion) "
            f"{s['topada_reposo']:.2f} kWh; energia en horas con un solo "
            f"comprador {s['un_comprador']:.2f} kWh; vendedores retirados por "
            f"la participacion: {s['retiros']} en {s['horas_retiro']} h, con "
            f"{s['retirada_ofrecida']:.2f} kWh ofrecidos por los retirados "
            f"(su excedente neto, sin transar), de los que "
            f"{s['retirada_comerciable']:.2f} kWh eran comerciables (algun "
            f"comprador con deficit sin cubrir y techo sobre el piso del "
            f"retirado); retiros de la via por reposo: {s['retiros_reposo']}, "
            f"debe ser 0 (D67); prima de los vendedores descompuesta (D69): "
            f"renta inframarginal {s['renta_inframarginal']:.2f} COP y parte "
            f"del juego {s['parte_juego']:.2f} COP")


def codigo_de_salida(n_horas_mercado: int, n_vencidas: int,
                     n_excepciones: int, n_sin_exito: int,
                     umbral: float = 0.01, n_retiros_reposo: int = 0) -> int:
    """D38: el codigo con que sale la corrida, 0 o 3.

    3 si hubo ALGUNA hora con excepcion (C-190), si las horas perdidas pasan
    de `umbral` de las horas de mercado (el denominador de
    `cuenta_para_salida`), o si la participacion retiro a ALGUN vendedor por la
    via del reposo (`n_retiros_reposo`, de `cuenta_retiros_reposo`): con el
    piso del vendedor marginal eso no puede pasar (D67), y si pasa la matriz
    se detiene. 0 en otro caso.

    D44 (2026-09-14): las horas perdidas son la SUMA de las vencidas por el
    plazo (D24) y las que quedaron sin exito del integrador (D37). Con el
    corte de D41, la hora que explota ya no vence: se corta y queda sin
    exito, y tiene que seguir contando. El umbral se aplica a la suma, de
    modo que dos cantidades que por separado no lo pasan pueden pasarlo
    juntas. Las excepciones siguen deteniendo con una sola. `n_sin_exito` es
    obligatorio a proposito: una llamada con la cuenta de antes de D44 falla
    en voz alta en vez de contar de menos.

    LA FRONTERA. «Mas del 1 %» es estricto: justo el 1 % sale con 0 (una de
    cien, diez de mil); una hora mas, con 3. Se compara el cociente
    `(n_vencidas + n_sin_exito) / n_horas_mercado` con el umbral, y no el
    producto `umbral * n`, porque el cociente de dos enteros que vale
    exactamente 1/100 se redondea al mismo doble que el literal 0.01, y la
    frontera queda exacta.

    Sirve para que `PARA_EN_FALLO` del lanzador detenga la cadena de la
    matriz en vez de seguir con un caso vacio. Funcion pura: no imprime ni
    sale; eso lo hace el bloque de la linea de ordenes, al final.
    """
    for nombre, v in (("n_horas_mercado", n_horas_mercado),
                      ("n_vencidas", n_vencidas),
                      ("n_excepciones", n_excepciones),
                      ("n_sin_exito", n_sin_exito),
                      ("n_retiros_reposo", n_retiros_reposo)):
        if int(v) != v or v < 0:
            raise ValueError(f"{nombre}={v!r}; tiene que ser un entero no "
                             f"negativo")
    perdidas = n_vencidas + n_sin_exito
    if perdidas > n_horas_mercado:
        raise ValueError(f"{n_vencidas} horas vencidas y {n_sin_exito} sin "
                         f"exito de {n_horas_mercado} horas de mercado: las "
                         f"dos son horas de mercado, no pueden ser mas")
    if n_excepciones > 0 or n_retiros_reposo > 0:
        return 3
    if n_horas_mercado > 0 and perdidas / n_horas_mercado > umbral:
        return 3
    return 0


def salida_d38(p2p_results, metodo) -> tuple:
    """D38: el codigo de salida de la corrida y la linea [D38] que lo explica.

    Devuelve `(codigo, linea)`. La usa el bloque final de la linea de ordenes,
    DESPUES de que `main` lo escribio todo; es funcion aparte para poder
    probar la linea sin datos reales.

    D67 (2026-09-17): por la via del reposo, cero retiros es compuerta. Las
    otras vias no llenan `retiros_reposo` y no cuentan."""
    n, v, e, s = cuenta_para_salida(p2p_results)
    r = cuenta_retiros_reposo(p2p_results) if metodo == "reposo" else 0
    codigo = codigo_de_salida(n, v, e, s, n_retiros_reposo=r)
    # D44: el umbral del 1 % se aplica a la suma de vencidas y sin exito; la
    # linea da las dos cifras por separado y la suma.
    perdidas = v + s
    pct = (100.0 * perdidas / n) if n else 0.0
    cifras = (f"{v} horas vencidas por el plazo (D24) mas {s} sin exito del "
              f"integrador (D37) = {perdidas} de {n} horas de mercado "
              f"({pct:.2f} %; D44: el umbral del 1 % se aplica a la suma)")
    retiros = (f"; {r} retiros de vendedor por la via del reposo, que debe "
               f"dar 0 (D67)" if metodo == "reposo" else "")
    if codigo == 0:
        return 0, (f"[D38] codigo de salida 0: ninguna hora con excepcion, y "
                   f"{cifras}, sin pasar del 1 %{retiros}")
    por = []
    if e:
        por.append(f"{e} horas con excepcion (C-190)")
    if n and perdidas / n > 0.01:
        por.append("la suma de vencidas y sin exito pasa del 1 %")
    if r:
        por.append(f"la participacion retiro {r} vendedores por la via del "
                   f"reposo: con el piso del vendedor marginal todo "
                   f"despachado cobra al menos su piso, y un retiro es un "
                   f"hallazgo (D67)")
    return codigo, (f"[D38] codigo de salida {codigo} porque "
                    + " y ".join(por)
                    + f"; {cifras}{retiros}. Todas las salidas ya estan "
                      "escritas; mira las lineas [D24], [D37], [D26], "
                      "[C-151], [D48] y [C-190] de este registro")


def main(use_real_data=False, full_horizon=False, run_analysis=False,
         analisis_ligero: bool = False,
         single_day: str = None, paper_meters: bool = False,
         include_c5: bool = False, out_dir: str = None,
         paso: float = 1.0, desde: str = None, hasta: str = None,
         metodo: str = "alternado", t_span_acoplado: float = 0.05,
         rtol_acoplado: float = 1e-6, horizonte_max_acoplado: float = 0.0,
         presupuesto_eval_acoplado: int = None,
         # H-85 / D45, resuelta el 2026-09-16: produccion arranca el acoplado
         # con el reparto factible. D47: y el criterio de parada mira solo el
         # precio mientras la campana `convergencia` no mida lo que cuesta
         # mirar tambien el reparto.
         arranque_acoplado: str = "factible",
         criterio_estacionario: str = "precio",
         tol_reparto: float = 0.01,
         # D48 a D52: las opciones de la via por reposo. Solo actuan con
         # metodo="reposo". El defecto de `metodo` de esta funcion NO cambia:
         # el de produccion con datos reales lo decide la linea de ordenes.
         modo_presupuesto: str = "sigma",
         sigma_nivel: float = None,
         regla_precio: str = "uniforme",
         # D63 a D65: el despacho por piso con el piso del vendedor marginal;
         # "merito" se admite como alias de "costo", con aviso.
         despacho_vendedores: str = "piso",
         # D49 / D50: la dinamica regularizada del acoplado, apagada por
         # defecto. Solo actua con metodo="acoplado".
         mu_entropia: float = 0.0,
         nivel_acoplado: str = "c136",
         # D68: las dos palancas del piso marginal en el acoplado, apagadas
         # por defecto. Solo actuan con metodo="acoplado".
         costo_vendedor: str = "lcoe",
         piso_juego: str = "minimo",
         # D71: la mu de la rama cuantal del reposo en las horas fragiles;
         # 0.0 la apaga. Solo actua con metodo="reposo".
         mu_cuantal: float = 1.0,
         # R2 (20-dic-2026): las condiciones de estado del paso 4b;
         # "simplificadas" (defecto) es la del canon. Solo actua con
         # metodo="reposo".
         condiciones_estado: str = "simplificadas",
         almacen: str = None,
         procesos: int = None,
         plazo_hora: float = 15.0,
         exencion_contribucion: bool = False,
         buyer_competition: str = "aggregate",
         excluir_agente: str = None,
         factor_generacion: float = 1.0, factor_demanda: float = 1.0,
         escala_agente: str = None, neto_cero: bool = False,
         factor_cv: float = 1.0,
         piso_mecanismo: str = "c1",
         # Revision r1 del articulo (AE-5 y AE-4, 2026-11-21), apagadas por
         # defecto: la esquina del factorial de los dos supuestos y el corte
         # del piso. Con "p2p" y "mes" el camino es el de siempre, bit a bit.
         esquina: str = "p2p", corte_piso: str = "mes",
         # B2 de la auditoria: el tope de iteraciones del corte iterado. 8 es
         # el de siempre; con un ciclo, N - 2 (N las iteraciones del ciclo)
         # da el otro estado del ciclo.
         max_iter_corte: int = 8):
    t_total_start = time.time()
    print("\n" + "█"*65)
    print("  TESIS: Validación Regulatoria de Mercados P2P en Colombia")
    print("  Brayan S. Lopez-Mendez — Udenar, 2026  [SIN DR]")
    print("█"*65)

    # ── 1. Cargar datos ──────────────────────────────────────────────────
    if use_real_data:
        from data.xm_data_loader import (
            MTEDataLoader, validate_load, print_validation_report,
            daily_profiles,
        )
        mte_root = os.environ.get(
            "MTE_ROOT",
            os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "MedicionesMTE_v3"),
        )
        print(f"\n[1/5] Cargando datos empíricos MTE...")
        demand_cfg = None
        if paper_meters:
            # CAL-36 (ADR-0036): escenario M3 sub-medidores (cobertura ~89%),
            # mismos medidores del paper CAL-28, pipeline de limpieza de tesis.
            from data.preprocessing import PAPER_METER_DEMAND_CONFIG
            demand_cfg = PAPER_METER_DEMAND_CONFIG
            print("    [CAL-36] Escenario M3 sub-medidores (paper meters): "
                  "demanda = circuito PV, no campus completo")
        loader = MTEDataLoader(mte_root, demand_config=demand_cfg)
        D_full, G_full, index_full = loader.load(verbose=True, paso=paso)
        # CAL-46: ventana acotada de la sonda. Recorta antes que nada mas para
        # que la tarifa, la bolsa y las etiquetas de mes salgan del mismo
        # horizonte que las series.
        if desde or hasta:
            from data.xm_data_loader import slice_horizon
            _d = desde or index_full[0].strftime("%Y-%m-%d")
            _h = hasta or (index_full[-1] + pd.Timedelta(hours=paso)
                           ).strftime("%Y-%m-%d")
            D_full, G_full, index_full = slice_horizon(
                D_full, G_full, index_full, _d, _h)
            print(f"    [CAL-46] Ventana {_d} -> {_h}: "
                  f"{D_full.shape[1]} pasos de {paso * 60:.0f} min")
        # Retirar un miembro de la comunidad, para medir que le pasa al resto
        # cuando el que mas excedente aporta se va. Se recorta aqui, antes de
        # que de estas series cuelguen el reparto, la tarifa y las cotas.
        if excluir_agente:
            _todos = ["Udenar", "Mariana", "UCC", "HUDN", "Cesmag"][
                :D_full.shape[0]]
            _fuera = [n.strip() for n in excluir_agente.split(",")
                      if n.strip()]
            _malos = [n for n in _fuera if n not in _todos]
            if _malos:
                raise SystemExit(
                    f"--excluir-agente: {_malos} no esta entre {_todos}")
            _quedan = [i for i, n in enumerate(_todos) if n not in _fuera]
            D_full, G_full = D_full[_quedan], G_full[_quedan]
            print(f"    [C-176] Comunidad reducida: sale {', '.join(_fuera)}; "
                  f"quedan {len(_quedan)} de {len(_todos)}")

        print_validation_report(validate_load(D_full, G_full, index_full))

        # CAL-47: la clase tarifaria se decide ANTES de armar nada, porque
        # de ella cuelgan el escalar comunitario y la matriz de liquidacion.
        if exencion_contribucion:
            from data.cedenar_tariff import aplicar_regimen_no_regulado
            aplicar_regimen_no_regulado(True)
            print("    [CAL-47] Las cinco como usuarios NO REGULADOS: la tabla "
                  "publicada es referencia, no su tarifa, y se lee la fila sin "
                  "contribucion; comparten costo unitario y por tanto techo")

        from scenarios.scenario_c4_creg101072 import compute_pde_weights
        from data.capacidad_instalada import capacidad_instalada
        N   = D_full.shape[0]
        # D5: el reparto del colectivo es igual para todas como base. Antes se
        # calculaba con la generacion media medida bajo un rotulo de
        # capacidad (H-71).
        pde = compute_pde_weights(np.ones(N), method="equal")

        agent_names = [n for n in ["Udenar", "Mariana", "UCC", "HUDN", "Cesmag"]
                       if not excluir_agente
                       or n not in [x.strip()
                                    for x in excluir_agente.split(",")]][:N]
        currency    = "COP"

        # Spec 4.11 (D10 a D12): el escalado controlado de la comunidad. Va
        # aqui, antes de que de estas series cuelguen la tarifa, las cotas,
        # los porcentajes y los casos del art. 20. El informe de validacion
        # de arriba describe la medicion, sin escalar, a proposito.
        from data.escalado import escala_comunidad, lee_escala_agente
        _por_agente = lee_escala_agente(escala_agente)
        D_full, G_full, factores_g = escala_comunidad(
            D_full, G_full, agent_names,
            factor_generacion=factor_generacion,
            factor_demanda=factor_demanda,
            generacion_por_agente=_por_agente, neto_cero=neto_cero)
        if (factor_generacion != 1.0 or factor_demanda != 1.0
                or _por_agente or neto_cero):
            print(f"    [C-180] Escalado: generacion "
                  f"x{np.round(factores_g, 3).tolist()}, demanda "
                  f"x{factor_demanda:.4g}")

        # Spec 4.11: la capacidad instalada real, 17,55 kWp por planta (H-67).
        # Decide el numeral del art. 25 y el caso del art. 20. Antes se pasaba
        # la generacion media como aproximacion.
        cap = capacidad_instalada(agent_names, factores_g)
        print(f"    [C-180] Capacidad instalada {np.round(cap, 1).tolist()} kW; "
              f"numeral 2 del art. 25 para "
              f"{[n for n, c in zip(agent_names, cap) if c > 100.0] or 'ninguna'}")

        # ── pi_gs Cedenar (CAL-9): matriz (N, T) mes a mes en C1-C4 ──────
        # El escalar `pi_gs_eff` y el vector `pi_gs_per_agent` se conservan
        # SOLO como diagnóstico informativo (resumen comunicacional del
        # promedio del horizonte) y para análisis auxiliares con escalar
        # (sensibilidad SA-3, sub-períodos, plot_c1_vs_c4). Lo que entra al
        # settlement de C1-C4 es `pi_gs_arg` (línea ~213 abajo): matriz
        # `(N, T)` vía `pi_gs_per_agent_hourly`. Ver §CAL-9 y ADR-0009.
        t_start_cal = index_full[0]
        t_end_cal   = index_full[-1] + pd.Timedelta(hours=1)
        demand_weights = D_full.mean(axis=1)
        pi_gs_eff = community_effective_pi_gs(
            agent_names, t_start_cal, t_end_cal, weights=demand_weights,
        )
        pi_gs_per_agent = effective_pi_gs_per_agent(
            agent_names, t_start_cal, t_end_cal,
        )
        grid_params = {**GRID_PARAMS_REAL, "pi_gs": pi_gs_eff}

        # Parámetro b calibrado por institución (Actividad 1.2)
        b_cal = get_b_for_real_data(N, agent_names)

        if single_day:
            from data.xm_data_loader import slice_horizon
            day_start = single_day
            day_end   = (pd.Timestamp(single_day) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            D, G, idx_day = slice_horizon(D_full, G_full, index_full,
                                          day_start, day_end)
            T = D.shape[1]
            month_labels = None   # período único para C1
            dow = pd.Timestamp(single_day).day_name()
            print(f"\n    Modo: DÍA ESPECÍFICO  {single_day} ({dow})  N={N}  T={T}h")
        elif full_horizon:
            D, G = D_full, G_full
            T    = D.shape[1]
            # Etiquetas de período de facturación (YYYYMM) para C1 (CREG 174)
            month_labels = np.array([ts.year * 100 + ts.month
                                     for ts in index_full], dtype=int)
            print(f"\n    Modo: COMPLETO  N={N}  T={T} pasos "
                  f"({T * paso / 24:.0f} días, paso {paso * 60:.0f} min)")
            n_periods = len(set(month_labels))
            print(f"    Períodos de facturación C1: {n_periods} meses")
        else:
            D, G = daily_profiles(D_full, G_full, index_full)
            T    = 24
            month_labels = None   # perfil promedio → un único período
            print(f"\n    Modo: PERFIL DIARIO PROMEDIO  N={N}  T=24h")
            print(f"    Basado en {D_full.shape[1]} horas reales")
            print(f"    Para horizonte completo: --full")

        # Precios de bolsa: real si hay CSV, sintético si no.
        # CAL-17 Sprint 1.1b (2026-05-02): se pasa t_start/t_end derivados
        # del index MTE para alinear pi_bolsa por fecha con D y G en los
        # modos --full y --day. Antes el cache se cargaba con default
        # t_start=2025-07-01 y los 6144 valores indexados [0..T-1] quedaban
        # desplazados ~88 dias respecto al horizonte MTE (abr-2025 a
        # dic-2025). Ver ADR-0017 post-script Sprint 1.1b.
        xm_csv = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "data", "xm_precios_bolsa.csv")
        if full_horizon:
            t_start_xm = index_full[0].strftime("%Y-%m-%d")
            t_end_xm = (index_full[-1]
                        + pd.Timedelta(hours=paso)).strftime("%Y-%m-%d")
            pi_bolsa = get_pi_bolsa(
                T,
                t_start=t_start_xm,
                t_end=t_end_xm,
                csv_path=xm_csv if os.path.exists(xm_csv) else None,
                scenario="2025_normal",
                dt=paso,          # CAL-46
            )
        elif single_day:
            t_start_xm = idx_day[0].strftime("%Y-%m-%d")
            t_end_xm = (idx_day[-1] + pd.Timedelta(hours=1)).strftime("%Y-%m-%d")
            pi_bolsa = get_pi_bolsa(
                T,
                t_start=t_start_xm,
                t_end=t_end_xm,
                csv_path=xm_csv if os.path.exists(xm_csv) else None,
                scenario="2025_normal",
            )
        else:
            # Modo perfil diario promedio (T=24): mantiene defaults para no
            # forzar alineacion fecha-a-fecha de un perfil agregado.
            pi_bolsa = get_pi_bolsa(
                T,
                csv_path=xm_csv if os.path.exists(xm_csv) else None,
                scenario="2025_normal",
            )
        cov = tariff_coverage(t_start_cal, t_end_cal)
        if cov["meses_faltantes"]:
            print(f"    AVISO: {len(cov['meses_faltantes'])} mes(es) sin "
                  f"PDF Cedenar, fallback {650:.0f} COP/kWh aplicado en: "
                  f"{', '.join(cov['meses_faltantes'])}")
        print(f"    PGS Cedenar — comunitario (informativo, NO entra al "
              f"settlement): {pi_gs_eff:.0f} COP/kWh  [legacy={PGS_COP:.0f}]")
        # CAL-9: lo que liquida es la matriz (N, T) mes a mes. Imprimimos
        # el rango por agente para evidenciar la variabilidad temporal.
        if full_horizon or single_day:
            idx_for_diag = index_full if full_horizon else idx_day
            tariff_matrix_diag = pi_gs_per_agent_hourly(agent_names, idx_for_diag)
            mode_tag = "matriz mes a mes (N×T)"
        else:
            # Perfil diario promedio: representa el promedio del horizonte → usar vector CAL-8
            tariff_matrix_diag = np.broadcast_to(
                pi_gs_per_agent[:, None], (N, T),
            )
            mode_tag = "vector CAL-8 (perfil diario, sin variabilidad mensual)"
        print(f"    PGS al settlement → {mode_tag}  "
              f"cobertura {len(cov['meses_cargados'])}/{len(cov['meses_horizonte'])} meses")
        print(f"      {'Institución':<10} {'Categoría':<10} {'NT':<4} "
              f"{'min':>5} {'max':>5} {'media':>6}  COP/kWh")
        for n, name in enumerate(agent_names):
            prof = INSTITUTION_PROFILE.get(name)
            cat  = prof.categoria if prof else "(sin perfil)"
            nt   = f"NT{prof.nivel_tension}" if prof else "—"
            row  = tariff_matrix_diag[n]
            print(f"      {name:<10} {cat:<10} {nt:<4} "
                  f"{row.min():>5.0f} {row.max():>5.0f} {row.mean():>6.0f}")
        # H-50: una serie de bolsa no numerica atraviesa la corrida entera sin
        # que nada falle y produce una tabla comparativa de valores no
        # numericos con codigo de salida cero. Paso el 2026-09-07 en modo dia,
        # porque el techo de la CREG 101 066 no tenia fila para ese mes y el
        # minimo lo propagaba. Se comprueba aqui, que es donde se sabe.
        _b = np.asarray(pi_bolsa, dtype=float)
        if not np.all(np.isfinite(_b)):
            raise ValueError(
                f"La serie de bolsa tiene {int(np.sum(~np.isfinite(_b)))} de "
                f"{_b.size} valores no numericos. Seguir produciria una tabla "
                f"de resultados no numericos con codigo de salida cero, que es "
                f"lo que hay que evitar. Ver H-50.")
        print(f"    PGB={pi_bolsa.mean():.0f} COP/kWh (promedio bolsa)")
        print(f"    b calibrado: {b_cal.round(0)}")

        prosumer_ids = list(range(N))
        consumer_ids = []

    else:
        print("\n[1/5] Datos sintéticos de validación (modelo base Sofía)...")
        G, D  = get_generation_profiles(), get_demand_profiles()
        p     = get_agent_params()
        pde   = get_pde_weights()
        T     = 24
        N, _  = D.shape
        grid_params  = GRID_PARAMS
        currency     = "$"
        agent_names  = [f"A{i+1}" for i in range(N)]
        b_cal        = np.array(p["b"])
        pi_bolsa     = np.full(T, PGB)
        pi_gs_per_agent = None    # sin Cedenar en modo sintético
        pi_gs_eff       = None    # sin escalar comunitario en modo sintético
        prosumer_ids = [0, 1, 2, 3]
        consumer_ids = [4, 5]
        cap          = np.array([3., 4., 3., 2., 0., 0.])
        month_labels = None   # período único (24h sintéticas)
        print(f"    N={N}  T={T}h  |  PGS={PGS} · PGB={PGB} (modelo base)")

    # ── 2. EMS P2P ───────────────────────────────────────────────────────
    print("\n[2/5] EMS P2P (RD + Stackelberg)...")
    t0   = time.time()

    # ── El techo por agente, que ahora entra AL JUEGO ─────────────────────
    # C-146 / H-45. Se arma aqui, antes del EMS, porque hasta el 2026-09-07
    # solo se construia mas abajo para los escenarios y la liquidacion: el
    # juego recibia un unico escalar comunitario. Esa asimetria dejaba a los
    # compradores del techo mas bajo pagando exactamente su techo, con ahorro
    # cero por construccion, en 109 de 200 horas de la frontera principal.
    #
    # Mas abajo se REUTILIZA en vez de recalcularse.
    if use_real_data:
        if full_horizon:
            pi_gs_arg = pi_gs_per_agent_hourly(agent_names, index_full)
        elif single_day:
            pi_gs_arg = pi_gs_per_agent_hourly(agent_names, idx_day)
        else:
            pi_gs_arg = pi_gs_per_agent           # (N,) — perfil diario
    else:
        pi_gs_arg = grid_params["pi_gs"]

    # ── Y el piso por vendedor, que tampoco llegaba ───────────────────────
    # H-49 / C-148. CAL-47 sustituyo las dos cotas escritas a mano por cotas
    # medidas. El techo llego, primero a la liquidacion y con C-146 al juego.
    # El piso NO: en la corrida valia 280 COP/kWh constante para los cinco
    # agentes y las 5.160 horas, que es justo la constante que CAL-47 venia a
    # sustituir. Nadie lo construia fuera de las sondas.
    #
    # Por la identidad de H-33, el excedente del mercado es el ancho de la
    # banda por la energia transada, de modo que con el techo corregido y el
    # piso no, la corrida canonica habria sobrestimado el excedente doce
    # veces en la frontera principal.
    #
    # El perfil diario promedio NO lo lleva, y con razon: el tramo de permuta
    # depende del mes y ese modo no tiene calendario. Ahi el piso sigue
    # siendo el escalar, y hay que declararlo donde se publique.
    pi_gb_agente = None
    # Revision r1 (AE-5 y AE-4): las dos opciones nuevas se rechazan en voz
    # alta en las combinaciones que no estan definidas. Con sus defectos no
    # entran en ningun `if` de abajo.
    cargo_comprador_m = None
    if esquina != "p2p" or corte_piso != "mes":
        # B1 de la auditoria (2026-11-21): la esquina solo1 transa mucho menos
        # que el mercado P2P, y el corte de su piso, calculado con el lado
        # corto entero (`residual_proporcional`), llega tarde. La unica
        # combinacion admitida es su punto fijo: --esquina solo1 --corte-piso
        # iterado. Las demas no estan definidas.
        if esquina != "p2p" and corte_piso != "mes" and not (
                esquina == "solo1" and corte_piso == "iterado"):
            raise SystemExit("--esquina y --corte-piso solo se combinan como "
                             "--esquina solo1 --corte-piso iterado (el punto "
                             "fijo del corte de esa esquina)")
        if piso_mecanismo != "c1":
            raise SystemExit("--esquina y --corte-piso solo van con "
                             "--piso-mecanismo c1")
        if not (use_real_data and (full_horizon or single_day)):
            raise SystemExit("--esquina y --corte-piso necesitan datos reales "
                             "con calendario (--full o --day): el corte hx "
                             "depende del mes")
        if metodo != "reposo":
            raise SystemExit("--esquina y --corte-piso estan definidas para la "
                             "via por reposo (--metodo reposo), la del canon")
    if use_real_data:
        idx_piso = index_full if full_horizon else (idx_day if single_day
                                                    else None)
        if idx_piso is not None:
            from core.opciones_externas import deduccion_art25, piso_mecanismo as _piso_mec
            from data.cedenar_tariff import cu_components_per_agent_hourly
            # D7: el componente de comercializar publicado por un factor, que
            # aproxima el «costo pactado» del no regulado; 1 es la base.
            cvm_m = cvm_per_agent_hourly(agent_names, idx_piso) * factor_cv
            _cu_p = cu_components_per_agent_hourly(agent_names, idx_piso)
            tolls_m = _cu_p["T"] + _cu_p["D"] + _cu_p["PR"] + _cu_p["R"]
            mes_m = pd.Series(idx_piso).dt.strftime("%Y-%m").to_numpy()
            # C-177: el corte hx se calcula sobre las series RESIDUALES, es
            # decir tras colocar dentro el lado corto de cada hora (lectura
            # comercial, D3), y lo que se cobra sobre la permuta lo decide la
            # capacidad instalada (art. 25, numerales 1 y 2). Cierra H-53.
            ded_m = deduccion_art25(cvm_m, tolls_m, cap)
            # 2026-10-05: --piso-mecanismo h1/h2 cambia el piso del vendedor
            # por la liquidacion del fondo de H1/H2 (cesion desde el corte y
            # cargo del intercambio); c1, el defecto, es piso_residual tal cual.
            # p2pcom: el fondo del P2P colectivo deduce con el caso del art. 20
            # sin la regla del 10 %: caso 1 (solo Cv) si la capacidad por
            # usuario del art. 18 no pasa de 100 kW y la suma de 1 MW; si no,
            # caso 2 (Cv mas los peajes).
            ded_fondo_m = None
            if piso_mecanismo == "p2pcom":
                from core.opciones_externas import LIMITE_AGPE_KW, LIMITE_NUMERAL_1_KW
                from scenarios.scenario_c4_creg101072 import capacidad_por_usuario_art18
                _cap = np.asarray(cap, dtype=float).reshape(-1)
                _caso2 = (capacidad_por_usuario_art18(_cap, _cap.size) > LIMITE_NUMERAL_1_KW
                          or float(_cap.sum()) > LIMITE_AGPE_KW)
                ded_fondo_m = cvm_m + (tolls_m if _caso2 else 0.0)
                print(f"    [P2Pcom] Piso del fondo igual: deduccion del caso "
                      f"{2 if _caso2 else 1} del art. 20 sin la regla del 10 %.")
            if esquina == "p2p":
                pi_gb_agente, en_permuta_m = _piso_mec(
                    G, D, np.asarray(pi_gs_arg, dtype=float), ded_m,
                    np.asarray(pi_bolsa, dtype=float), mes_m,
                    mecanismo=piso_mecanismo, capacidad_kw=cap,
                    deduccion_fondo=ded_fondo_m)
            else:
                # Revision r1 (AE-5): la esquina del factorial. El piso del
                # residual y el cargo del comprador (kappa*Cv + Theta con su
                # tarifa) de core/opciones_externas.piso_esquina.
                from core.opciones_externas import deduccion_caso2, piso_esquina
                ded4_m = deduccion_caso2(cvm_m, tolls_m)
                pi_gb_agente, en_permuta_m, cargo_comprador_m = piso_esquina(
                    esquina, G, D, np.asarray(pi_gs_arg, dtype=float), ded_m,
                    ded4_m, np.asarray(pi_bolsa, dtype=float), mes_m)
                print(f"    [R1] Esquina {esquina} del factorial de los dos "
                      f"supuestos (AE-5): "
                      + {"solo1": "residual por miembro; lo intercambiado "
                                  "paga kappa*Cv + Theta del comprador",
                         "solo2": "intercambio exento; residual al colectivo "
                                  "en el caso 2 con el PDE propio",
                         "ninguno": "lo intercambiado paga kappa*Cv + Theta "
                                    "del comprador; todo al colectivo en el "
                                    "caso 2"}[esquina]
                      + ". La hoja Resumen NO es esta esquina: se liquida "
                        "aparte sobre el almacen.")
            if piso_mecanismo != "c1":
                print(f"    [H2] Piso del vendedor con el mecanismo {piso_mecanismo}. "
                      f"Los escenarios de la hoja Resumen NO son ese mecanismo: "
                      f"se liquidan aparte sobre estos flujos (h2_exacto.py, "
                      f"p2pcom_exacto.py).")

    grid = GridParams(**grid_params,
                      pi_gs_agente=pi_gs_arg if use_real_data else None,
                      pi_gb_agente=pi_gb_agente)
    if cargo_comprador_m is not None:
        # Revision r1 (AE-5): solo en las esquinas sin el supuesto 2.
        grid.cargo_comprador = cargo_comprador_m
    # D68: el costo del vendedor por su alternativa necesita el piso medido de
    # CADA vendedor, que es la matriz `pi_gb_agente`. Aqui ya se sabe si la
    # corrida la trae, cosa que `SolverParams` no puede saber al construirse.
    # Se rechaza en voz alta antes de resolver ninguna hora: sin esta compuerta
    # la corrida arrancaba, cargaba los datos y moria hora por hora con la
    # excepcion del acoplado (C-190), y salia con el codigo 3 de D38 despues de
    # haber gastado el horizonte entero. Ese camino por hora SE CONSERVA como
    # red, para quien arme la tupla del trabajador a mano.
    if costo_vendedor == "alternativa" and metodo == "acoplado" \
            and pi_gb_agente is None:
        raise ValueError(
            "--costo-vendedor alternativa necesita el piso medido de cada "
            "vendedor (la matriz pi_gb_agente), y esta corrida no lo tiene: "
            "solo lo traen las corridas CON CALENDARIO, es decir --data real "
            "con --full o con --day. Sin esa matriz la via acoplada no tiene "
            "con que sustituir el costo nivelado b_j (D64, D68)")
    if use_real_data:
        _t = np.atleast_2d(np.asarray(pi_gs_arg, dtype=float))
        print(f"    [C-146] El juego usa el techo de cada agente: "
              f"{np.min(_t):.1f} a {np.max(_t):.1f} COP/kWh entre agentes")
        if pi_gb_agente is None:
            print(f"    [H-49] El piso sigue siendo el escalar "
                  f"{grid_params['pi_gb']:.1f}: el perfil diario no tiene "
                  f"calendario y el tramo de permuta depende del mes")
        else:
            # C-153: el rango se mide sobre las horas en que el agente es
            # VENDEDOR de verdad, no sobre la matriz entera. Fuera de esas
            # horas la matriz guarda un valor latente que no es el piso de
            # nadie. Sobre el horizonte de la frontera principal la matriz
            # entera va de 97,9 a 898,0 COP/kWh, con el maximo por encima de
            # todos los techos, porque recoge el precio de bolsa de horas
            # nocturnas sin excedente; las horas-vendedor van de 103,7 a
            # 714,1, que son los dos tramos de verdad.
            _p = np.asarray(pi_gb_agente, dtype=float)
            _vende = np.maximum(G - D, 0.0) > 1e-9
            if _vende.any():
                _pv = _p[_vende]
                print(f"    [C-148] El juego usa el piso medido de cada "
                      f"vendedor: {np.min(_pv):.1f} a {np.max(_pv):.1f} "
                      f"COP/kWh en las {int(_vende.sum())} horas-vendedor "
                      f"(antes: {grid_params['pi_gb']:.1f} constante)")
            else:
                print(f"    [C-148] Ninguna hora con vendedor; el piso "
                      f"medido no llega a actuar")
            # C-177: el corte hx de cada vendedor se calcula sobre las series
            # RESIDUALES, es decir tras colocar dentro el excedente que la
            # comunidad ya coloco (excedente menos lo vendido dentro, deficit
            # menos lo comprado dentro; lectura comercial, D3). La deduccion
            # sobre lo permutado sigue la capacidad instalada (art. 25,
            # numerales 1 y 2). Cierra H-53.
            _en_b = int(np.sum(_vende & ~en_permuta_m))
            print(f"    [C-177] El corte hx se evalua sobre el excedente "
                  f"residual (H-53 cerrado); {_en_b} horas-vendedor caen en "
                  f"bolsa por esa cuenta")

    # CAL-32 (apendice 2026-05-06b): c_j=0 para PV puro en modo --data real.
    # Equilibrio invariante en c_j (verificado por scripts/demo_invariancia_c_lambda.py).
    # Modo sintetico mantiene C=zeros(6) de Bienestar6p.py (golden test).
    agents = AgentParams(
        N=N, a=np.zeros(N) if use_real_data else np.array(p["a"]),
        b=b_cal if use_real_data else np.array(p["b"]),
        c=np.zeros(N) if use_real_data else np.array(p["c"]),
        lam=np.full(N, 100.0), theta=np.full(N, 0.5), etha=np.full(N, 0.1),
    ) if use_real_data else AgentParams(**p)
    # CAL-32 y D48: el reposo no admite costo cuadratico; se rechaza antes de
    # resolver ninguna hora, en voz alta.
    _error_a = error_costo_cuadratico(metodo, agents.a)
    if _error_a:
        raise ValueError(_error_a)

    solver = SolverParams(tau=0.001, t_span=(0.0, 0.005),
                          n_points=150, stackelberg_iters=2, parallel=True,
                          metodo=metodo, t_span_acoplado=t_span_acoplado,
                          # D35: la sonda de H-79 aprieta esta tolerancia si
                          # esa es la palanca que decide. 1e-6 (defecto) es
                          # identica a la de hoy.
                          rtol_acoplado=rtol_acoplado,
                          # D26: la sonda de H-79 activa la parada por
                          # estacionario si esa es la palanca que decide. 0
                          # (defecto) la desactiva: una sola resolucion.
                          horizonte_max_acoplado=(horizonte_max_acoplado
                                                  if horizonte_max_acoplado
                                                  else None),
                          # D36: el presupuesto de evaluaciones de esa
                          # parada; None es la constante del motor. Sin la
                          # parada activa no actua.
                          presupuesto_eval_acoplado=presupuesto_eval_acoplado,
                          # H-85 / D45: el arranque del acoplado. "factible"
                          # es el defecto de produccion desde el 2026-09-16.
                          arranque_acoplado=arranque_acoplado,
                          # D47: que mira el criterio de parada por
                          # estacionario, y con que umbral el reparto.
                          criterio_estacionario=criterio_estacionario,
                          tol_reparto=tol_reparto,
                          # D48 a D52: la via por reposo; inertes en las
                          # otras dos. `SolverParams` las valida al construir.
                          modo_presupuesto=modo_presupuesto,
                          sigma_nivel=sigma_nivel,
                          regla_precio=regla_precio,
                          despacho_vendedores=despacho_vendedores,
                          # D49 / D50: la dinamica regularizada del acoplado;
                          # inerte en las otras vias. `SolverParams` la valida.
                          mu_entropia=mu_entropia,
                          nivel_acoplado=nivel_acoplado,
                          # D68: las dos palancas del piso marginal del
                          # acoplado; inertes en las otras vias.
                          costo_vendedor=costo_vendedor,
                          piso_juego=piso_juego,
                          # D71: la rama cuantal del reposo; inerte en las
                          # otras vias. `SolverParams` la valida.
                          mu_cuantal=mu_cuantal,
                          # R2: las condiciones de estado del reposo; inertes
                          # en las otras vias. `SolverParams` las valida.
                          condiciones_estado=condiciones_estado,
                          buyer_competition=buyer_competition,   # CAL-49
                          # C-161: con almacen, cada hora conserva su
                          # trayectoria con multiplicadores en vez de tirarla.
                          guarda_trayectorias=bool(almacen),
                          # C-169: cuantos procesos abre el mercado. Con None
                          # se toman todos los nucleos UTILES, que no son los
                          # que la maquina declara sino los que la afinidad
                          # permite. La variable del entorno la pone el
                          # lanzador del servidor.
                          procesos=procesos,
                          # D24: plazo por hora del mercado, en minutos desde
                          # la linea de ordenes; 0 o None lo desactiva.
                          plazo_hora_s=(plazo_hora * 60.0 if plazo_hora
                                        else None))
    if metodo == "acoplado":
        print(f"    [CAL-48] Mercado resuelto ACOPLADO (horizonte "
              f"{t_span_acoplado}), como JoinFinal.m; no por alternancia")
        if rtol_acoplado != 1e-6:
            print(f"    [D35] Tolerancia relativa del acoplado: "
                  f"{rtol_acoplado:g} (defecto 1e-6)")
        if solver.horizonte_max_acoplado is not None:
            from core.ems_p2p import PRESUPUESTO_EVAL_ACOPLADO
            _pres = (PRESUPUESTO_EVAL_ACOPLADO
                     if solver.presupuesto_eval_acoplado is None
                     else solver.presupuesto_eval_acoplado)
            print(f"    [D26] Parada por estacionario activa: dobla el "
                  f"horizonte hasta {solver.horizonte_max_acoplado:g}, con "
                  f"un presupuesto de {_pres} evaluaciones del integrador "
                  f"por hora (D36)")
        if solver.arranque_acoplado == "factible":
            print("    [D45] Arranque factible del acoplado (defecto desde el "
                  "2026-09-16): la oferta de cada vendedor se reparte en "
                  "proporcion al deficit de cada comprador, sin que ninguno "
                  "arranque con mas de lo que necesita (H-85, H-86). Es un "
                  "apartamiento declarado de JoinFinal.m, que reparte a "
                  "partes iguales y cae en horas simetricas de las que la "
                  "dinamica no sale")
        else:
            print("    [D45] Arranque del modelo base (a partes iguales, como "
                  "JoinFinal.m), pedido expresamente; el defecto de "
                  "produccion es el factible")
        if solver.criterio_estacionario == "precio_y_reparto":
            print("    [D47] Criterio de parada sobre el PRECIO Y EL REPARTO: "
                  "una hora es estacionaria solo si ademas la mayor pareja "
                  f"mueve menos del {solver.tol_reparto:g} de la energia "
                  "transada en el ultimo decimo (H-86). El defecto mira solo "
                  "el precio, y deja horas cuyo reparto sigue en marcha")
        _linea_d49 = linea_dinamica_regularizada(solver)
        if _linea_d49:
            print(f"    [D49] {_linea_d49}")
        _linea_d68 = linea_palancas_del_piso(solver)
        if _linea_d68:
            print(f"    [D68] {_linea_d68}")
    if metodo == "reposo":
        print(f"    [D48] {linea_inicio_reposo(solver)}")
    _plazo_txt = f"{plazo_hora:g} min" if plazo_hora else "sin plazo"
    print(f"    [D24] Plazo por hora del mercado: {_plazo_txt} (desde que la "
          f"hora empieza a correr; la vencida queda sin resolver)")
    ems    = EMSP2P(agents, grid, solver)
    if corte_piso == "mes":
        p2p_results, G_klim, D_star = ems.run(D, G)
    else:
        # Revision r1 (AE-4): el corte del piso con lo que se sabe en cada
        # hora (core/corte_secuencial.py). El piso que de verdad se uso pasa a
        # la rejilla y a `pi_gb_agente`, para que el almacen y el resumen lo
        # registren.
        from core.corte_secuencial import resuelve_iterado, resuelve_secuencial
        _cu_c = np.asarray(pi_gs_arg, dtype=float)
        _t_c = time.time()
        if corte_piso == "iterado":
            p2p_results, G_klim, D_star, pi_gb_agente, _hist = resuelve_iterado(
                ems, D, G, _cu_c, ded_m, np.asarray(pi_bolsa, dtype=float),
                mes_m, en_permuta_m, max_iter=max_iter_corte)
            _ult = _hist[-1] if _hist else {}
            print(f"    [R1] Corte iterado (AE-4): {len(_hist)} iteraciones; "
                  f"horas-vendedor que cambian de marca por iteracion: "
                  f"{[h['cambian'] for h in _hist]}; "
                  + ("convergio" if _ult.get("convergio") else
                     f"CICLO entre dos estados: el almacen guarda el ultimo; el "
                     f"otro sale con --max-iter-corte {max(len(_hist) - 2, 0)}; "
                     f"no converge y no se cita como punto fijo" if
                     _ult.get("ciclo") else
                     f"NO convergio en el tope de {max_iter_corte} iteraciones"))
        else:
            from core.market_prep import compute_generation_limit as _cgl
            p2p_results, pi_gb_agente, _marcas, _seg = resuelve_secuencial(
                ems, D, G, _cu_c, ded_m, np.asarray(pi_bolsa, dtype=float),
                mes_m, regla=corte_piso, procesos=procesos,
                plazo_hora_s=solver.plazo_hora_s)
            G_klim = np.zeros_like(np.asarray(G, dtype=float))
            for _k in range(G.shape[1]):
                G_klim[:, _k] = _cgl(G[:, _k], agents.a, agents.b, agents.c,
                                     _cu_c[:, _k])
            D_star = np.asarray(D, dtype=float)
            _vende_c = np.maximum(G - D, 0.0) > 1e-9
            print(f"    [R1] Corte {corte_piso} (AE-4): {len(_seg)} meses en "
                  f"cadena, {max(_seg):.2f} s el mas largo; horas-vendedor con "
                  f"piso en bolsa: {int(np.sum(_vende_c & ~_marcas))} "
                  f"(con el corte del mes: "
                  f"{int(np.sum(_vende_c & ~en_permuta_m))})")
        grid.pi_gb_agente = pi_gb_agente
        print(f"    [R1] Mercado con el corte {corte_piso}: "
              f"{time.time() - _t_c:.1f} s")
    # D24: el motor ya lista las horas vencidas; aqui se dice que les pasa.
    # Solo las del plazo, no cualquier motivo: una hora con excepcion (mas
    # abajo) tambien trae `motivo` no vacio y no vencio ningun plazo.
    _vencidas = [r.k for r in p2p_results
                if getattr(r, "motivo", "").startswith("vencio el plazo")]
    if _vencidas:
        print(f"    [D24] {len(_vencidas)} de {len(p2p_results)} horas sin "
              f"resolver por el plazo por hora: la liquidacion las trata "
              f"como horas sin mercado"
              + ("; el almacen las anota con su motivo" if almacen else ""))
    # C-190: fallar en voz alta. Antes una hora que reventaba el acoplado
    # volvia "sin mercado" sin dejar rastro; ahora trae su `motivo` con la
    # excepcion, y aqui se cuenta en voz alta, sin tumbar la corrida. Con
    # cero horas asi, esta linea no aparece y la salida no cambia.
    _excepciones = [r for r in p2p_results
                   if getattr(r, "motivo", "").startswith("excepcion")]
    if _excepciones:
        print(f"    [C-190] {len(_excepciones)} de {len(p2p_results)} horas "
              f"terminaron con excepcion (no silenciosa); las primeras "
              f"{min(5, len(_excepciones))}:")
        for r in _excepciones[:5]:
            print(f"        hora {r.k}: {r.motivo}")
    # D37: la hora cuya primera vuelta del integrador no termino con exito
    # queda sin mercado, como antes, pero ahora con su motivo, y aqui se
    # cuenta. Con cero horas asi, la linea no aparece.
    _sin_exito = [r for r in p2p_results
                  if getattr(r, "motivo", "").startswith("integrador sin exito")]
    if _sin_exito:
        print(f"    [D37] {len(_sin_exito)} de {len(p2p_results)} horas sin "
              f"mercado porque la primera vuelta del integrador no termino "
              f"con exito; las primeras {min(5, len(_sin_exito))}: "
              + ", ".join(str(r.k) for r in _sin_exito[:5]))
    # D26: el resumen solo sale si la parada por estacionario esta activa;
    # con los valores por defecto la salida de la corrida no cambia en nada.
    if solver.horizonte_max_acoplado is not None:
        from collections import Counter
        _cuenta = Counter(round(float(r.horizonte_usado), 6)
                          for r in p2p_results if r.P_star is not None)
        if _cuenta:
            _resumen = ", ".join(f"{h:g}: {n}"
                                 for h, n in sorted(_cuenta.items()))
            print(f"    [D26] Horas por horizonte usado: {_resumen}")
        # D36/D37: y por que paro cada hora con mercado. Los cuatro motivos
        # salen siempre, tambien en cero, para que el registro diga que se
        # miraron; cualquier otro valor se lista aparte, porque no deberia
        # aparecer con la parada activa.
        _paradas = Counter(getattr(r, "parada_acoplado", "")
                           for r in p2p_results if r.P_star is not None)
        if _paradas:
            _motivos = ("estacionario", "tope", "presupuesto", "fallo_vuelta")
            _txt = ", ".join(f"{m}: {_paradas.get(m, 0)}" for m in _motivos)
            _otros = sorted((m or "sin anotar", n) for m, n in _paradas.items()
                            if m not in _motivos)
            if _otros:
                _txt += "; ademas " + ", ".join(f"{m}: {n}" for m, n in _otros)
            print(f"    [D26] Horas con mercado por motivo de parada: {_txt}")
        # D47 (H-86): y cuantas de esas horas pararon con el REPARTO todavia
        # moviendose. Con el criterio "precio" son las que el criterio de hoy
        # no ve; con "precio_y_reparto" solo pueden serlo las que paran por
        # tope, presupuesto o vuelta fallida. Sale siempre que la parada este
        # activa, tambien en cero, para que el registro diga que se miro.
        _con_mercado = [r for r in p2p_results if r.P_star is not None]
        _movidas = [r for r in _con_mercado
                    if float(getattr(r, "residuo_reparto", 0.0))
                    > solver.tol_reparto]
        print(f"    [D26] Horas con mercado cuyo reparto seguia moviendose al "
              f"parar (residuo del reparto sobre {solver.tol_reparto:g}): "
              f"{len(_movidas)} de {len(_con_mercado)} (D47)")

    # ── El almacen de la corrida (C-161) ─────────────────────────────────
    # Todo lo que hasta hoy se tiraba: los retirados por hora, el piso y el
    # techo de cada agente, el estado del integrador, los pares de energia
    # casi nula que el desglose descarta, y la trayectoria entera de cada
    # hora con sus multiplicadores. Sin esto, ninguna figura de convergencia
    # puede dibujarse sin volver a simular.
    alm = None
    if almacen:
        from core.almacen import Almacen
        if metodo == "reposo":
            print("    [C-161] AVISO: la via por reposo no integra nada y no "
                  "produce trayectorias; se llenan las tablas de horas, "
                  "flujos, agentes y escenarios, con el regimen, el "
                  "presupuesto, los precios del reposo y las cotas (D48)")
        elif metodo != "acoplado":
            print(f"    [C-161] AVISO: el almacen guarda trayectorias y la "
                  f"via alternada no las produce; solo se llenaran las "
                  f"tablas de horas y flujos")
        idx_alm = (index_full if full_horizon
                   else idx_day if single_day else None)
        alm = Almacen(almacen,
                      cobertura=("m3" if paper_meters else "m1"),
                      inicio=(str(idx_alm[0].date()) if idx_alm is not None
                              else "2025-04-04"),
                      paso_horas=float(paso))
        if cargo_comprador_m is not None:
            # Revision r1 (AE-5): el cargo de la esquina, junto al almacen,
            # para la liquidacion de la esquina y la compuerta de salida.
            os.makedirs(almacen, exist_ok=True)
            np.save(os.path.join(almacen, "cargo_comprador.npy"),
                    np.asarray(cargo_comprador_m, dtype=float))
        te_m = (None if not use_real_data
                else np.atleast_2d(np.asarray(pi_gs_arg, dtype=float)))
        _piso_m = (None if pi_gb_agente is None
                   else np.asarray(pi_gb_agente, dtype=float))
        # D36: con la parada por estacionario activa, y solo entonces para no
        # tocar la tabla por defecto, cada hora resuelta lleva el horizonte de
        # la vuelta que se conservo y por que paro. El almacen no tiene
        # esquema fijo (cada parte es un DataFrame y el lector las concatena),
        # de modo que son dos columnas mas que solo aparecen en ese caso.
        _con_parada = solver.horizonte_max_acoplado is not None
        for r in p2p_results:
            k = int(r.k)
            # C-166: la tabla de agentes se llena SIEMPRE, tambien en las
            # horas sin mercado. Una institucion que esa hora no transo sigue
            # comprandole a la red, y la liquidacion tiene que verlo.
            if te_m is not None and _piso_m is not None:
                _te_k = (te_m[:, k] if te_m.shape[0] > 1
                         else np.full(len(agent_names), float(te_m[0, k])))
                _P = (np.asarray(r.P_star, dtype=float)
                      if r.P_star is not None else None)
                _cp = np.zeros(len(agent_names))
                _vp = np.zeros(len(agent_names))
                if _P is not None and r.seller_ids and r.buyer_ids:
                    for _a, _j in enumerate(r.seller_ids):
                        _vp[_j] = float(_P[_a, :].sum())
                    for _b, _i in enumerate(r.buyer_ids):
                        _cp[_i] = float(_P[:, _b].sum())
                alm.anota_agentes(
                    k, agent_names, D[:, k], G_klim[:, k], _te_k,
                    _piso_m[:, k], sids=r.seller_ids or (),
                    bids=r.buyer_ids or (),
                    retirados=getattr(r, "retirados", ()) or (),
                    compra_p2p=_cp, vende_p2p=_vp,
                    # D24 (tarea 18, fix1, C.7): en la hora vencida, quien
                    # tenia excedente o deficit sale «sin resolver».
                    motivo=getattr(r, "motivo", "") or "")
            # D24: la hora que el motor dejo sin resolver llega sin ids, y la
            # comprobacion siguiente la anotaria como «sin mercado esa hora»,
            # que es otro motivo. Se anota antes con el suyo.
            if getattr(r, "motivo", ""):
                alm.sin_resolver(k, r.motivo)
                continue
            if not r.seller_ids or not r.buyer_ids:
                alm.sin_resolver(k, "sin mercado esa hora")
                continue
            # D48 y D61: la hora que la via por reposo resolvio SIN mercado
            # (sin ganancia posible: el piso de todos los vendedores sobre el
            # techo de todos los compradores). Tiene vendedores y compradores,
            # y sin esta rama caeria en la anotacion de abajo con `P_star`
            # vacio, que la guarda de C-160 anotaria como «solucion no
            # finita». Se anota como sin mercado, con su causa en `regimen`.
            # Solo la via por reposo llena `regimen`: las otras no cambian.
            if r.P_star is None and getattr(r, "regimen", ""):
                alm.anota_hora(k, resuelta=False,
                               motivo="sin mercado esa hora",
                               **columnas_reposo(r, agent_names))
                continue
            P = np.asarray(r.P_star, dtype=float)
            pi = np.asarray(r.pi_star, dtype=float)
            alm.anota_hora(
                k, resuelta=True, vendedores=len(r.seller_ids),
                compradores=len(r.buyer_ids), retirados=len(r.retirados),
                volumen=float(np.sum(P)),
                precio_medio=float(np.mean(pi)) if pi.size else float("nan"),
                iteraciones=int(r.iters_used),
                residuo=float(r.norm_rel_final),
                # D47 (H-86): el residuo del REPARTO viaja junto al del
                # precio, siempre. Es lo que permite censar despues cuantas
                # horas quedaron con la energia todavia cambiando de manos,
                # sin volver a resolver la corrida.
                residuo_reparto=float(getattr(r, "residuo_reparto", 0.0)),
                # D47: y lo que costo la hora, al lado de sus residuos. Es lo
                # que la campana de convergencia tiene que poner en la balanza
                # para decidir el horizonte, y sin esto no se puede leer sin
                # volver a correr. Los segundos son tiempo de PARED con `PROCS`
                # horas a la vez, no tiempo de procesador ni el costo de una
                # hora sola (ver el campo en `HourlyResult`); la cifra que no
                # depende de la maquina es `evaluaciones`. Solo se escriben en
                # las horas resueltas: la que no resuelve pasa por
                # `sin_resolver`, que anota el motivo y nada mas.
                segundos=float(getattr(r, "segundos", 0.0)),
                evaluaciones=int(getattr(r, "evaluaciones", 0)),
                W_vendedor=float(r.Wj_total), W_comprador=float(r.Wi_total),
                SC=float(r.SC), SS=float(r.SS), equidad=float(r.IE),
                reparto_comprador=float(r.PS),
                reparto_vendedor=float(r.PSR),
                **(dict(horizonte_usado=float(r.horizonte_usado),
                        parada_acoplado=str(r.parada_acoplado))
                   if _con_parada else {}),
                # D48: el regimen, el presupuesto, los precios y las cotas
                # del reposo. Se escriben en TODAS las vias, con los valores
                # neutros del resultado de la hora en las otras dos, para que
                # el esquema de la tabla no dependa de la via.
                **columnas_reposo(r, agent_names))
            alm.anota_flujos(
                k, P, pi, r.seller_ids, r.buyer_ids, agent_names,
                # Revision r1 (AE-5): con cargo del comprador, el techo del
                # flujo es el que vio el juego (tarifa menos cargo), para que
                # las identidades de la compuerta de salida se lean igual; la
                # tabla de agentes conserva la tarifa bruta.
                techo_i=(None if te_m is None or te_m.shape[0] == 1
                         else te_m[r.buyer_ids, k] if cargo_comprador_m is None
                         else te_m[r.buyer_ids, k]
                         - cargo_comprador_m[r.buyer_ids, k]),
                piso_j=(None if pi_gb_agente is None
                        else np.asarray(pi_gb_agente,
                                        dtype=float)[r.seller_ids, k]),
                # D48: el precio del reposo (pago segun puja) de cada
                # comprador, junto al liquidado; 0.0 en las otras vias.
                pi_reposo=getattr(r, "pi_reposo", None))
            if getattr(r, "tr", None) is not None:
                alm.anota_trayectoria(k, r.tr, r.seller_ids, r.buyer_ids,
                                      agent_names)
        # C-165: el almacen NO se cierra aqui. Le falta la cuarta tabla, la de
        # los escenarios regulatorios, y esa se llena mas abajo porque la
        # comparacion todavia no ha corrido. Cerrarlo aqui era la razon por la
        # que esa tabla llevaba dias declarada y vacia.

    # C-151: la restriccion de participacion tiene que VERSE. Retira
    # vendedores y con ellos su energia, y una corrida que lo hiciera en
    # silencio seria justo el tipo de cambio invisible que este proyecto
    # lleva un dia entero persiguiendo.
    _ret = sum(len(getattr(r, "retirados", []) or []) for r in p2p_results)
    if _ret:
        _hr = sum(1 for r in p2p_results if getattr(r, "retirados", None))
        _act = sum(1 for r in p2p_results if r.P_star is not None)
        print(f"    [C-151] Participacion: {_ret} retiros de vendedor en "
              f"{_hr} de {_act} horas con mercado. Un vendedor se retira "
              f"cuando el mercado le paga menos que su alternativa de red "
              f"por el conjunto de lo que coloca")
    elif getattr(grid, "pi_gb_agente", None) is not None:
        print(f"    [C-151] Participacion: ningun retiro; el mercado bate la "
              f"alternativa de red de todos los vendedores en todas las horas")
    # D48: el cierre del mercado por reposo. Los regimenes salen todos, tambien
    # en cero, para que el registro diga que se miraron; la energia al techo,
    # al piso y en horas de un solo comprador es la que D54 y la seccion 9 de
    # la especificacion piden censar.
    if metodo == "reposo":
        print(f"    [D48] " + linea_resumen_reposo(
            resumen_reposo(p2p_results,
                           (pi_gs_arg if cargo_comprador_m is None else
                            np.asarray(pi_gs_arg, dtype=float)
                            - cargo_comprador_m), dt=paso,
                           # el piso de cada vendedor, el mismo que recibe
                           # el juego; sin matriz, el escalar de siempre
                           piso=(pi_gb_agente if pi_gb_agente is not None
                                 else grid_params["pi_gb"]))))

    # Reportar impacto del DR (solo si hay flexibilidad activa)
    dr_active = np.any(agents.alpha > 1e-9)
    if dr_active:
        from core.dr_program import dr_impact_report
        dr_rep = dr_impact_report(D, D_star, G_klim, agent_names)
        print(f"    DR activo: {dr_rep['shift_total_kwh']:.3f} kWh desplazados "
              f"({dr_rep['shift_pct']:.2f}% demanda)  "
              f"SC: {dr_rep['sc_before']:.3f}→{dr_rep['sc_after']:.3f}  "
              f"SS: {dr_rep['ss_before']:.3f}→{dr_rep['ss_after']:.3f}")
        # Usar D_star para los escenarios comparativos
        D = D_star
    t_p2p = time.time() - t0

    active = [r for r in p2p_results
              if r.P_star is not None and np.sum(r.P_star) > 1e-4]
    kwh    = sum(float(np.sum(r.P_star)) for r in active)
    print(f"    {t_p2p:.1f}s | horas mercado: {len(active)}/{T} | {kwh:.2f} kWh P2P")

    # ── 3. Escenarios C1–C4 ──────────────────────────────────────────────
    print("\n[3/5] Escenarios regulatorios C1–C4...")
    # CAL-9: con datos reales pi_gs es una matriz (N, T) mes a mes (CU
    # Cedenar temporal). Modos single_day y full_horizon llevan la
    # variabilidad mensual real; perfil diario usa el vector (N,) del CAL-8
    # porque representa el promedio del horizonte (sin variabilidad mensual).
    #
    # C-146: `pi_gs_arg` YA SE ARMO arriba, antes del EMS, porque desde el
    # 2026-09-07 el juego tambien lo necesita y no solo la liquidacion. Aqui
    # solo se reutiliza; recalcularlo daria lo mismo y costaria de mas.

    # CAL-10b.2: componente C = Cvm,i,j puro de CREG 119/2007 (literalidad
    # CREG 174 art. 25), leído desde tarifas_cedenar_mensual.csv.
    # Solo aplicable cuando el horizonte tiene timestamps reales (full /
    # single_day). Perfil diario y caso sintético usan "auto" (proporcional
    # ≈ 13.85 % de pi_gs) porque no hay calendario mensual asociado.
    if use_real_data and full_horizon:
        component_c_arg = cvm_per_agent_hourly(agent_names, index_full)
    elif use_real_data and single_day:
        component_c_arg = cvm_per_agent_hourly(agent_names, idx_day)
    else:
        component_c_arg = "auto"

    # D7: el mismo factor sobre Cv en la autogeneracion individual, el
    # colectivo, el residual del mercado y el del contrato. No toca la tarifa
    # (el techo) ni la tasa de la autogeneracion remota: se declara.
    if factor_cv != 1.0:
        if not isinstance(component_c_arg, np.ndarray):
            raise SystemExit("--factor-cv necesita datos reales con calendario "
                             "(--full o --day): con el modo 'auto' no hay Cv "
                             "publicado que escalar")
        component_c_arg = component_c_arg * factor_cv
        print(f"    [D7] Componente de comercializar x{factor_cv:g} en el piso, "
              f"C1, C4, el residual del mercado y el del contrato")

    if isinstance(component_c_arg, np.ndarray):
        c_source = "C = Cvm,i,j real desde CSV Cedenar (CREG 119/2007 art. 11)"
    else:
        c_source = "C ≈ 13.85 % proporcional al CU (modo auto)"
    print(f"    [CAL-10b.2] C1 (CREG 174/2021 art. 25): permuta a "
          f"(pi_gs - Cvm), excedentes a bolsa horaria post-cruce mensual; "
          f"{c_source}.")

    # CAL-13 (ADR-0013): rango negociable + ahorro de comercialización
    # = G + Cvm + COT, para C2 (PPA bilateral con comunidad como usuario
    # no-regulado agregado bajo Ley 143/1994 + CREG 086/1996 + CREG 174/2021
    # art. 23 num. 2 lit. a; el numeral 2 es el de FNCER, que es el caso de las
    # cinco). El usuario no-regulado se ahorra Cvm + COT
    # (margen del comercializador minorista) además de poder negociar G.
    # Origen: columnas Gm + Cvm + COT del CSV Cedenar (PDFs CEDENAR).
    if use_real_data and full_horizon:
        pi_G_arg = g_plus_commercialization_per_agent_hourly(
            agent_names, index_full)
    elif use_real_data and single_day:
        pi_G_arg = g_plus_commercialization_per_agent_hourly(
            agent_names, idx_day)
    elif use_real_data:
        # Perfil diario: vector (N,) promedio horizonte (mismo patrón que pi_gs).
        # G+Cvm+COT constantes dentro del mes → promedio por agente.
        pi_G_full = g_plus_commercialization_per_agent_hourly(
            agent_names, index_full)
        pi_G_arg  = pi_G_full.mean(axis=1)
    else:
        # Caso sintético: G+Cvm+COT aproximado como pi_bolsa·1.5 (proxy).
        # No hay CSV mensual asociado al caso sintético.
        pi_G_arg = float(np.mean(pi_bolsa)) * 1.5

    if isinstance(pi_G_arg, np.ndarray):
        if pi_G_arg.ndim == 2:
            pi_G_msg = (f"matriz (N={pi_G_arg.shape[0]}, T={pi_G_arg.shape[1]}) "
                        f"mes a mes desde Cedenar PDFs")
        else:
            pi_G_msg = f"vector (N={pi_G_arg.shape[0]}) promedio horizonte"
    else:
        pi_G_msg = f"escalar {pi_G_arg:.1f} COP/kWh (proxy 1.5·pi_bolsa)"
    print(f"    [CAL-13] C2 (Ley 143/1994 art. 41 + CREG 086/1996 + "
          f"CREG 174/2021 art. 23 num. 2 lit. a): comunidad MTE como usuario "
          f"no-regulado agregado; savings_cons sobre (G+Cvm+COT); "
          f"rango negociable = {pi_G_msg}.")

    # ── CAL-16 (ADR-0016): descomposición regulatoria del ahorro en C2 ──
    # En lugar del agregado pi_G = G+Cvm+COT, C2 ahora calcula:
    #   savings = E_PPA × [(G − π_ppa) + Cvm + α·COT − MEM_costs]
    # con α=1.0 default y MEM_costs = FAZNI + 0.04·G + π_rep.
    # Origen: cu_components_per_agent_hourly + mem_costs_per_agent_hourly.
    # Si los datos reales no están disponibles (caso sintético) se cae al
    # modo CAL-13 agregado (pi_G_arg).
    if use_real_data and full_horizon:
        cu_comps = cu_components_per_agent_hourly(agent_names, index_full)
        mem_arg  = mem_costs_per_agent_hourly(agent_names, index_full)
    elif use_real_data and single_day:
        cu_comps = cu_components_per_agent_hourly(agent_names, idx_day)
        mem_arg  = mem_costs_per_agent_hourly(agent_names, idx_day)
    elif use_real_data:
        cu_comps_full = cu_components_per_agent_hourly(agent_names, index_full)
        mem_full      = mem_costs_per_agent_hourly(agent_names, index_full)
        # Perfil diario: promedio por agente (constante dentro del mes).
        # nanmean para robustez ante meses fuera del CSV (caen al fallback).
        cu_comps = {k: np.nanmean(v, axis=1) for k, v in cu_comps_full.items()}
        mem_arg  = np.nanmean(mem_full, axis=1)
    else:
        cu_comps = None
        mem_arg  = None

    if cu_comps is not None:
        g_arg, cvm_arg, cot_arg = cu_comps["G"], cu_comps["Cvm"], cu_comps["COT"]
        # CAL-41 (ADR-0041): peajes regulados T+D+PR+Rm. Los cobra el art. 25
        # num. 2 de la CREG 174 sobre la permuta cuando el AC cae en el Caso 2
        # del art. 20 de la 101 072 — que es lo que ocurre con cinco fronteras,
        # porque el PDE suma 100 % y ninguno puede quedar bajo el 10 %.
        # Se arman desde el MISMO `cu_comps` que el resto de la descomposición,
        # de modo que comparten origen, recorte temporal y fallback.
        tolls_arg = (cu_comps["T"] + cu_comps["D"]
                     + cu_comps["PR"] + cu_comps["R"])
        cot_alpha_default = 1.0
        g_mean   = float(np.nanmean(g_arg))
        cvm_mean = float(np.nanmean(cvm_arg))
        cot_mean = float(np.nanmean(cot_arg))
        mem_mean = float(np.nanmean(mem_arg))
        pi_upper = g_mean + cvm_mean + cot_alpha_default * cot_mean - mem_mean
        print(f"    [CAL-16] C2 descompuesto: savings = G + Cvm + α·COT − MEM | "
              f"G≈{g_mean:.1f} Cvm≈{cvm_mean:.1f} α·COT≈{cot_mean:.1f} "
              f"(α=1.0) MEM≈{mem_mean:.1f} → pi_upper≈{pi_upper:.1f} COP/kWh.")
        # CAL-21 (ADR-0021): f=0.5 como postulado egalitario; teorema de
        # invarianza demostrado empiricamente (Δ total_net_benefit < 1e-13 %).
        F_PPA_DEFAULT = 0.5
        pi_ppa_default = grid_params["pi_gb"] + F_PPA_DEFAULT * (
            pi_upper - grid_params["pi_gb"]
        )
    else:
        # Sin datos reales → se queda con el default CAL-13 agregado
        g_arg = cvm_arg = cot_arg = None
        # CAL-41: sin tarifas reales no hay peajes que descontar. C4 emitirá
        # su propio aviso si el Caso 2 aplica y los peajes faltan.
        tolls_arg = None
        cot_alpha_default = 1.0
        pi_G_mean_default = (float(np.mean(pi_G_arg))
                             if isinstance(pi_G_arg, np.ndarray)
                             else float(pi_G_arg))
        # CAL-21 (ADR-0021): mismo default f=0.5 en modo agregado.
        F_PPA_DEFAULT = 0.5
        pi_ppa_default = grid_params["pi_gb"] + F_PPA_DEFAULT * (
            pi_G_mean_default - grid_params["pi_gb"]
        )
        print(f"    [CAL-16] C2 modo agregado CAL-13 (caso sintético): "
              f"pi_G≈{pi_G_mean_default:.1f} COP/kWh.")

    # ── CAL-37 (ADR-0037): PES horario para el diagnóstico LBC de C5 ────
    pi_escasez_arr = None
    if include_c5 and isinstance(month_labels, np.ndarray):
        # Revision de la tarea P (O-1, 2026-09-19): antes un `except
        # Exception` convertia cualquier fallo de la tabla en «LBC sin
        # trigger» con solo una linea impresa, y un mes ausente en un techo
        # infinito. Ahora la tabla cubre de 2025-04 a 2026-01 con los valores
        # oficiales, y un mes del horizonte que no este falla en voz alta.
        import pandas as _pd
        _pes_df = _pd.read_csv(os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "data", "precios_escasez_creg.csv"))
        _pes_map = {int(str(m).replace("-", "")): float(v)
                    for m, v in zip(_pes_df["mes"],
                                    _pes_df["pes_cop_kwh"])}
        _faltan = sorted({int(m) for m in month_labels} - set(_pes_map))
        if _faltan:
            raise ValueError(
                f"[CAL-37] la tabla data/precios_escasez_creg.csv no tiene el "
                f"PES de los meses {_faltan} del horizonte; completala con los "
                f"valores oficiales de XM (no se inventan)")
        pi_escasez_arr = np.array([_pes_map[int(m)] for m in month_labels])
        print(f"    [CAL-37] C5 AGR activo: PES cargado para "
              f"{len(pi_escasez_arr)}/{len(pi_escasez_arr)} horas (LBC diagnóstico)")

    # ── C-179: el precio del contrato de la autogeneracion remota ─────────
    # Art. 16 ii de la CREG 101 099: el consumo se atiende como no regulado
    # por contrato. El precio es la serie mensual de XM de contratos con
    # destino al mercado no regulado; falla en voz alta si falta un mes.
    pi_contrato_c5_arg = None
    if include_c5 and use_real_data:
        idx_c5 = (index_full if full_horizon else
                  idx_day if single_day else None)
        if idx_c5 is not None:
            from data.precios_contratos import precio_horario as _pc_c5
            pi_contrato_c5_arg = np.asarray(_pc_c5(idx_c5), dtype=float)
            print(f"    [C-179] C5 con precio de contrato de XM: "
                  f"{np.mean(pi_contrato_c5_arg):.1f} COP/kWh de media; "
                  f"CERE omitido (serie no disponible)")

    # ── CAL-51: el precio pactado del contrato bilateral ─────────────────
    # Articulo 23 numeral 2 literal a de la Resolucion CREG 174: la venta a un
    # tercero con destino a usuarios no regulados se hace «a precio pactado
    # libremente». Sin ese precio, el escenario del contrato valoraba su
    # excedente a la bolsa horaria y coincidia con el de mercado mayorista al
    # ultimo digito. El precio lo publica XM y el fichero ya estaba en el
    # repositorio sin que nada lo leyera.
    # RETIRADO como definicion de C2 por decision del autor el 2026-09-08:
    # C2 pasa a ser el contrato INTERNO de CAL-52. La venta a un tercero del
    # literal a queda medida y registrada en H-63, con el hallazgo de que a
    # precio de mercado domina a la bolsa en las dos dimensiones a la vez, lo
    # que vuelve trivial esa comparacion. Se conserva alcanzable para el dia
    # que el asesor resuelva la consulta.
    pi_contrato_arg = None
    if False and use_real_data:
        idx_c = (index_full if full_horizon else
                 idx_day if single_day else None)
        if idx_c is not None:
            from data.precios_contratos import cobertura as _cob_contrato
            from data.precios_contratos import precio_horario as _pc_h
            pi_contrato_arg = _pc_h(idx_c)
            _c = _cob_contrato(str(idx_c[0].date()), str(idx_c[-1].date()))
            print(f"    [CAL-51] C2 coloca su excedente bajo contrato: "
                  f"{np.mean(pi_contrato_arg):.1f} COP/kWh de media, serie "
                  f"mensual de XM, {len(_c['cargados'])}/{len(_c['meses'])} "
                  f"meses (art. 23 num. 2 lit. a)")
        else:
            print(f"    [CAL-51] El perfil diario promedio no lleva contrato: "
                  f"su precio es mensual y ese modo no tiene calendario")

    cr = run_comparison(
        D=D, G_klim=G_klim, G_raw=G,
        p2p_results=p2p_results,
        pi_gs=pi_gs_arg, pi_gb=grid_params["pi_gb"],
        pi_bolsa=pi_bolsa,
        prosumer_ids=prosumer_ids, consumer_ids=consumer_ids,
        pde=pde,
        pi_ppa=pi_ppa_default,
        # CAL-52: C2 pasa a ser el contrato bilateral INTERNO, es decir los
        # mismos flujos del mercado a precio pactado en el punto medio de la
        # banda. Necesita el piso de cada vendedor.
        piso_agente=pi_gb_agente,
        pi_contrato=None,                               # CAL-51, ver H-63
        capacity=cap,
        month_labels=month_labels,
        component_c=component_c_arg,
        tolls=tolls_arg,                                # CAL-41 (art. 20 num. 2)
        pi_G=pi_G_arg,                                  # CAL-13 (compat)
        # CAL-16: descomposición explícita
        g_component=g_arg,
        cvm_component=cvm_arg,
        cot_component=cot_arg,
        mem_costs=mem_arg,
        cot_alpha=cot_alpha_default,
        # CAL-37: escenario C5 AGR (CREG 101 099/2026)
        include_c5=include_c5,
        pi_escasez=pi_escasez_arr,
        pi_contrato_c5=pi_contrato_c5_arg,                # C-179
        # CAL-46: duracion del paso. Con 1.0 no se ejecuta ninguna operacion
        # nueva y el camino horario queda identico bit a bit (compuerta en
        # tests/gate_cal46_paso_horario.py).
        dt=paso,
    )

    # ── La cuarta tabla del almacen: los escenarios (C-165) ──────────────
    #
    # Estaba declarada desde el primer dia y nadie la llenaba, porque el
    # desglose por hora de cada mecanismo no existia: el beneficio solo se
    # conocia agregado al horizonte entero. Con C-165 cada escenario anota su
    # dinero en la hora que lo genera, y esa anotacion suma exactamente el
    # total publicado (compuerta en tests/gate_c165_desglose_horario.py).
    #
    # De aqui salen las metricas por mes y por hora sin volver a simular, que
    # es lo que el capitulo de equidad necesita para poder decir EN QUE MESES
    # un mecanismo reparte mejor que otro.
    if alm is not None:
        _falta = []
        for _esc in ("P2P", "P2P_colectivo", "C1", "C2", "C3", "C4",
                     "C4_mensual", "C5"):
            if _esc not in cr.net_benefit:
                continue
            _m = cr.neto_horario.get(_esc)
            if _m is None:
                _falta.append(_esc)
                continue
            _m = np.asarray(_m, dtype=float)
            for _k in range(_m.shape[1]):
                alm.anota_escenarios(_k, {_esc: _m[:, _k]}, agent_names)
        if _falta:
            # La granularidad mensual del colectivo no tiene desglose horario
            # a proposito: su dinero se valora contra promedios del mes.
            print(f"    [C-165] sin desglose horario, por diseno: "
                  f"{', '.join(_falta)}")
        partes = alm.cierra()
        print(f"    [C-161] almacen en {almacen}: " +
              " · ".join(f"{t} {n} partes" for t, n in partes.items()))

    # ── 4. Reporte ───────────────────────────────────────────────────────
    print("\n[4/5] Reporte:")
    print_comparison_report(cr)

    print_flow_breakdown(cr, currency=currency)

    # Nota: en la propuesta de tesis, el escenario "Individual" = C1 (CREG 174),
    # y los escenarios "C1"→"C3" de la propuesta corresponden a C2→C4 del código.
    # Los encabezados ya reflejan esto: "C1 Individual", "C4 Colectivo", etc.
    esc = [e for e in ["P2P", "P2P_colectivo", "C1", "C2", "C3", "C4",
                        "C4_mensual", "C5"]
           if e in cr.net_benefit]                       # CAL-37: C5 opcional
    esc_labels = {                                       # CAL-42: C4_mensual
        "P2P": "P2P", "P2P_colectivo": "P2P-Colectivo", "C1": "C1-Indiv",
        "C2": "C2-Bilat", "C3": "C3-Spot", "C4": "C4-Colect",
        "C4_mensual": "C4-Colect-mes", "C5": "C5-AGR",
    }
    print(f"\n  Ganancia neta por agente ({currency}/período):")
    print(f"  {'Institución':<12}" + "".join(f"{esc_labels[e]:>14}" for e in esc))
    print("  " + "─"*82)
    for n in range(N):
        name = agent_names[n] if n < len(agent_names) else f"A{n+1}"
        print(f"  {name:<12}" +
              "".join(f"{cr.net_benefit_per_agent[e][n]:>14,.0f}" for e in esc))

    print(f"\n  Gini por escenario (0=equitativo, 1=concentrado):")
    print(f"  " + "  ".join(f"{esc_labels[e]}: {cr.gini.get(e, 0):.4f}" for e in esc))

    if cr.coincidencia:
        # D20: 1 = todo lo acreditado coincidio en la hora con la importacion
        # contra la que se acredita; C3 no acredita nada (nan).
        print(f"\n  Factor de coincidencia (D20):")
        print(f"  " + "  ".join(
            f"{esc_labels.get(e, e)}: {cr.coincidencia.get(e, float('nan')):.3f}"
            for e in esc))
        print(f"  Simultaneidad de los picos de importacion: "
              f"{cr.simultaneidad:.3f}")

    print(f"\n  Ventaja P2P vs C4 (Colectivo CREG 101 072):")
    for n in range(N):
        name  = agent_names[n] if n < len(agent_names) else f"A{n+1}"
        delta = (cr.net_benefit_per_agent["P2P"][n]
                 - cr.net_benefit_per_agent["C4"][n])
        print(f"    {name:<12}: {'+'if delta>=0 else ''}{delta:>12,.0f} {currency}  "
              f"({'P2P mejor' if delta > 0 else 'C4 mejor'})")

    # ── 4b. Reporte mensual (solo modo --full con datos reales) ─────────────
    monthly_data = []
    if use_real_data and full_horizon and month_labels is not None:
        print("\n  Reporte mensual (horizonte completo)...")
        from analysis.monthly_report import compute_monthly_metrics, print_monthly_table
        monthly_data = compute_monthly_metrics(
            D=D, G_klim=G_klim, G_raw=G,
            p2p_results=p2p_results,
            pi_gs=pi_gs_arg,
            pi_gb=grid_params["pi_gb"],
            pi_bolsa=pi_bolsa,
            prosumer_ids=prosumer_ids,
            consumer_ids=consumer_ids,
            month_labels=month_labels,
            pde=pde,
            capacity=cap,
            component_c=component_c_arg,
            tolls=tolls_arg,                            # CAL-41
            # CAL-37: C2 y C5 en la tabla mensual
            pi_ppa=pi_ppa_default,
            g_component=g_arg,
            cvm_component=cvm_arg,
            cot_component=cot_arg,
            mem_costs=mem_arg,
            cot_alpha=cot_alpha_default,
            include_c5=include_c5,
            pi_escasez=pi_escasez_arr,
            pi_contrato_c5=pi_contrato_c5_arg,          # C-179
            # I-5: los meses salen del desglose horario, asi suman el total
            # en todas las columnas, C2 incluido, y entra P2P_colectivo.
            neto_horario=cr.neto_horario,
        )
        print_monthly_table(monthly_data, currency=currency)

    # ── 5. Exportar base ─────────────────────────────────────────────────
    print("\n[5/5] Exportando resultados y gráficas...")
    # CAL-43 (A5): destino de `outputs/` y `graficas/`. Por defecto la raiz
    # del repositorio, como siempre; con --out-dir, una carpeta aparte. Sin
    # esto, cualquier corrida de validacion PISA las figuras y los .xlsx del
    # arbol de trabajo, y la version anterior no es recuperable si no estaba
    # commiteada.
    base_dir  = (os.path.abspath(out_dir) if out_dir
                 else os.path.dirname(os.path.abspath(__file__)))
    if out_dir:
        os.makedirs(base_dir, exist_ok=True)
        print(f"    [CAL-43] salidas redirigidas a {base_dir}")

    # Series diarias (solo modo --full con datos reales, T ≥ 48h)
    daily_series = None
    if use_real_data and full_horizon and D.shape[1] >= 48:
        import datetime as _dt
        print("    Calculando series diarias para bootstrap estadístico...")
        daily_series = _compute_daily_series(cr, D.shape[1], paso)
        os.makedirs(os.path.join(base_dir, "outputs"), exist_ok=True)
        ts_str = _dt.datetime.now().strftime("%Y%m%d_%H%M")
        csv_path = os.path.join(base_dir, "outputs", f"daily_series_{ts_str}.csv")
        daily_series.to_csv(csv_path)
        print(f"    Series diarias ({len(daily_series)} días) → {csv_path}")

    excel_path = _export_base(cr, p2p_results, G_klim, D, base_dir, currency,
                               daily_series=daily_series)
    print(f"    Excel → {excel_path}")

    from analysis.p2p_breakdown import export_p2p_hourly, print_p2p_sample
    outputs_dir = os.path.join(base_dir, "outputs")
    os.makedirs(outputs_dir, exist_ok=True)
    flows_rows, summary_rows = export_p2p_hourly(
        p2p_results=p2p_results,
        agent_names=agent_names,
        pi_gs=pi_gs_arg,
        pi_gb=grid_params["pi_gb"],
        out_dir=outputs_dir,
        prefix="p2p_breakdown",
        verbose=True,
    )
    print_p2p_sample(flows_rows, summary_rows, n_hours=2)

    from visualization.plots import (generate_all_plots, plot_monthly_comparison,
                                     plot_flow_breakdown, plot_c1_vs_c4,
                                     plot_fig23_perfiles_diarios)
    plots_dir = os.path.join(base_dir, "graficas")
    generate_all_plots(D=D, G=G, G_klim=G_klim, p2p_results=p2p_results,
                       cr=cr, agent_names=agent_names,
                       out_dir=plots_dir, currency=currency)

    # Fig 23 — perfiles diarios promedio (solo tiene sentido con horizonte ≥1 día)
    if use_real_data and D.shape[1] >= 24:
        p = plot_fig23_perfiles_diarios(D, G, agent_names, out_dir=plots_dir)
        if p:
            print(f"    ✓ Fig 23 — Perfiles diarios promedio")

    p = plot_flow_breakdown(cr, out_dir=plots_dir, currency=currency)
    if p:
        print(f"    ✓ Fig 13 — Desglose de flujos por componente")

    if monthly_data:
        p = plot_monthly_comparison(monthly_data, out_dir=plots_dir, currency=currency)
        if p:
            print(f"    ✓ Fig 12 — Comparación mensual")

    p = plot_c1_vs_c4(
        cr=cr, agent_names=agent_names,
        D=D, G_klim=G_klim, pi_bolsa=pi_bolsa,
        pde=pde, pi_gs=grid_params["pi_gs"],
        out_dir=plots_dir, currency=currency,
    )
    if p:
        print(f"    ✓ Fig 15 — Comparación directa C1 vs C4")

    # ── 6. Análisis de sensibilidad y factibilidad (--analysis) ──────────
    # D27 (tarea 19): el modo ligero (--analisis-ligero) corre solo lo que
    # ningún otro paso del subproyecto 2 cubre: FA-1 a FA-4, la dominancia
    # horaria y el precio de la equidad. Los barridos que vuelven a resolver
    # el mercado (SA-2, SA-3 de tarifa, los sub-períodos) los cubren la
    # matriz de escalado y el análisis global de nivel A; SA-1 y SA-3 del
    # contrato son además obsoletos (PGB escalar, PPA externo). La
    # convergencia RD+Stackelberg tampoco corre: la cubre la validación de
    # convergencia del subproyecto 2 (ruling del controlador, no D27).
    sa_pgb, sa_pv, sa_ppa, sa_pgs = [], [], [], []
    fa_des, fa_creg_rep, fa_ir = None, None, None
    thresholds = {}

    if run_analysis:
        print("\n" + "="*65)
        print("  ANÁLISIS DE SENSIBILIDAD Y FACTIBILIDAD"
              + ("  [MODO LIGERO — D27]" if analisis_ligero else ""))
        print("="*65)
        if analisis_ligero:
            print("    [D27] Modo ligero: no corren SA-1/SA-2/SA-3 (tarifa "
                  "ni contrato), los umbrales de dominancia, la deserción "
                  "individual (FA-1b/Fig. 19), los sub-períodos (Fig. 16), "
                  "el heatmap 2D (Fig. 18), las Figs. 7/8/10/11 ni la "
                  "convergencia RD+Stackelberg: quedan cubiertos por la "
                  "matriz de escalado y el análisis global de nivel A "
                  "(D27), y la convergencia por la validación del "
                  "subproyecto 2. Corren FA-1 a FA-4, la dominancia horaria "
                  "(Fig. 14), la factibilidad (Fig. 9), la robustez "
                  "regulatoria C4 (Fig. 17), el precio de la equidad "
                  "(Fig. 20) y la robustez C4 por agente (Fig. 21).")

        from analysis.feasibility import (
            analyze_desertion, analyze_creg_101072_compliance)

        if not analisis_ligero:
            from analysis.sensitivity import (
                run_sensitivity_pgb, run_sensitivity_pv,
                run_sensitivity_ppa, run_sensitivity_pgs,
                find_dominance_threshold)
            from analysis.feasibility import analyze_desertion_individual_rationality
            from visualization.plots import generate_sensitivity_plots

            # SA-1: variación PGB. CAL-39 (aprobado por el autor): rango
            # extendido a [150..500] — la serie XM real está en 182-235 y el
            # rango histórico [200..500] arrancaba por encima de la realidad.
            # El valor NOMINAL PGB=280 no cambia (gated a asesores, Anexo A).
            pgb_range = np.array([150, 200, 250, 280, 300, 350, 400, 450, 500])
            sa_pgb = run_sensitivity_pgb(
                D=D, G=G, G_klim=G_klim, agents=agents, grid_base=grid,
                solver=solver, p2p_results_base=p2p_results,
                pi_gb_range=pgb_range, pde=pde,
                prosumer_ids=prosumer_ids, verbose=True,
                month_labels=month_labels,                  # CAL-9 fix
                component_c=component_c_arg,                 # CAL-10b fix
                tolls=tolls_arg,                            # CAL-41
                include_c5=include_c5,                      # CAL-39
                g_component=g_arg, cvm_component=cvm_arg,
                cot_component=cot_arg, mem_costs=mem_arg,
                cot_alpha=cot_alpha_default,
                capacity=cap,                               # I-2: numeral real
            )

            # SA-2: variación cobertura PV
            print(f"\n  SA-2: Ejecutando barrido de cobertura PV...")
            # C-172: los objetivos por DEBAJO de la cobertura actual se descartan,
            # no se recortan.
            #
            # La version anterior los recortaba a factor uno exacto. Como la
            # comunidad ya tiene cerca del 20 % de cobertura, el objetivo del 11 %
            # caia por debajo y se convertia en un factor 1,0000, mientras que el
            # del 20 % daba 1,0025: dos puntos casi identicos que la funcion de
            # duplicados no junta porque difieren en el tercer decimal.
            #
            # El barrido anunciaba seis niveles de cobertura y entregaba cinco, con
            # dos filas que la pantalla redondea al mismo «1.00  20%» y que nadie
            # puede distinguir leyendo la tabla. Y costaba una resolucion completa
            # del horizonte, es decir unos doce minutos por frontera, en recalcular
            # un punto que ya se tenia.
            #
            # Descartar es ademas lo que la intencion pedia: el barrido existe para
            # ver que pasa si la comunidad instala MAS solar, y reducirla por
            # debajo de lo que ya tiene no es una pregunta de este estudio.
            base_cov = float(G.mean() / max(D.mean(), 1e-6))
            targets  = [0.11, 0.20, 0.33, 0.50, 0.75, 1.00]
            # El estado ACTUAL entra siempre, porque es la referencia contra la que
            # se lee el barrido; los objetivos por encima entran cada uno una vez.
            _brutos = [t / max(base_cov, 0.01) for t in targets]
            _arriba = [f for f in _brutos if f >= 1.005]
            pv_factors = np.unique(np.round(np.clip([1.0] + _arriba, 1.0, 10.0), 3))
            _fuera = len(targets) - len(_arriba)
            if _fuera:
                print(f"    [C-172] {_fuera} objetivo(s) de cobertura quedan por "
                      f"debajo del {base_cov*100:.1f} % que la comunidad ya tiene; "
                      f"se descartan en vez de repetir el punto de referencia")
            sa_pv = run_sensitivity_pv(
                D=D, G_base=G, agents=agents, grid=grid, solver=solver,
                pv_factors=pv_factors, pde=pde,
                prosumer_ids=prosumer_ids, verbose=True,
                month_labels=month_labels,                  # CAL-9 fix
                component_c=component_c_arg,                 # CAL-10b fix
                tolls=tolls_arg,                            # CAL-41
                include_c5=include_c5,                      # CAL-39
                g_component=g_arg, cvm_component=cvm_arg,
                cot_component=cot_arg, mem_costs=mem_arg,
                cot_alpha=cot_alpha_default,
                capacity=cap,                               # I-2: cap * factor
            )

            # SA-3: variación precio al usuario π_gs (Actividad 4.1 propuesta)
            print(f"\n  SA-3: Ejecutando barrido de precio al usuario (π_gs)...")
            sa_pgs = run_sensitivity_pgs(
                D=D, G=G, agents=agents, grid_base=grid, solver=solver,
                pde=pde, prosumer_ids=prosumer_ids, consumer_ids=consumer_ids,
                verbose=True,
                month_labels=month_labels,                  # CAL-9 fix
                # No pasamos component_c: pgs varía sintéticamente y el dato
                # real Cvm,i,j (CAL-10b.2) no aplica a un sweep hipotético del CU.
                # I-2: pero si la capacidad real y los peajes, para que el
                # numeral del art. 25 sea el mismo de la tabla principal.
                capacity=cap,
                tolls=tolls_arg,
                mem_costs=mem_arg,                          # D28 (fix1 tarea 17)
            )

            # Umbrales de dominancia
            thresholds = find_dominance_threshold(sa_pgb, sa_pv)
            print(f"\n  Umbrales de dominancia P2P:")
            print(f"    P2P siempre > C4: {thresholds.get('p2p_always_beats_c4')}")
            t_c4 = thresholds.get("pgb_threshold_vs_C4")
            t_c1 = thresholds.get("pgb_threshold_vs_C1")
            if isinstance(t_c4, float):
                print(f"    PGB umbral P2P = C4: {t_c4:.0f} COP/kWh")
            else:
                print(f"    PGB umbral P2P = C4: {t_c4}")
            if isinstance(t_c1, float):
                print(f"    PGB umbral P2P = C1: {t_c1:.0f} COP/kWh  ← deserción posible aquí")
            else:
                print(f"    PGB umbral P2P = C1: {t_c1}")
            if thresholds.get("pv_threshold_vs_C4"):
                print(f"    Factor PV umbral vs C4: {thresholds['pv_threshold_vs_C4']:.2f}x")

        # FA-1: deserción horaria (precio P2P vs precio bolsa)
        fa_des = analyze_desertion(
            p2p_results=p2p_results, pi_bolsa=pi_bolsa,
            agent_names=agent_names, prosumer_ids=prosumer_ids, verbose=True,
        )

        if not analisis_ligero:
            # FA-1b: Condición de Racionalidad Individual por agente (§3.14)
            # Pasamos los beneficios reales del caso nominal (XM variable) para
            # que la evaluación base use precios correctos, no el SA-1 constante.
            pi_gb_nom = grid_params["pi_gb"]
            fa_ir = analyze_desertion_individual_rationality(
                sa_pgb_results=sa_pgb,
                agent_names=agent_names,
                pi_gb_nominal=pi_gb_nom,
                base_net_p2p=cr.net_benefit_per_agent.get("P2P"),
                base_net_c1=cr.net_benefit_per_agent.get("C1"),
                base_net_c4=cr.net_benefit_per_agent.get("C4"),
                verbose=True,
            )

            # §3.6: Análisis de fuente y calibración de precios
            from data.xm_prices import price_source_analysis
            price_source_analysis(
                pi_bolsa=pi_bolsa,
                pi_gs=grid_params["pi_gs"],
                verbose=True,
            )

            # SA-3: sensibilidad precio bilateral PPA (§3.8)
            print(f"\n  SA-3: Sensibilidad al precio PPA (pi_ppa)...")
            sa_ppa = run_sensitivity_ppa(
                D=D, G_klim=G_klim, G_raw=G,
                pi_gs=grid_params["pi_gs"], pi_gb=grid_params["pi_gb"],
                pi_bolsa=pi_bolsa,
                p2p_results=p2p_results,
                prosumer_ids=prosumer_ids, consumer_ids=consumer_ids,
                pde=pde,
                capacity=cap if 'cap' in dir() else None,
                verbose=True,
                month_labels=month_labels,                  # CAL-9
                component_c=component_c_arg,                 # CAL-10b
                tolls=tolls_arg,                            # CAL-41
                pi_G=pi_G_arg,                                # CAL-13b
                # CAL-16: descomposición explícita
                g_component=g_arg,
                cvm_component=cvm_arg,
                cot_component=cot_arg,
                mem_costs=mem_arg,
                cot_alpha=cot_alpha_default,
            )

            # §3.12: Desglose P2P hora a hora (exportado en bloque 5, muestra ampliada)
            print(f"\n  §3.12 Desglose P2P hora a hora (muestra ampliada):")
            print_p2p_sample(flows_rows, summary_rows, n_hours=5)
        else:
            print("    [D27] FA-1b y Fig. 19 no corren: dependen del "
                  "barrido SA-1, que tampoco corre en modo ligero. "
                  "Tampoco corren el análisis de la fuente de precios "
                  "(§3.6) ni la muestra ampliada del desglose del "
                  "mercado (§3.12)")

        # FA-2: cumplimiento CREG 101 072
        # C-206: la condición ii con la capacidad instalada (art. 18).
        fa_creg_rep = analyze_creg_101072_compliance(
            D=D, G=G, agent_names=agent_names,
            prosumer_ids=prosumer_ids, verbose=True, capacity=cap,
        )

        # FA-3: Robustez — retiro de participante
        # FA-4: Robustez — escalamiento de instalación
        from analysis.feasibility import (analyze_withdrawal_risk,
                                          analyze_scaling_risk)
        print(f"\n  FA-3/FA-4: Robustez regulatoria C4...")
        wr_report = analyze_withdrawal_risk(
            D=D, G=G, G_klim=G_klim,
            pi_gs=pi_gs_arg,            # CAL-9: matriz (N, T) mes a mes en --full
            pi_gb=grid_params["pi_gb"],
            pi_bolsa=pi_bolsa,
            pde=pde,
            prosumer_ids=prosumer_ids,
            agent_names=agent_names,
            net_benefit_p2p=cr.net_benefit_per_agent["P2P"],
            net_benefit_c4_full=cr.net_benefit_per_agent["C4"],
            # I-6: la capacidad instalada real y el calendario de la corrida
            # principal (antes el maximo de generacion y un C4 horario).
            capacity=cap,
            component_c=component_c_arg,  # CAL-15: hereda Cvm a C4
            tolls=tolls_arg,              # CAL-41: y los peajes si aplica Caso 2
            verbose=True,
            month_labels=month_labels,
        )
        sc_risk = analyze_scaling_risk(
            G=G, prosumer_ids=prosumer_ids, agent_names=agent_names,
            D=D, verbose=True, capacity=cap,                # C-206
        )

        if not analisis_ligero:
            # ── Convergencia RD + Stackelberg (Objetivo 2 / Validación) ──────
            print(f"\n  Convergencia RD+Stackelberg (horas representativas)...")
            from visualization.plots import plot_convergence
            conv_data = ems.run_convergence(
                D=D, G=G, G_klim=G_klim,
                p2p_results=p2p_results,
                n_iters_conv=8,
                max_hours=2,
            )
            if conv_data:
                conv_paths = plot_convergence(
                    conv_list=conv_data,
                    agent_names=agent_names,
                    out_dir=plots_dir,
                    currency=currency,
                )
                for p in conv_paths:
                    print(f"    ✓ {os.path.basename(p)}")
            else:
                print("    (sin horas activas para análisis de convergencia)")

        # Activity 4.2: optimalidad P2P vs C4. D72: con el beneficio que
        # liquida el motor (C-165), mes a mes y en el horizonte; la hora a
        # hora queda como descripcion.
        print(f"\n  Activity 4.2: Análisis de optimalidad P2P vs C4 "
              f"(mes a mes; hora a hora descriptivo)...")
        from analysis.optimality import (analyze_hourly_dominance,
                                         print_optimality_report,
                                         exporta_optimalidad)
        from visualization.plots import plot_optimality
        opt_summary = analyze_hourly_dominance(
            p2p_horario=cr.neto_horario.get("P2P"),
            c4_horario=cr.neto_horario.get("C4"),
            p2p_results=p2p_results,
            D=D, G_klim=G_klim,
            month_labels=month_labels,
            agent_names=agent_names,
            # D72: el total del horizonte tiene que ser el liquidado; si no,
            # ValueError y la corrida no escribe una figura que miente.
            # M-1: si falta alguna, la comprobacion falla; no se salta.
            referencia_liquidacion={
                "P2P": cr.net_benefit.get("P2P"),
                "C4": cr.net_benefit.get("C4"),
                "P2P_por_agente": cr.net_benefit_per_agent.get("P2P"),
                "C4_por_agente": cr.net_benefit_per_agent.get("C4")},
        )
        print_optimality_report(opt_summary, agent_names=agent_names,
                                currency=currency)
        for _r in exporta_optimalidad(opt_summary,
                                      os.path.join(base_dir, "outputs")):
            print(f"    ✓ {os.path.basename(_r)}")
        # C-219 (revision B2-D): NO estricto aqui. La optimalidad publicable
        # se recalcula del almacen con el posproceso de D72
        # (`reformateo/documento/scripts/optimalidad_d72.py`), que si es
        # estricto; en una corrida larga, un fallo de disco al exportar esta
        # figura no debe abortar horas de calculo ya hechas.
        p = plot_optimality(opt_summary, out_dir=plots_dir, currency=currency)
        if p:
            print(f"    ✓ Fig 14 — Optimalidad P2P vs C4 mes a mes (D72)")

        if not analisis_ligero:
            # Actividad 4.3: Análisis de sub-períodos (laborable/finde × jul/ene)
            print(f"\n  Actividad 4.3: Análisis de sub-períodos...")
            from analysis.subperiod import (run_subperiod_analysis,
                                            print_subperiod_table, plot_subperiod)
            sp_results = run_subperiod_analysis(
                D=D, G=G,
                agents=agents, grid=grid, solver=solver,
                pde=pde, prosumer_ids=prosumer_ids, consumer_ids=consumer_ids,
                pi_gs=grid_params["pi_gs"], capacity=cap,
                agent_names=agent_names, currency=currency, verbose=True,
                # C-1: los mismos peajes, Cv y calendario que la comparacion
                # principal; el sub-periodo no recorta el horizonte.
                month_labels=month_labels,
                component_c=component_c_arg,
                tolls=tolls_arg,
                mem_costs=mem_arg,                          # D28 (fix1 tarea 17)
            )
            print_subperiod_table(sp_results, currency=currency)
            p = plot_subperiod(sp_results, out_dir=plots_dir, currency=currency)
            if p:
                print(f"    ✓ Fig 16 — Análisis de sub-períodos")

        # Fig 17 — Robustez C4
        from visualization.plots import plot_robustness_c4
        p17 = plot_robustness_c4(wr_report, agent_names,
                                  out_dir=plots_dir, currency=currency)
        if p17:
            print(f"    ✓ Fig 17 — Robustez regulatoria C4")

        if not analisis_ligero:
            # Fig 18 — Heatmap 2D PGB×PV (solo si existe el parquet del barrido)
            sweep2d_path = os.path.join(base_dir, "outputs", "sensitivity_2d_pgb_pv.parquet")
            if os.path.exists(sweep2d_path):
                from analysis.sensitivity_2d import from_parquet
                from visualization.plots     import plot_fig18_heatmap_pgb_pv
                try:
                    sweep2d = from_parquet(sweep2d_path)
                    p18 = plot_fig18_heatmap_pgb_pv(sweep2d, out_dir=plots_dir,
                                                    currency=currency)
                    if p18:
                        print(f"    ✓ Fig 18 — Heatmap 2D PGB×PV")
                except Exception as e:
                    print(f"    ✗ Fig 18: {e}")
            else:
                print(f"    (Fig 18 requiere: python scripts/sweep_pgb_pv.py)")

        if not analisis_ligero:
            # Fig 19 — Curva π_gb*ⁿ por agente (FA-1 individual)
            from visualization.plots import plot_fig19_desercion_individual
            try:
                p19 = plot_fig19_desercion_individual(
                    fa_ir, agent_names, pi_gb_nominal=grid_params["pi_gb"],
                    out_dir=plots_dir, currency=currency)
                if p19:
                    print(f"    ✓ Fig 19 — Deserción individual por agente")
            except Exception as e:
                print(f"    ✗ Fig 19: {e}")

        # Fig 20 — Price of Fairness P2P vs C4
        from analysis.fairness   import compute_pof
        from visualization.plots import plot_fig20_price_of_fairness
        try:
            fr = compute_pof(
                net_benefit_per_agent=cr.net_benefit_per_agent,
                gini=cr.gini,
            )
            p20 = plot_fig20_price_of_fairness(fr, out_dir=plots_dir,
                                               currency=currency)
            if p20:
                print(f"    ✓ Fig 20 — Price of Fairness (PoF) P2P vs C4")
        except Exception as e:
            print(f"    ✗ Fig 20: {e}")

        # Fig 21 — Robustez C4 detallada por agente
        from visualization.plots import plot_fig21_robustez_c4_agente
        try:
            p21 = plot_fig21_robustez_c4_agente(fa_creg_rep, agent_names,
                                                out_dir=plots_dir,
                                                currency=currency)
            if p21:
                print(f"    ✓ Fig 21 — Robustez C4 detallada por agente")
        except Exception as e:
            print(f"    ✗ Fig 21: {e}")

        # Fig 9 (siempre) y Figs 7/8/10/11 (solo modo completo)
        if analisis_ligero:
            # D27: sin SA-1/SA-2/SA-3 no hay Figs. 7/8/10/11 que
            # dibujar; la Fig. 9 se llama directamente en vez de
            # pasar por generate_sensitivity_plots (que las agrupa).
            from visualization.plots import plot_feasibility
            p9 = plot_feasibility(fa_des, fa_creg_rep, p2p_results,
                                  pi_bolsa, agent_names, plots_dir)
            if p9:
                print(f"    ✓ Fig 9 — Análisis de factibilidad")
        else:
            generate_sensitivity_plots(
                sa_pgb=sa_pgb, sa_pv=sa_pv,
                findings=thresholds,
                fa_desertion=fa_des, fa_creg=fa_creg_rep,
                p2p_results=p2p_results, pi_bolsa=pi_bolsa,
                D=D, agent_names=agent_names,
                out_dir=plots_dir, currency=currency,
                sa_ppa=sa_ppa,
                pi_gb=grid_params["pi_gb"],
                pi_gs=grid_params["pi_gs"],
                sa_pgs=sa_pgs,
            )

        # Exportar análisis a Excel
        _export_analysis(sa_pgb, sa_pv, fa_des, fa_creg_rep,
                          thresholds, base_dir, agent_names, fa_ir=fa_ir,
                          wr_report=wr_report, sc_risk=sc_risk)

    # ── Reporte de avances para asesores ─────────────────────────────────
    _generate_progress_report(
        cr=cr, p2p_results=p2p_results, G_klim=G_klim, D=D, G=G,
        agent_names=agent_names, currency=currency,
        use_real_data=use_real_data, full_horizon=full_horizon,
        sa_pgb=sa_pgb, sa_pv=sa_pv,
        fa_des=fa_des, fa_creg=fa_creg_rep, fa_ir=fa_ir,
        base_dir=base_dir,
        pi_gs_per_agent=pi_gs_per_agent,
        pi_gs_eff=pi_gs_eff if use_real_data else None,
    )

    t_total = time.time() - t_total_start
    print(f"\n✓ Completado en {t_total:.1f}s.")
    return cr, p2p_results


# ── Exportar Excel base ───────────────────────────────────────────────────────

def _export_base(cr, p2p_results, G_klim, D, base_dir, currency, daily_series=None):
    outputs_dir = os.path.join(base_dir, "outputs")
    os.makedirs(outputs_dir, exist_ok=True)
    path = os.path.join(outputs_dir, "resultados_comparacion.xlsx")
    # CAL-39: lista dinámica — C5 entra al Excel cuando está presente
    # (antes el hardcode C1-C4 lo omitía de resultados_comparacion.xlsx).
    # CAL-42: C4_mensual entra igual, para que la base que el artículo publica
    # como principal salga de la corrida y no de un recálculo externo.
    esc  = [e for e in ["P2P", "P2P_colectivo", "C1", "C2", "C3", "C4",
                        "C4_mensual", "C5"]
            if e in cr.net_benefit]
    N, T = G_klim.shape
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        # CAL-39 (D8): hoja Diagnostico — timestamp, modo y procedencia,
        # para detectar Excel stale entre corridas parciales y --full.
        try:
            import subprocess as _sp
            # CAL-43: el hash se resuelve contra la RAÍZ DEL REPOSITORIO, no
            # contra `base_dir` (que es el directorio de SALIDA y puede estar
            # fuera del árbol de git). Ese era el motivo de que la hoja
            # Diagnostico de las corridas canónicas trajera git_hash vacío y de
            # que la tesis tuviera que declarar la salvaguarda como incumplida.
            _repo = os.path.dirname(os.path.abspath(__file__))
            # CAL-43d: `-c safe.directory=<repo>`. En el servidor el repo es de
            # otro uid y el proceso corre como root, de modo que git aborta con
            # «detected dubious ownership», sale con 128 y `git_hash` quedaba en
            # "n/a" — el mismo campo vacío que CAL-43/A3 creía haber cerrado.
            # A3 atacaba el `cwd`; esta es la otra mitad de la causa.
            #
            # Se resuelve AQUI y no con `git config --global` a proposito: la
            # config global del servidor es su entorno, no nuestro, y cambiarla
            # altera la procedencia de lo que se entrega. `-c` afecta solo a
            # esta invocacion.
            _git = _sp.run(["git", "-c", "safe.directory=%s" % _repo,
                            "rev-parse", "--short", "HEAD"],
                           capture_output=True, text=True, cwd=_repo,
                           timeout=5).stdout.strip() or "n/a"
        except Exception:                                  # noqa: BLE001
            _git = "n/a"
        # CAL-43: PROCEDENCIA DE LOS DATOS, en el artefacto y no solo en el log.
        # `get_pi_bolsa` sustituye la serie real por una SINTETICA cuando no
        # encuentra fuente, y hasta ahora el único rastro era una línea de
        # stdout: una corrida entera podía salir de precios inventados sin que
        # el .xlsx lo dijera. Es la misma clase de fallo que CAL-28b.
        try:
            from data import xm_prices as _xmp
            _fuente_bolsa = _xmp.ULTIMA_FUENTE or "desconocida"
        except Exception:                                  # noqa: BLE001
            _fuente_bolsa = "desconocida"
        pd.DataFrame([{
            "generado": pd.Timestamp.now().isoformat(timespec="seconds"),
            "n_horas": T, "n_agentes": N,
            "escenarios": ",".join(esc),
            "git_hash": _git,
            "fuente_bolsa": _fuente_bolsa,
            "mte_root": os.environ.get("MTE_ROOT", "(default del repo)"),
            "comando": " ".join(sys.argv),
        }]).to_excel(w, sheet_name="Diagnostico", index=False)
        pd.DataFrame({
            "Escenario": esc,
            f"Ganancia_neta_{currency}": [cr.net_benefit[e] for e in esc],
            "SC": [cr.self_consumption.get(e, 0) for e in esc],
            "SS": [cr.self_sufficiency.get(e, 0) for e in esc],
            "IE": [cr.equity_index.get(e, 0) for e in esc],
        }).to_excel(w, sheet_name="Resumen", index=False)
        pd.DataFrame([{"Agente": f"A{n+1}",
                        **{e: cr.net_benefit_per_agent[e][n] for e in esc}}
                       for n in range(cr.n_agents)]
                     ).to_excel(w, sheet_name="Por_agente", index=False)
        pd.DataFrame([{
            "Hora": r.k+1,
            "kWh_P2P": float(np.sum(r.P_star)) if r.P_star is not None else 0,
            "SC": r.SC, "SS": r.SS, "IE": r.IE,
            "PS_%": r.PS, "PSR_%": r.PSR,
            "Wj": r.Wj_total, "Wi": r.Wi_total,
        } for r in p2p_results]).to_excel(w, sheet_name="P2P_horario", index=False)
        fr = cr.fairness
        pd.DataFrame([{
            "RPE_P2P_vs_C4":         cr.rpe,
            "PoF_Bertsimas2011":      fr.pof if fr is not None else None,
            "PoF_W_eff_COP":          fr.w_eff if fr is not None else None,
            "PoF_W_fair_COP":         fr.w_fair if fr is not None else None,
            "PoF_escenario_eficiente": fr.eff_scenario if fr is not None else None,
            "PoF_escenario_equitativo": fr.fair_scenario if fr is not None else None,
            # C-209: la noción horaria retirada (D4, C-175); no citable.
            "Spread_horario_C4_retirado_kWh": float(np.sum(cr.static_spread_24h))
                                      if cr.static_spread_24h is not None else 0,
            # Act 3.3 — Bienestar de optimización (u.o.)
            "W_sellers_total_uo":    cr.W_sellers_total,
            "W_buyers_total_uo":     cr.W_buyers_total,
            "W_total_uo":            cr.W_sellers_total + cr.W_buyers_total,
            "Nota_W":                "u.o.=unidades optimizacion; no son COP",
        }]).to_excel(w, sheet_name="Metricas_extra", index=False)
        # Hoja PoF_Fairness — tabla curva de equidad ordenada por Gini
        if fr is not None and fr.gini_ranking:
            from analysis.fairness import fairness_curve
            curve = fairness_curve(cr.net_benefit_per_agent, cr.gini)
            pd.DataFrame(curve).to_excel(w, sheet_name="PoF_Fairness", index=False)
        if daily_series is not None and not daily_series.empty:
            daily_series.to_excel(w, sheet_name="Series_diarias", index=True)
        # I-3 (revision final): los contrafacticos del colectivo (D5, D11),
        # una fila por contrafactico, con el mismo rotulo de agente que la
        # hoja Por_agente.
        if getattr(cr, "contrafacticos", None):
            pd.DataFrame([{
                "contrafactico": nombre,
                f"total_{currency}": d["total"],
                "caso_art20": d["caso_art20"],
                # C-209/C-219: energia a credito y a bolsa del contrafactico
                # (vacia en el del mercado por la via del colectivo de 11
                # fronteras, que no la devuelve).
                "credito_kWh": d.get("credito_kwh"),
                "exceso_kWh": d.get("exceso_kwh"),
                **{f"A{n+1}": float(d["por_agente"][n])
                   for n in range(cr.n_agents)},
            } for nombre, d in cr.contrafacticos.items()]
            ).to_excel(w, sheet_name="Contrafacticos", index=False)
        # D20: el factor de coincidencia por escenario y la simultaneidad.
        if getattr(cr, "coincidencia", None):
            pd.DataFrame({
                "escenario": list(cr.coincidencia) + ["simultaneidad_picos"],
                "valor": list(cr.coincidencia.values()) + [cr.simultaneidad],
            }).to_excel(w, sheet_name="Coincidencia", index=False)
    return path


# ── Series diarias para bootstrap estadístico ─────────────────────────────────

def _compute_daily_series(cr, T: int, paso: float = 1.0):
    """
    Beneficio comunitario por dia del mercado y del colectivo, en COP/dia.

    C-177: un dia no es un periodo de facturacion, de modo que reliquidar
    cada dia por separado romperia el cupo del mes. Se suma el desglose por
    hora del horizonte (C-165), que da exactamente el total publicado. Desde
    C-178 el colectivo es el mensual; el bootstrap deja de compararse contra
    el horario del articulo WEEF, y hay que declararlo donde se publique.

    Actividad 4.2 — soporte para bootstrap por bloques.

    EL BOOTSTRAP ESTA RETIRADO (C-218, 2026-09-27): la serie diaria reparte
    por dia un credito que se liquida por mes, y esa atribucion es una
    convencion (la misma razon por la que D72 publica la hora solo como
    descripcion). La serie se sigue emitiendo como descripcion; la inferencia
    se apoya en la probabilidad de inversion del GSA (CANON 13), en el mes a
    mes (D72) y en los subperiodos por condicion (H-102).
    """
    por_dia = int(round(24.0 / paso))
    n_days = T // por_dia
    p2p = np.asarray(cr.neto_horario["P2P"], dtype=float).sum(axis=0)
    c4 = np.asarray(cr.neto_horario["C4"], dtype=float).sum(axis=0)
    rows = [{"dia": d,
             "nb_p2p": float(p2p[d * por_dia:(d + 1) * por_dia].sum()),
             "nb_c4": float(c4[d * por_dia:(d + 1) * por_dia].sum())}
            for d in range(n_days)]
    return pd.DataFrame(rows).set_index("dia")


# ── Exportar análisis de sensibilidad a Excel ─────────────────────────────────

def _export_analysis(sa_pgb, sa_pv, fa_des, fa_creg, thresholds, base_dir, agent_names,
                     fa_ir=None, wr_report=None, sc_risk=None):
    outputs_dir = os.path.join(base_dir, "outputs")
    os.makedirs(outputs_dir, exist_ok=True)
    path = os.path.join(outputs_dir, "resultados_analisis.xlsx")
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        if sa_pgb:
            rows = []
            for r in sa_pgb:
                row = {"PGB_COP_kWh": r.param_value,
                       "IE_P2P": r.ie_p2p, "RPE": r.rpe,
                       "Horas_mercado": r.market_hours, "kWh_P2P": r.kwh_p2p}
                # CAL-43: lo que el barrido TRAIGA, no una lista fija. El
                # hardcode dejaba fuera del Excel el C4_mensual que el
                # propio barrido ya calcula, y con el la base que publica
                # el articulo habria seguido viniendo de fuera.
                row.update({f"Net_{e}": v
                            for e, v in r.net_benefit.items()})
                rows.append(row)
            pd.DataFrame(rows).to_excel(w, sheet_name="SA1_PGB", index=False)

        if sa_pv:
            rows = []
            for r in sa_pv:
                row = {"PV_factor": r.param_value,
                       "Cobertura_pct": r.param_value * 0.113 * 100,
                       "IE_P2P": r.ie_p2p, "SS_P2P": r.ss_p2p,
                       "Horas_mercado": r.market_hours, "kWh_P2P": r.kwh_p2p}
                row.update({f"Net_{e}": v            # CAL-43
                            for e, v in r.net_benefit.items()})
                rows.append(row)
            pd.DataFrame(rows).to_excel(w, sheet_name="SA2_PV", index=False)

        if fa_creg:
            rows = []
            for name in agent_names:
                rows.append({
                    "Agente": name,
                    "Participacion_pct": fa_creg.max_supply_share_by_agent.get(name, 0),
                    "Cumple_10pct": name not in fa_creg.rule_10pct_violations,
                    # C-206: la capacidad de la planta de cada una decide su
                    # numeral del art. 25 como autogenerador, NO el caso del
                    # colectivo; el veredicto de 100 kW del art. 20 es de la
                    # comunidad y va en su fila.
                    "Capacidad_planta_kW": fa_creg.max_capacity_by_agent.get(name, 0),
                    "Planta_hasta_100kW_art25":
                        fa_creg.max_capacity_by_agent.get(name, 0) <= 100.0,
                })
            rows.append({"Agente": "COMUNIDAD",
                          "Robustez_C4": fa_creg.robustness_score,
                          # C-206: la magnitud que decide la condición ii.
                          "Capacidad_por_usuario_art18_kW":
                              fa_creg.capacidad_por_usuario_kw,
                          "Fronteras_art18": fa_creg.n_fronteras,
                          "Cumple_100kW_art20":
                              not fa_creg.rule_100kw_violations,
                          "Caso_art20": fa_creg.caso_art20})
            pd.DataFrame(rows).to_excel(w, sheet_name="FA_CREG101072", index=False)

        pd.DataFrame([thresholds]).to_excel(w, sheet_name="Umbrales", index=False)

        # §3.14 — Racionalidad Individual
        if fa_ir:
            rows_ir = []
            for name in agent_names:
                rows_ir.append({
                    "Agente":         name,
                    "B_P2P_COP":      fa_ir.benefit_p2p.get(name, 0),
                    "B_C4_COP":       fa_ir.benefit_c4.get(name, 0),
                    "Delta_n_COP":    fa_ir.surplus_vs_c4.get(name, 0),
                    "Delta_n_rel":    fa_ir.surplus_rel.get(name, 0),
                    "pi_gb_critico":  fa_ir.critical_pgb.get(name, 0),
                    "Estado":         ("estable" if name in fa_ir.stable_agents
                                       else "en_riesgo"),
                    "Nota": "retirada, no citable (C-216); ver H-103",
                })
            pd.DataFrame(rows_ir).to_excel(
                w, sheet_name="FA_DesercionIR", index=False)

            # Tabla de sensibilidad Δ_n(pi_gb)
            rows_sens = []
            for pgb_v, row_d in sorted(fa_ir.pgb_vs_surplus.items()):
                row = {"pi_gb": pgb_v}
                for name in agent_names:
                    row[f"delta_{name}"] = row_d.get(name, 0)
                row["delta_total"] = sum(row_d.values())
                row["Nota"] = "retirada, no citable (C-216); ver H-103"
                rows_sens.append(row)
            pd.DataFrame(rows_sens).to_excel(
                w, sheet_name="DesercionIR_Sensibilidad", index=False)

        # FA-3: Robustez — retiro de participante
        if wr_report is not None and wr_report.by_agent:
            rows_wr = []
            for name, d in wr_report.by_agent.items():
                rows_wr.append({
                    "Agente_retirado":      name,
                    "AGRC_restante_cumple": d["compliant"],
                    "B_C4_full_COP":        d["B_C4_full"],
                    "B_C4_remaining_COP":   d["B_C4_remaining"],
                    "B_fallback_COP":       d["B_fallback"],
                    "B_P2P_remaining_COP":  d["B_P2P_remaining"],
                    "loss_C4_COP":          d["loss_C4"],
                    "flexibility_premium_COP": d["flexibility_premium"],
                    "reglas_violadas":      ",".join(d["violated_rules"]) or "—",
                    "Nota": "retirada, no citable (C-216); ver H-106",
                })
            pd.DataFrame(rows_wr).to_excel(
                w, sheet_name="FA3_Robustez_Retiro", index=False)

        # FA-4: Robustez — escalamiento
        if sc_risk is not None:
            rows_sc = []
            for name, d in sc_risk.items():
                rows_sc.append({
                    "Agente":         name,
                    "G_mean_kW":      d["g_mean_kw"],
                    "G_max_kW":       d["g_max_kw"],
                    "Cap_instalada_kW": d["cap_kw"],        # C-206
                    "Share_actual_%": d["share_pct"],
                    "2x_cumple":      d["2x_ok"],
                    "3x_cumple":      d["3x_ok"],
                    "Escala_max_ok":  d["max_ok_scale"],
                })
            pd.DataFrame(rows_sc).to_excel(
                w, sheet_name="FA4_Robustez_Escala", index=False)

    print(f"    Excel análisis → {path}")
    return path


# ── Reporte de avances para asesores (Markdown) ───────────────────────────────

def _generate_progress_report(cr, p2p_results, G_klim, D, G,
                               agent_names, currency, use_real_data,
                               full_horizon, sa_pgb, sa_pv,
                               fa_des, fa_creg, base_dir, fa_ir=None,
                               pi_gs_per_agent=None, pi_gs_eff=None):
    """
    Genera un reporte Markdown con los resultados actuales para presentar
    a los asesores Andrés Pantoja y Germán Obando.
    """
    from datetime import datetime
    now   = datetime.now().strftime("%Y-%m-%d %H:%M")
    N, T  = G_klim.shape
    esc   = [e for e in ["P2P", "P2P_colectivo", "C1", "C2", "C3", "C4",
                         "C4_mensual", "C5"] if e in cr.net_benefit]   # CAL-43

    active = [r for r in p2p_results
              if r.P_star is not None and np.sum(r.P_star) > 1e-4]
    kwh_p2p = sum(float(np.sum(r.P_star)) for r in active)

    data_mode = ("Empíricos MTE — " + ("6144h completas" if full_horizon
                  else "perfil diario promedio (24h)")) if use_real_data else "Sintéticos (validación)"

    lines = [
        "# Reporte de Avances — Tesis P2P Colombia",
        "",
        f"**Autor:** Brayan S. Lopez-Mendez | **Fecha:** {now}",
        f"**Asesores:** Andrés Pantoja · Germán Obando | **Udenar, 2026**",
        "",
        "---",
        "",
        "## 1. Estado del modelo",
        "",
        f"| Parámetro | Valor |",
        f"|-----------|-------|",
        f"| Datos | {data_mode} |",
        f"| Agentes | {N} instituciones Pasto (MTE) |",
        f"| Horizonte | {T}h ({T//24} días) |",
        f"| Horas con mercado P2P | {len(active)}/{T} ({len(active)/T*100:.1f}%) |",
        f"| Energía P2P total | {kwh_p2p:.1f} kWh/período |",
    ]
    if use_real_data and pi_gs_per_agent is not None:
        # CAL-9: tarifa Cedenar mensual con matriz (N, T) en C1-C4 (--full/--day),
        # vector (N,) en perfil diario.
        per_agent_str = " · ".join(
            f"{n}={int(round(v))}"
            for n, v in zip(agent_names, pi_gs_per_agent)
        )
        eff_val = (f"{pi_gs_eff:.0f}" if pi_gs_eff is not None
                   else f"{float(np.mean(pi_gs_per_agent)):.0f}")
        regimen = ("matriz N×T mes a mes (CAL-9)" if full_horizon
                    else "vector (N,) — perfil diario CAL-8")
        lines.append(
            f"| π_gs en C1–C4 (régimen) | {regimen} |"
        )
        lines.append(
            f"| π_gs por agente (promedio horizonte) | "
            f"{per_agent_str} {currency}/kWh |"
        )
        lines.append(
            f"| π_gs comunitario informativo | {eff_val} {currency}/kWh "
            f"(legacy escalar PGS_COP={PGS_COP:.0f} deprecado) |"
        )
        lines.append(
            f"| π_gb (precio bolsa promedio) | "
            f"{(PGB_COP if use_real_data else PGB):.0f} {currency}/kWh |"
        )
    else:
        lines.append(
            f"| Precios | PGS={PGS_COP if use_real_data else PGS} · "
            f"PGB={PGB_COP if use_real_data else PGB} {currency}/kWh |"
        )
    lines += [
        "",
        "## 2. Datos empíricos MTE",
        "",
        "| Institución | D̄ (kW) | Ḡ (kW) | Cobertura PV |",
        "|-------------|---------|---------|-------------|",
    ]

    for n in range(N):
        name = agent_names[n]
        d_m  = float(D[n].mean())
        g_m  = float(G[n].mean())
        cov  = g_m / max(d_m, 1e-6) * 100
        lines.append(f"| {name} | {d_m:.1f} | {g_m:.1f} | {cov:.0f}% |")

    d_tot = float(D.sum())
    g_tot = float(G.sum())
    lines += [
        f"| **Comunidad** | **{D.mean(axis=1).sum():.1f}** | **{G.mean(axis=1).sum():.1f}** | **{g_tot/max(d_tot,1)*100:.1f}%** |",
        "",
        "## 3. Resultados comparación regulatoria",
        "",
        f"| Escenario | Ganancia neta ({currency}) | SC | SS | IE |",
        "|-----------|--------------------------|-----|-----|-----|",
    ]

    # CAL-43d: este es el SEGUNDO diccionario de etiquetas del fichero (el otro
    # está en `main`, ~línea 475). Al añadir C4_mensual solo se actualizó aquél,
    # y este reventó con `KeyError: 'C4_mensual'` — en el servidor, el
    # 2026-08-08, DESPUÉS de escribir los dos Excel y todas las figuras. Habría
    # reventado igual con C5, presente desde CAL-37.
    #
    # Dos cambios, no uno: se completan las etiquetas Y se pasa a `.get` con
    # respaldo. El subíndice desnudo convierte «falta una etiqueta» —cosmético—
    # en «se cae la corrida entera», que es un cambio de gravedad que ningún
    # informe de progreso justifica.
    esc_labels = {
        "P2P": "P2P (Stackelberg + RD)",
        "P2P_colectivo": "P2P por la via del colectivo",
        "C1": "C1 CREG 174/2021",
        "C2": "C2 Contrato interno",
        "C3": "C3 Mercado spot",
        "C4": "C4 CREG 101 072 ★ (mensual)",
        "C4_mensual": "C4 CREG 101 072 (alias de C4)",
        "C5": "C5 AGR CREG 101 099/2026",
    }
    for e in esc:
        nb = cr.net_benefit.get(e, 0)
        sc = cr.self_consumption.get(e, 0)
        ss = cr.self_sufficiency.get(e, 0)
        ie = cr.equity_index.get(e, 0)
        lines.append(f"| {esc_labels.get(e, e)} | {nb:,.0f} | {sc:.3f} "
                     f"| {ss:.3f} | {ie:.4f} |")

    rpe = cr.rpe or 0
    spread = float(np.sum(cr.static_spread_24h)) if cr.static_spread_24h is not None else 0
    lines += [
        "",
        f"**RPE (P2P vs C4):** {rpe:.4f}",
        # C-209: la noción horaria retirada (D4, C-175); el spread vigente es
        # el mensual, que mide reformateo/documento/scripts/spread_estatico.py.
        f"**Spread horario C4 (retirado, D4; no citable):** {spread:.3f} "
        f"kWh/período",
        "",
        "### 3.1 Ventaja P2P vs C4 por institución",
        "",
        f"| Institución | P2P ({currency}) | C4 ({currency}) | Ventaja P2P ({currency}) |",
        "|-------------|---------|---------|-----------------|",
    ]

    for n in range(N):
        name  = agent_names[n]
        p2p_n = cr.net_benefit_per_agent["P2P"][n]
        c4_n  = cr.net_benefit_per_agent["C4"][n]
        delta = p2p_n - c4_n
        sign  = "+" if delta >= 0 else ""
        win   = "✓ P2P mejor" if delta > 0 else "✗ C4 mejor"
        lines.append(f"| {name} | {p2p_n:,.0f} | {c4_n:,.0f} | {sign}{delta:,.0f} {win} |")

    lines += [
        "",
        "### 3.2 Nota sobre C1 = C3",
        "",
        "Con el perfil diario promedio de datos MTE, C1 (CREG 174) y C3 (Mercado spot)",
        "producen resultados idénticos. Esto es **correcto matemáticamente**: cuando la",
        "cobertura PV es 11% y G < D en el 100% de las horas, ningún nodo tiene excedente",
        "para vender a bolsa, por lo que el mecanismo de liquidación es irrelevante.",
        "La diferencia entre C1 y C3 aparecerá con precios de bolsa XM horarios reales",
        "y en días con baja demanda institucional (fines de semana, festivos).",
        "",
        "## 4. Métricas del mercado P2P",
        "",
        "| Métrica | Valor | Interpretación |",
        "|---------|-------|----------------|",
    ]

    sc_p2p = cr.self_consumption.get("P2P", 0)
    ss_p2p = cr.self_sufficiency.get("P2P", 0)
    ie_p2p = cr.equity_index.get("P2P", 0)
    ie_c4  = cr.equity_index.get("C4", 0)
    lines += [
        f"| SC (P2P) | {sc_p2p:.3f} | Fracción demanda cubierta internamente |",
        f"| SS (P2P) | {ss_p2p:.3f} | Fracción generación usada en comunidad |",
        f"| IE (P2P) | {ie_p2p:.4f} | Distribución beneficio (0=equitativo) |",
        f"| IE (C4)  | {ie_c4:.4f} | Referencia regulatoria vigente |",
        f"| RPE      | {rpe:.4f} | Rendimiento relativo P2P vs C4 |",
    ]
    if cr.fairness is not None and cr.fairness.eff_scenario:
        fr = cr.fairness
        lines.append(
            f"| PoF      | {fr.pof:.4f} | Price of Fairness [Bertsimas 2011]: "
            f"eficiente={fr.eff_scenario}, equitativo={fr.fair_scenario} |"
        )
    lines.append("")

    # Sensibilidad si disponible
    if sa_pgb:
        lines += [
            "## 5. Análisis de sensibilidad",
            "",
            "### SA-1: Variación precio de bolsa PGB",
            "",
            f"| PGB (COP/kWh) | P2P ({currency}) | C4 ({currency}) | IE P2P | RPE |",
            "|---------------|---------|---------|--------|-----|",
        ]
        for r in sa_pgb:
            lines.append(
                f"| {r.param_value:.0f} | {r.net_benefit['P2P']:,.0f} | "
                f"{r.net_benefit['C4']:,.0f} | {r.ie_p2p:.3f} | {r.rpe:.3f} |")

    if sa_pv:
        lines += [
            "",
            "### SA-2: Variación cobertura PV",
            "",
            f"| Factor PV | Cobertura (%) | P2P ({currency}) | C4 ({currency}) | Horas mercado | kWh P2P |",
            "|-----------|--------------|---------|---------|--------------|---------|",
        ]
        for r in sa_pv:
            cov = r.param_value * 0.113 * 100
            lines.append(
                f"| {r.param_value:.2f}x | {cov:.0f}% | "
                f"{r.net_benefit['P2P']:,.0f} | {r.net_benefit['C4']:,.0f} | "
                f"{r.market_hours} | {r.kwh_p2p:.1f} |")

    # Factibilidad si disponible
    if fa_des and fa_creg:
        lines += [
            "",
            "## 6. Análisis de factibilidad",
            "",
            "### FA-1: Condición de deserción del P2P",
            "",
            "> **Retirada, no citable (C-216):** compara con la bolsa cruda, "
            "que no es la alternativa del vendedor dentro de su cupo; la "
            "condición horaria la impone el motor (D67) y la deserción se "
            "mide en H-103.",
            "",
            f"- Precio P2P nunca menor que bolsa: **{'Sí' if fa_des.condition_never_met else 'No'}**",
            # Revision r1 (AE-5): una corrida sin ninguna hora con mercado
            # (la esquina solo1 donde nadie agota su credito) deja el umbral
            # en None; antes el reporte se caia. Con umbral, la misma linea.
            (f"- Umbral crítico precio bolsa: **{fa_des.critical_pgb_threshold:.0f} COP/kWh**"
             if fa_des.critical_pgb_threshold is not None else
             "- Umbral crítico precio bolsa: **sin horas con mercado**"),
            "",
            "### FA-2: Cumplimiento CREG 101 072/2025",
            "",
            f"| Institución | Participación (%) | Cumple 10% | Planta (kW) | Planta ≤ 100 kW (art. 25) |",
            "|-------------|------------------|-----------|-------------|---------------------------|",
        ]
        for name in agent_names:
            sh  = fa_creg.max_supply_share_by_agent.get(name, 0)
            cap = fa_creg.max_capacity_by_agent.get(name, 0)
            c10 = "✓" if name not in fa_creg.rule_10pct_violations else "✗"
            c100= "✓" if cap <= 100.0 else "✗"
            lines.append(f"| {name} | {sh:.2f}% | {c10} | {cap:.1f} | {c100} |")
        # C-206: el umbral de 100 kW del art. 20 es de la comunidad (art. 18).
        lines += [
            "",
            f"**Capacidad por usuario (art. 18):** "
            f"{fa_creg.capacidad_por_usuario_kw:.1f} kW con "
            f"{fa_creg.n_fronteras} fronteras; cumple 100 kW del art. 20: "
            f"**{'Sí' if not fa_creg.rule_100kw_violations else 'No'}**; "
            f"caso {fa_creg.caso_art20}.",
            "",
            f"**Score de robustez C4:** {fa_creg.robustness_score:.2f} (1=máxima robustez)",
        ]

    # §3.14 — Racionalidad Individual
    if fa_ir:
        lines += [
            "",
            "### FA-1b: Deserción — Condición de Racionalidad Individual (§3.14)",
            "",
            "**Definición formal (Restricción IR):**",
            "Agente n permanece en P2P sii `B_n^P2P(π) ≥ max(B_n^C1, B_n^C4)(π)`",
            "",
            "Donde `Δ_n = B_n^P2P − max(B_n^C1, B_n^C4)` (>0 → agente prefiere P2P). ",
            "Umbral crítico `π_gb^*_n`: precio de bolsa donde el agente es indiferente.",
            "",
            f"| Agente | B_P2P ({currency}) | B_alt ({currency}) | Δ_n ({currency}) | Δ_n/B_alt | π_gb^*_n | Estado |",
            "|--------|---------|---------|---------|----------|---------|--------|",
        ]
        for name in agent_names:
            b_p2p = fa_ir.benefit_p2p.get(name, 0)
            b_c4  = fa_ir.benefit_c4.get(name, 0)
            delta = fa_ir.surplus_vs_c4.get(name, 0)
            rel   = fa_ir.surplus_rel.get(name, 0)
            thr   = fa_ir.critical_pgb.get(name, 0)
            estado = "estable" if name in fa_ir.stable_agents else "en riesgo"
            pgb_arr = sorted(fa_ir.pgb_vs_surplus.keys())
            thr_str = f">rango" if pgb_arr and thr > max(pgb_arr) * 1.05 else f"{thr:.0f}"
            sign = "+" if delta >= 0 else ""
            lines.append(
                f"| {name} | {b_p2p:,.0f} | {b_c4:,.0f} | "
                f"{sign}{delta:,.0f} | {rel:+.1%} | {thr_str} | {estado} |")

        comm_thr = fa_ir.community_critical_pgb
        agg_thr  = fa_ir.community_agg_critical_pgb
        pgb_arr  = sorted(fa_ir.pgb_vs_surplus.keys())
        comm_str = (f"{comm_thr:.0f}" if pgb_arr and comm_thr < max(pgb_arr) * 1.05
                    else f">rango (>{max(pgb_arr) if pgb_arr else '?'})")
        agg_str  = (f"{agg_thr:.0f}" if pgb_arr and agg_thr < max(pgb_arr) * 1.05
                    else f">rango (>{max(pgb_arr) if pgb_arr else '?'})")
        lines += [
            "",
            f"**Agentes estables ({len(fa_ir.stable_agents)}/{len(agent_names)}):** "
            f"{', '.join(fa_ir.stable_agents) or 'ninguno'}",
            f"**Umbral comunitario (mediana individual):** {comm_str} COP/kWh",
            f"**Umbral agregado P2P < max(C1,C4):** {agg_str} COP/kWh",
            "",
            "**Tabla Δ_n(pi_gb) — sensibilidad a precio de bolsa:**",
            "",
        ]
        # Header de la tabla sensibilidad
        hdr = "| pi_gb |" + "".join(f" {n} |" for n in agent_names) + " Σ Δ |"
        sep = "|-------|" + "".join("--------|" for _ in agent_names) + "--------|"
        lines += [hdr, sep]
        for pgb_v in sorted(fa_ir.pgb_vs_surplus.keys()):
            row_d = fa_ir.pgb_vs_surplus[pgb_v]
            total = sum(row_d.values())
            sign_t = "+" if total >= 0 else ""
            row = f"| {pgb_v:.0f} |"
            for name in agent_names:
                d = row_d.get(name, 0)
                sign_d = "+" if d >= 0 else ""
                row += f" {sign_d}{d:,.0f} |"
            row += f" {sign_t}{total:,.0f} |"
            lines.append(row)

    lines += [
        "",
        "---",
        "",
        "## 7. Estado de implementación",
        "",
        "### Completado ✅",
        "- Horizonte completo 6144h (MedicionesMTE_v3, 256 días, Abr–Dic 2025)",
        "- Precios XM horarios con patrón intradiario calibrado (`data/xm_prices.py`)",
        "- Análisis sub-períodos laborable/finde × julio/enero (`analysis/subperiod.py`)",
        "- Sensibilidad SA-1/2/3/3b (`analysis/sensitivity.py`)",
        "- Análisis de optimalidad P2P vs C4 hora a hora (`analysis/optimality.py`)",
        "- Factibilidad FA-1/2/3/4 (`analysis/feasibility.py`)",
        "- Bootstrap Kunsch + Wilcoxon (`tests/statistical_tests.py`) — "
        "corrida canónica 2026-06-11 (seed 42): Δ(P2P−C4) significativo en "
        "ambas coberturas (M1 d=0.84, M3 d=0.72)",
        "- GSA Sobol/Saltelli COMPLETADO (n_base=128, 1999/2048 válidas, "
        "2026-06-11): factor_PV domina ganancia/SC; PGB domina IE",
        "- Escenario C5/AGR (CREG 101 099) en comparación, PoF y SA-1/2 "
        "(CAL-37/39)",
        "- **Price of Fairness formal** (`analysis/fairness.py`) — Act 3.3",
        "",
        "### Pendiente 🔲",
        "- Decisiones con asesores: S1-S9 + PGB nominal + NT2 "
        "(`Documentos/preguntas_asesores_S1-S9.md`)",
        "- Verificar LCOE real de inversores (dato de campo, no de código)",
        "",
        "---",
        f"*Generado automáticamente por main_simulation.py · {now}*",
    ]

    os.makedirs(os.path.join(base_dir, "outputs"), exist_ok=True)
    path = os.path.join(base_dir, "outputs", "REPORTE_AVANCES.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"    Reporte asesores → {path}")
    return path


# ── Punto de entrada ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    from data.escalado import lee_factor

    # CRÍTICO en Windows: freeze_support evita que ProcessPoolExecutor
    # re-ejecute este script en cada worker (produce banner duplicado).
    import multiprocessing
    multiprocessing.freeze_support()

    ap = argparse.ArgumentParser(
        description="Simulación P2P — Tesis Brayan López, Udenar 2026")
    ap.add_argument("--data", choices=["synthetic", "real"], default="synthetic")
    ap.add_argument("--full", action="store_true",
                    help="Horizonte completo 6144h")
    ap.add_argument("--analysis", action="store_true",
                    help="Análisis de sensibilidad y factibilidad")
    ap.add_argument("--analisis-ligero", dest="analisis_ligero",
                    action="store_true",
                    help="D27: solo la factibilidad y la robustez (FA-1 a "
                         "FA-4) y las figuras que no vuelven a resolver el "
                         "mercado. Los barridos que sí lo hacen (SA-2, SA-3 "
                         "de tarifa, sub-períodos) ya los cubren la matriz "
                         "de escalado y el análisis global de nivel A; "
                         "modo de las trece corridas del servidor")
    ap.add_argument("--day", type=str, default=None,
                    help="Día específico YYYY-MM-DD (implica --data real, 24h)")
    ap.add_argument("--gsa", action="store_true",
                    help="Ejecutar análisis de sensibilidad global Sobol/Saltelli")
    ap.add_argument("--n-base", type=int, default=64, metavar="N",
                    help="Tamaño base muestra Saltelli (default 64 → 1024 eval.)")
    ap.add_argument("--excluir-agente", default=None, metavar="NOMBRE",
                    help="retira uno o varios miembros de la comunidad, "
                         "separados por coma, antes de armar nada")
    ap.add_argument("--factor-generacion", default="1", metavar="F",
                    help="C-180: multiplica la generacion de todas (acepta 1/7)")
    ap.add_argument("--factor-demanda", default="1", metavar="F",
                    help="C-180: multiplica la demanda de todas (acepta 1/7)")
    ap.add_argument("--escala-agente", default=None, metavar="NOMBRE:F",
                    help="C-180: factor de generacion de una institucion, o "
                         "'neto_cero'; varias separadas por coma")
    ap.add_argument("--neto-cero", action="store_true",
                    help="C-180: cada institucion a su consumo anual neto cero")
    ap.add_argument("--factor-cv", default="1", metavar="F",
                    help="D7: factor sobre el componente de comercializar")
    ap.add_argument("--piso-mecanismo", dest="piso_mecanismo",
                    choices=["c1", "h1", "h2", "p2pcom"], default="c1",
                    help="2026-10-05: el piso del vendedor segun como se "
                         "liquida lo que no vende dentro. c1 (defecto, el "
                         "canon): la autogeneracion individual. h1/h2: el "
                         "fondo de H1/H2 (cesion desde el corte) mas el cargo "
                         "del intercambio (h1: la deduccion de su planta; h2: "
                         "solo en el numeral 2). p2pcom: el fondo del P2P "
                         "colectivo, reparto igual, intercambio exento")
    ap.add_argument("--esquina", dest="esquina",
                    choices=["p2p", "solo1", "solo2", "ninguno"],
                    default="p2p",
                    help="Revision r1 (AE-5): la esquina del factorial de los "
                         "dos supuestos de liquidacion (CANON §14.21). p2p "
                         "(defecto, el canon): los dos. solo1: el residual por "
                         "miembro y lo intercambiado paga kappa*Cv + Theta del "
                         "comprador. solo2: intercambio exento y residual al "
                         "colectivo en el caso 2 con el PDE propio. ninguno: "
                         "las dos cosas. La hoja Resumen NO es la esquina: se "
                         "liquida aparte sobre el almacen")
    ap.add_argument("--max-iter-corte", dest="max_iter_corte", type=int,
                    default=8, metavar="N",
                    help="Revision r1 (B2): tope de iteraciones de --corte-piso "
                         "iterado (8, el de siempre). Con un ciclo de N "
                         "iteraciones, N - 2 da el otro estado del ciclo")
    ap.add_argument("--corte-piso", dest="corte_piso",
                    choices=["mes", "iterado", "secuencial_pronostico",
                             "secuencial_saldo"], default="mes",
                    help="Revision r1 (AE-4): como se fija el corte hx que "
                         "entra en el piso del vendedor. mes (defecto, el "
                         "canon): antes del mercado con los totales del mes. "
                         "iterado: punto fijo con los residuales resueltos. "
                         "secuencial_pronostico / secuencial_saldo: hora a "
                         "hora con el saldo FIFO real y el pronostico lineal "
                         "o el saldo conocido (core/corte_secuencial.py)")
    ap.add_argument("--paper-meters", action="store_true",
                    help="CAL-36: escenario M3 sub-medidores (demanda = circuito "
                         "PV, cobertura ~89%%; mismos medidores del paper CAL-28)")
    ap.add_argument("--out-dir", type=str, default=None, metavar="DIR",
                    help="CAL-43: carpeta destino de outputs/ y graficas/ "
                         "(por defecto, la raiz del repositorio)")
    ap.add_argument("--paso", type=float, default=1.0, metavar="H",
                    help="CAL-46: duracion del paso en horas. 1.0 (defecto) "
                         "es el eje canonico; 0.25 corre la sonda de quince "
                         "minutos. Ver docs/adr/0046-cal46-sonda-quince-"
                         "minutos.md")
    ap.add_argument("--desde", type=str, default=None, metavar="YYYY-MM-DD",
                    help="CAL-46: inicio de la ventana acotada")
    ap.add_argument("--hasta", type=str, default=None, metavar="YYYY-MM-DD",
                    help="CAL-46: fin de la ventana acotada, excluido")
    ap.add_argument("--almacen", default=None, metavar="CARPETA",
                    help="C-161: vuelca la corrida al almacen, con las "
                         "trayectorias de cada hora y sus multiplicadores, "
                         "para poder dibujar cualquier hora sin volver a "
                         "simular. Requiere --metodo acoplado para las "
                         "trayectorias")
    ap.add_argument("--procesos", type=int, default=None, metavar="N",
                    help="C-169: cuantos procesos abre el mercado. Sin la "
                         "bandera se usan TODOS los nucleos utiles, que son "
                         "los que la afinidad permite y no los que la maquina "
                         "declara. Tambien se lee de la variable de entorno "
                         "del lanzador del servidor.")
    ap.add_argument("--plazo-hora", dest="plazo_hora", type=float,
                    default=15.0, metavar="MIN",
                    help="D24: plazo por hora del mercado, en minutos, "
                         "contado desde que la hora empieza a correr. La "
                         "hora que lo pasa queda sin resolver, con su "
                         "motivo, y la corrida sigue. 0 lo desactiva. Solo "
                         "actua en el lazo paralelo.")
    # D48: el defecto se resuelve despues de leer los argumentos, con None
    # como centinela, porque depende de los datos: con datos reales es
    # 'reposo', y con el caso sintetico sigue siendo 'alternado'.
    ap.add_argument("--metodo", choices=["alternado", "acoplado", "reposo"],
                    default=None,
                    help="CAL-48 y D48: 'reposo' resuelve cada hora en el "
                         "reposo del juego regularizado, en forma cerrada "
                         "(DEFECTO con --data real o --day desde el "
                         "2026-09-17); 'acoplado' integra precios y "
                         "cantidades juntos como el modelo base; "
                         "'alternado' es el comportamiento historico y el "
                         "defecto del caso sintetico")
    ap.add_argument("--modo-presupuesto", dest="modo_presupuesto",
                    choices=["sigma", "algoritmo3", "c136"], default=None,
                    help="D50: el presupuesto de precios del reposo. 'sigma' "
                         "(defecto) es la regla de produccion, S = suma de "
                         "[piso + sigma·(techo - piso)]; 'algoritmo3' es la "
                         "regla literal del articulo (techo escalar); 'c136' "
                         "es el arranque de hoy del acoplado, solo para "
                         "comparar. Solo con --metodo reposo.")
    ap.add_argument("--sigma-nivel", dest="sigma_nivel", default=None,
                    metavar="SIGMA",
                    help="D50: la sigma del presupuesto 'sigma', un numero "
                         "entre 0 y 1, o 'base' (defecto), que es (I-1)/I con "
                         "I los compradores de la hora. Solo con --metodo "
                         "reposo y --modo-presupuesto sigma.")
    ap.add_argument("--regla-precio", dest="regla_precio",
                    choices=["uniforme", "puja"], default=None,
                    help="D51: como se liquida a cada comprador. 'uniforme' "
                         "(defecto) es el precio marginal uniforme que "
                         "conserva el ingreso del reposo; 'puja' liquida al "
                         "precio del reposo de cada uno (sensibilidad). Solo "
                         "con --metodo reposo.")
    ap.add_argument("--despacho-vendedores", dest="despacho_vendedores",
                    choices=["piso", "costo", "llenado", "merito"],
                    default=None,
                    help="D63 a D65: que vende cada vendedor y cual es el "
                         "piso del juego. 'piso' (defecto) despacha por el "
                         "piso de cada vendedor con la caminata competitiva, "
                         "y el piso del juego es el del vendedor marginal; "
                         "'costo' despacha por costo b_j creciente (el merito "
                         "de D52, de comparacion); 'llenado' reparte por "
                         "niveles entre todos. En las tres el piso del juego "
                         "es el del marginal, y un vendedor marginal "
                         "minusculo sube el piso de toda la hora: es la "
                         "subasta de precio uniforme, y se mide en M-J. "
                         "'merito' es el nombre viejo de 'costo' y se acepta "
                         "con aviso. Actua con --metodo reposo, y tambien con "
                         "--metodo acoplado y --piso-juego marginal, donde "
                         "fija la regla con que corre la caminata del piso "
                         "(D68).")
    # D71: la rama cuantal. None como centinela, para avisar solo si se pidio
    # sin la via por reposo.
    # R2 (20-dic-2026): las condiciones de estado. None como centinela, para
    # avisar solo si se pidio sin la via por reposo.
    ap.add_argument("--condiciones-estado", dest="condiciones_estado",
                    choices=("simplificadas", "exactas"), default=None,
                    help="R2: las condiciones de estado del paso 4b de la "
                         "forma cerrada. «simplificadas» (defecto, la del "
                         "canon) compara lo que recibe cada comprador; "
                         "«exactas» lo compara pesado por kappa_i = "
                         "piso/(pi_i + 1) + 0,1, en la rama «sobra demanda» "
                         "fuera de la rama cuantal. Solo con --metodo reposo.")
    ap.add_argument("--mu-cuantal", dest="mu_cuantal", type=float,
                    default=None, metavar="MU",
                    help="D71: la temperatura (COP/kWh) del reparto cuantal "
                         "de las horas fragiles, las que la respuesta cuantal "
                         "aparta de la forma cerrada en mas de 1e-3·E; en "
                         "ellas se publica el reposo del juego regularizado "
                         "con esa mu (regimen «cuantal»). 1 (defecto) es la "
                         "mu de D49; 0 apaga la rama y publica la forma "
                         "cerrada en todas las horas. Solo con --metodo "
                         "reposo.")
    ap.add_argument("--permitir-alternado", dest="permitir_alternado",
                    action="store_true",
                    help="CAL-48: permite el horizonte completo por la via "
                         "alternada. Solo para comparar las dos vias; el "
                         "canon va acoplado y hay que declararlo si se usa")
    ap.add_argument("--t-span-acoplado", type=float, default=0.05,
                    metavar="T",
                    help="CAL-48: horizonte del solucionador acoplado")
    ap.add_argument("--rtol-acoplado", dest="rtol_acoplado", type=float,
                    default=1e-6, metavar="RTOL",
                    help="D35: tolerancia relativa del solucionador "
                         "acoplado. 1e-6 (defecto) es identica a la de hoy; "
                         "la sonda de H-79 la aprieta a 1e-7 en produccion "
                         "si esa es la palanca que decide. La tolerancia "
                         "absoluta NO se expone (H-51, regla principal de "
                         "CLAUDE.md) y sigue en 1e-6.")
    ap.add_argument("--horizonte-max-acoplado", dest="horizonte_max_acoplado",
                    type=float, default=0.0, metavar="T",
                    help="D26: si es mayor que cero, el acoplado para por "
                         "estacionario en vez de horizonte fijo, doblando "
                         "--t-span-acoplado hasta este tope. 0 (defecto) lo "
                         "desactiva: una sola resolucion, como hoy. Tiene "
                         "que ser mayor o igual que --t-span-acoplado.")
    ap.add_argument("--presupuesto-eval-acoplado",
                    dest="presupuesto_eval_acoplado", type=int, default=None,
                    metavar="N",
                    help="D36: tope de evaluaciones del integrador por hora "
                         "de la parada por estacionario; no se empieza una "
                         "vuelta que no quepa, y la hora se queda con la "
                         "ultima buena. Entero positivo. Sin la bandera, la "
                         "constante calibrada del motor. Solo tiene efecto "
                         "con --horizonte-max-acoplado.")
    # El defecto se resuelve despues de leer los argumentos, con None como
    # centinela: asi se puede saber si el operador la pidio o no, y avisar
    # solo cuando la pidio sin --metodo acoplado.
    ap.add_argument("--arranque-acoplado", dest="arranque_acoplado",
                    choices=["iguales", "factible"], default=None,
                    help="H-85/D45: con que oferta arranca el solucionador "
                         "acoplado. 'factible' (DEFECTO desde el 2026-09-16) "
                         "reparte en proporcion al deficit de cada comprador, "
                         "sin que ninguno arranque con mas de lo que necesita; "
                         "'iguales' reparte a partes iguales, como "
                         "JoinFinal.m. Solo con --metodo acoplado.")
    ap.add_argument("--criterio-estacionario", dest="criterio_estacionario",
                    choices=["precio", "precio_y_reparto"], default="precio",
                    help="H-86/D47: que mira la parada por estacionario del "
                         "acoplado. 'precio' (defecto) es el criterio de D26, "
                         "identico a hoy; 'precio_y_reparto' exige ademas que "
                         "el reparto entre compradores este quieto, porque un "
                         "precio quieto no implica un reparto quieto. Solo "
                         "tiene efecto con --horizonte-max-acoplado.")
    ap.add_argument("--tol-reparto", dest="tol_reparto", type=float,
                    default=0.01, metavar="TOL",
                    help="H-86/D47: umbral de la medida del reparto, como "
                         "fraccion de la energia transada de la hora. Solo "
                         "tiene efecto con --criterio-estacionario "
                         "precio_y_reparto.")
    # D49 / D50: la dinamica regularizada. None como centinela, para avisar
    # solo si se pidio sin la via acoplada.
    ap.add_argument("--mu-entropia", dest="mu_entropia", type=float,
                    default=None, metavar="MU",
                    help="D49: exploracion entropica del replicador del "
                         "vendedor del acoplado (COP/kWh). 0 (defecto) la "
                         "apaga y la via queda identica a hoy; 1 es el valor "
                         "de la validacion del reposo. Apartamiento declarado "
                         "de JoinFinal.m, para validar el reposo y dibujar la "
                         "convergencia. Solo con --metodo acoplado.")
    ap.add_argument("--nivel-acoplado", dest="nivel_acoplado",
                    choices=["c136", "sigma"], default=None,
                    help="D50: como arrancan los precios del acoplado. "
                         "'c136' (defecto) es el arranque de siempre; 'sigma' "
                         "arranca cada comprador en piso + (I-1)/I·(techo - "
                         "piso) y el jugador virtual en su techo, el "
                         "presupuesto del reposo. Sin el interruptor de "
                         "C-136: una hora con algun techo bajo el piso lanza "
                         "un error y queda sin resolver, con su motivo "
                         "(C-190). Solo con --metodo acoplado.")
    # D68: las dos palancas del piso marginal en el acoplado. None como
    # centinela, por la misma razon que las de D49.
    ap.add_argument("--costo-vendedor", dest="costo_vendedor",
                    choices=["lcoe", "alternativa"], default=None,
                    help="D68: que costo del vendedor entra en la dinamica del "
                         "acoplado. 'lcoe' (defecto) es el costo nivelado b_j, "
                         "el de siempre; 'alternativa' pone el piso piso_j de "
                         "cada vendedor en su lugar, que es lo que D64 usa "
                         "para despachar, en la aptitud del replicador y en el "
                         "termino de la ecuacion 16. Es la palanca de M-B, y "
                         "necesita el piso por vendedor. Solo con --metodo "
                         "acoplado.")
    ap.add_argument("--piso-juego", dest="piso_juego",
                    choices=["minimo", "marginal"], default=None,
                    help="D68: que escalar de piso recibe el juego del "
                         "acoplado. 'minimo' (defecto) es el menor de los "
                         "pisos de la hora, el de siempre (H-49); 'marginal' "
                         "es el piso del vendedor marginal, el p* de la "
                         "caminata competitiva del nucleo (D63). Es la palanca "
                         "de M-A. Solo con --metodo acoplado.")
    ap.add_argument("--competencia", dest="buyer_competition",
                    choices=["aggregate", "matlab", "matrix"],
                    default="aggregate",
                    help="CAL-49: forma del termino de competencia del "
                         "comprador. 'aggregate' (defecto) es la decision "
                         "del 2026-09-06; 'matlab' es la linea activa del "
                         "modelo base; 'matrix' es la ecuacion (11) de la "
                         "version arbitrada")
    ap.add_argument("--no-regulado", dest="exencion_contribucion",
                    action="store_true",
                    help="CAL-47: trata a las cinco como usuarios no regulados. "
                         "La tabla publicada pasa a ser referencia y se lee su "
                         "fila sin la contribucion de solidaridad")
    ap.add_argument("--include-c5", action="store_true",
                    help="CAL-37/39: añade el escenario C5 AGR (CREG 101 099) "
                         "a la comparación, al PoF y a los barridos SA-1/SA-2 "
                         "(FA-2 de la 101 072 no aplica a C5; SA-3 tampoco — "
                         "su pgs sintético no define la tasa no-regulada)")
    args = ap.parse_args()

    # ── CAL-39: validación de combinaciones de flags (antes, combinaciones
    # inválidas se ignoraban en silencio: --gsa descartaba --full/--analysis/
    # --include-c5/--paper-meters sin avisar; --day pisaba --full) ──────────
    if args.gsa and (args.full or args.analysis or args.analisis_ligero
                     or args.include_c5 or args.paper_meters or args.day):
        ap.error("--gsa corre el modelo de referencia sintético y es "
                 "incompatible con --full/--analysis/--analisis-ligero/"
                 "--include-c5/--paper-meters/--day")
    # D27 (tarea 19): --analysis corre el bloque completo (SA-1 a SA-3 y los
    # sub-periodos); --analisis-ligero corre solo FA-1 a FA-4 y las figuras
    # que no vuelven a resolver el mercado. Pedir las dos a la vez no tiene
    # una lectura sin ambigüedad.
    if args.analysis and args.analisis_ligero:
        ap.error("--analysis y --analisis-ligero son mutuamente exclusivos: "
                 "el primero corre el bloque completo (SA-1 a SA-3, "
                 "sub-períodos); el segundo (D27) solo FA-1 a FA-4 y las "
                 "figuras que no resuelven el mercado otra vez")
    if args.day and args.full:
        ap.error("--day y --full son mutuamente exclusivos")
    # Tarea 18, fix1, C.6: NaN pasa la comprobacion de negativo (toda
    # comparacion con NaN es falsa) y el infinito desactivaria el plazo sin
    # decirlo. Se rechazan en voz alta.
    if not math.isfinite(args.plazo_hora):
        ap.error("--plazo-hora va en minutos y tiene que ser un numero "
                 "finito; 0 lo desactiva")
    if args.plazo_hora < 0:
        ap.error("--plazo-hora va en minutos y no puede ser negativo; "
                 "0 lo desactiva")

    # D48: la via de produccion con datos reales es el reposo en forma
    # cerrada. Con datos reales (--data real o --day) y sin --metodo, el
    # metodo es 'reposo', y se anuncia; con --metodo explicito no cambia nada.
    # El caso sintetico conserva 'alternado', su comportamiento historico.
    #
    # El GSA no pasa por `main`: resuelve con su propio `SolverParams` en
    # `analysis/global_sensitivity.py`, por la via alternada. Pedirle el reposo
    # no tiene lectura, y sin esta guarda el error que salia era el de CAL-32,
    # que no dice por que. Las otras vias se ignoran, con aviso.
    if args.gsa and args.metodo == "reposo":
        ap.error("--gsa corre el analisis de sensibilidad global con su "
                 "propio mercado (analysis/global_sensitivity.py, via "
                 "alternada) y no usa --metodo; el reposo no esta disponible "
                 "en el GSA. Quite --metodo reposo")
    if args.gsa and args.metodo is not None:
        print(f"    [D48] AVISO: --metodo {args.metodo} no tiene efecto con "
              f"--gsa: el GSA resuelve con su propio mercado, por la via "
              f"alternada")
    args.metodo, _aviso_metodo = resuelve_metodo(
        args.metodo, datos_reales=(args.data == "real" or bool(args.day)),
        gsa=args.gsa)
    if _aviso_metodo:
        print(f"    [D48] {_aviso_metodo}")
    # CAL-32: la via por reposo supone costo cuadratico nulo. Con datos reales
    # `main` arma a = 0; el caso sintetico del modelo base no lo cumple, y se
    # rechaza aqui, antes de cargar nada. `main` lo vuelve a comprobar para
    # quien la llame desde Python.
    if args.metodo == "reposo" and not (args.data == "real" or args.day):
        _error_a = error_costo_cuadratico(args.metodo,
                                          get_agent_params()["a"])
        if _error_a:
            ap.error(_error_a)
    # D48 a D52: las opciones del reposo. Con None como centinela se sabe si
    # el operador las pidio, para avisar solo cuando no tienen efecto.
    _pedidas = [nombre for nombre, v in (
        ("--modo-presupuesto", args.modo_presupuesto),
        ("--sigma-nivel", args.sigma_nivel),
        ("--regla-precio", args.regla_precio)) if v is not None]
    # N2 (tarea 5b): el despacho NO es solo del reposo. Por la via acoplada con
    # --piso-juego marginal la caminata del piso corre con esa misma regla
    # (D68, menor 5), y es justo la combinacion de las mediciones de M-A:
    # avisar ahi que «no tiene efecto» seria mentir. Se avisa solo cuando de
    # verdad no actua, y el aviso dice donde si actua.
    _despacho_actua = (args.metodo == "reposo"
                       or (args.metodo == "acoplado"
                           and args.piso_juego == "marginal"))
    if _pedidas and args.metodo != "reposo":
        print(f"    [D48] AVISO: {', '.join(_pedidas)} no tiene efecto sin "
              f"--metodo reposo: la via {args.metodo} no usa esas reglas")
    if args.despacho_vendedores is not None and not _despacho_actua:
        _falta = (" sin --piso-juego marginal" if args.metodo == "acoplado"
                  else "")
        print(f"    [D48] AVISO: --despacho-vendedores no tiene efecto con "
              f"--metodo {args.metodo}{_falta}: actua con --metodo reposo, o "
              f"con --metodo acoplado y --piso-juego marginal, donde fija la "
              f"regla de la caminata del piso (D68)")
    # D71: la mu de la rama cuantal. La misma regla de NaN e infinito de las
    # palancas de abajo; el aviso sale solo si se pidio sin la via por reposo,
    # que es la unica que la usa.
    if args.mu_cuantal is not None and (not math.isfinite(args.mu_cuantal)
                                        or args.mu_cuantal < 0):
        ap.error("--mu-cuantal tiene que ser un numero finito y no negativo "
                 "(COP/kWh); 0 apaga la rama cuantal")
    # Revision de la tarea Q, M-1: por debajo de este piso la biseccion no
    # resuelve la exponencial y la corrida acabaria con el codigo 3.
    from core.reposo_mercado import MU_CUANTAL_MIN
    if args.mu_cuantal is not None and 0 < args.mu_cuantal < MU_CUANTAL_MIN:
        ap.error(f"--mu-cuantal entre 0 y {MU_CUANTAL_MIN:g} (COP/kWh) no se "
                 f"resuelve: use 0 para apagar la rama cuantal (la forma "
                 f"cerrada) o un valor de al menos {MU_CUANTAL_MIN:g}")
    if args.mu_cuantal is not None and args.metodo != "reposo":
        print(f"    [D71] AVISO: --mu-cuantal no tiene efecto sin --metodo "
              f"reposo: la via {args.metodo} no pasa por el reposo en forma "
              f"cerrada")
    if args.mu_cuantal is None:
        args.mu_cuantal = 1.0
    if args.condiciones_estado is not None and args.metodo != "reposo":
        print(f"    [R2] AVISO: --condiciones-estado no tiene efecto sin "
              f"--metodo reposo: la via {args.metodo} no pasa por el reposo "
              f"en forma cerrada")
    if args.condiciones_estado is None:
        args.condiciones_estado = "simplificadas"
    if args.modo_presupuesto is None:
        args.modo_presupuesto = "sigma"
    if args.regla_precio is None:
        args.regla_precio = "uniforme"
    if args.despacho_vendedores is None:
        args.despacho_vendedores = "piso"
    elif args.despacho_vendedores == "merito":
        # D64: el alias, traducido aqui para que el registro lo diga una vez.
        print("    [D64] AVISO: --despacho-vendedores merito es el nombre "
              "viejo del despacho por costo b_j (D52); se usa 'costo'. El "
              "defecto de produccion es 'piso', el piso del vendedor "
              "marginal (D63)")
        args.despacho_vendedores = "costo"
    # La sigma: 'base' (o nada) es (I-1)/I; si no, un numero finito en
    # [0, 1]. La misma regla de NaN e infinito de las palancas de abajo.
    if args.sigma_nivel is None or args.sigma_nivel.strip().lower() == "base":
        args.sigma_nivel = None
    else:
        try:
            _sigma = float(args.sigma_nivel)
        except ValueError:
            ap.error(f"--sigma-nivel={args.sigma_nivel!r}: tiene que ser un "
                     f"numero entre 0 y 1 o la palabra 'base' ((I-1)/I)")
        if not math.isfinite(_sigma) or not 0.0 <= _sigma <= 1.0:
            ap.error(f"--sigma-nivel={args.sigma_nivel!r}: tiene que ser un "
                     f"numero finito entre 0 y 1 o la palabra 'base'")
        if args.modo_presupuesto != "sigma":
            ap.error(f"--sigma-nivel solo aplica a --modo-presupuesto sigma, "
                     f"no a {args.modo_presupuesto}")
        args.sigma_nivel = _sigma

    # D35/D26: las dos palancas del acoplado que activa el veredicto de la
    # sonda de H-79. La misma regla de NaN/infinito de --plazo-hora, arriba.
    if not math.isfinite(args.rtol_acoplado) or args.rtol_acoplado <= 0:
        ap.error("--rtol-acoplado tiene que ser un numero finito y positivo")
    if args.rtol_acoplado > 1e-6:
        print(f"    [D35] AVISO: --rtol-acoplado={args.rtol_acoplado:g} "
              f"afloja la tolerancia de produccion (1e-6); la sonda de "
              f"H-79 la aprieta, no la afloja")
    if (not math.isfinite(args.horizonte_max_acoplado)
            or args.horizonte_max_acoplado < 0):
        ap.error("--horizonte-max-acoplado tiene que ser un numero finito "
                 "y no negativo; 0 lo desactiva")
    if (args.horizonte_max_acoplado
            and args.horizonte_max_acoplado < args.t_span_acoplado):
        ap.error("--horizonte-max-acoplado tiene que ser mayor o igual que "
                 "--t-span-acoplado")
    # D36: el presupuesto de la parada. `type=int` ya rechaza lo que no es
    # entero; aqui, el cero y los negativos.
    if (args.presupuesto_eval_acoplado is not None
            and args.presupuesto_eval_acoplado <= 0):
        ap.error("--presupuesto-eval-acoplado tiene que ser un entero "
                 "positivo (evaluaciones del integrador por hora)")
    if (args.presupuesto_eval_acoplado is not None
            and not args.horizonte_max_acoplado):
        print("    [D36] AVISO: --presupuesto-eval-acoplado no tiene efecto "
              "sin --horizonte-max-acoplado: con la parada apagada hay una "
              "sola resolucion por hora")
    # H-85 / D45: el arranque solo existe en el acoplado. El aviso sale si el
    # operador lo PIDIO sin la via acoplada, no por el defecto: desde que el
    # factible es el defecto, avisarlo por su valor saltaria en toda corrida
    # alternada, incluido el caso sintetico de siempre. D48: la via se nombra
    # tal como quedo resuelta, porque con datos reales y sin --metodo ya no es
    # la alternada sino el reposo, que tampoco integra nada.
    if args.arranque_acoplado is not None and args.metodo != "acoplado":
        print(f"    [D45] AVISO: --arranque-acoplado no tiene efecto sin "
              f"--metodo acoplado: la via {args.metodo} no usa el arranque "
              f"del solucionador acoplado")
    if args.arranque_acoplado is None:
        args.arranque_acoplado = "factible"
    # D47: el criterio y su umbral. El umbral es una fraccion positiva, y la
    # misma regla de NaN/infinito de las palancas de arriba.
    if not math.isfinite(args.tol_reparto) or args.tol_reparto <= 0:
        ap.error("--tol-reparto tiene que ser un numero finito y positivo "
                 "(fraccion de la energia transada de la hora)")
    if (args.criterio_estacionario != "precio"
            and not args.horizonte_max_acoplado):
        print("    [D47] AVISO: --criterio-estacionario no tiene efecto sin "
              "--horizonte-max-acoplado: con la parada apagada hay una sola "
              "resolucion por hora y no se declara nada estacionario")
    # D49 / D50: la dinamica regularizada. La misma regla de NaN e infinito de
    # las palancas de arriba; el aviso sale solo si se pidio sin la via
    # acoplada, que es la unica que integra.
    if args.mu_entropia is not None and (not math.isfinite(args.mu_entropia)
                                         or args.mu_entropia < 0):
        ap.error("--mu-entropia tiene que ser un numero finito y no negativo "
                 "(COP/kWh); 0 la apaga")
    _pedidas_d49 = [nombre for nombre, v in (
        ("--mu-entropia", args.mu_entropia),
        ("--nivel-acoplado", args.nivel_acoplado)) if v is not None]
    if _pedidas_d49 and args.metodo != "acoplado":
        print(f"    [D49] AVISO: {', '.join(_pedidas_d49)} no tiene efecto "
              f"sin --metodo acoplado: la via {args.metodo} no integra la "
              f"dinamica")
    if args.mu_entropia is None:
        args.mu_entropia = 0.0
    if args.nivel_acoplado is None:
        args.nivel_acoplado = "c136"
    # D68: las dos palancas del piso marginal, con su propio aviso: pedirlas
    # sin la via acoplada no tiene efecto, y decirlo bajo [D49] nombraria la
    # decision que no es. `argparse` ya rechaza los valores desconocidos.
    _pedidas_d68 = [nombre for nombre, v in (
        ("--costo-vendedor", args.costo_vendedor),
        ("--piso-juego", args.piso_juego)) if v is not None]
    if _pedidas_d68 and args.metodo != "acoplado":
        print(f"    [D68] AVISO: {', '.join(_pedidas_d68)} no tiene efecto "
              f"sin --metodo acoplado: la via {args.metodo} no integra la "
              f"dinamica")
    if args.costo_vendedor is None:
        args.costo_vendedor = "lcoe"
    if args.piso_juego is None:
        args.piso_juego = "minimo"

    # CAL-48, activado el 2026-09-07: la corrida canonica va ACOPLADA.
    #
    # El lazo alternado no resuelve el modelo base y deja el precio pegado a
    # una cota en el 72 % de los casos, frente al 1,2 % del acoplado (H-38).
    # Todo lo que el documento mide sale de la via acoplada, de modo que un
    # canon alternado reportaria un objeto distinto del que el documento
    # describe.
    #
    # Se exige explicito en vez de cambiar el defecto, para que ninguna
    # corrida antigua cambie de comportamiento en silencio. Y se puede
    # forzar, porque comparar las dos vias sobre el horizonte es una medicion
    # legitima; lo que no es legitimo es hacerlo sin querer.
    #
    # D48 (2026-09-17): con datos reales y sin --metodo la via ya es el reposo
    # en forma cerrada, de modo que a este error solo se llega pidiendo la
    # alternada o con el caso sintetico. El mensaje nombra las dos vias
    # admitidas: el reposo, la de produccion, y la acoplada, la dinamica.
    if args.full and args.metodo == "alternado" and not args.permitir_alternado:
        ap.error(
            "La corrida de horizonte completo no va por la via alternada "
            "(CAL-48). Anada --metodo reposo, la via de produccion con datos "
            "reales desde el 2026-09-17 (D48), o --metodo acoplado, la "
            "dinamica del modelo base.\n"
            "  Por que: el lazo alternado deja el precio pegado a una cota en "
            "el 72 % de los casos y no resuelve el modelo base (H-38).\n"
            "  Si de verdad quiere el horizonte alternado, para comparar las "
            "vias, anada --permitir-alternado y declarelo donde publique.")

    # D38: las horas del mercado de la corrida, para el codigo de salida del
    # final. El GSA no pasa por `main` y se queda en None.
    _p2p = None
    if args.gsa:
        from analysis.global_sensitivity import (
            run_sobol_analysis, compute_indices, save_results)
        import multiprocessing
        multiprocessing.freeze_support()
        # CAL-39: el prompt interactivo solo con TTY — bajo nohup/tee el
        # stdin está cerrado e input() reventaba el GSA en el server.
        if args.n_base >= 256 and sys.stdin is not None and sys.stdin.isatty():
            ans = input(
                f"--n-base={args.n_base} genera "
                f"{args.n_base*(2*7+2)} evaluaciones (~5 h). "
                "Confirmar [s/N]: "
            )
            if ans.strip().lower() != "s":
                print("Cancelado.")
                sys.exit(0)
        elif args.n_base >= 256:
            print(f"[gsa] no-TTY: continuando con --n-base={args.n_base} "
                  f"({args.n_base*(2*7+2)} evaluaciones) sin confirmación")
        Y_dict   = run_sobol_analysis(n_base=args.n_base, seed=42, parallel=True)
        idx_dict = compute_indices(Y_dict)
        out_path = save_results(idx_dict, Y_dict=Y_dict)
        print(f"\nGSA completado. Resultados en: {out_path}")
    elif args.day:
        _, _p2p = main(
             use_real_data=True, full_horizon=False,
             run_analysis=(args.analysis or args.analisis_ligero),
             analisis_ligero=args.analisis_ligero,
             single_day=args.day, paper_meters=args.paper_meters,
             include_c5=args.include_c5, out_dir=args.out_dir,
             metodo=args.metodo, t_span_acoplado=args.t_span_acoplado,
             rtol_acoplado=args.rtol_acoplado,
             horizonte_max_acoplado=args.horizonte_max_acoplado,
             presupuesto_eval_acoplado=args.presupuesto_eval_acoplado,
             arranque_acoplado=args.arranque_acoplado,
             criterio_estacionario=args.criterio_estacionario,
             tol_reparto=args.tol_reparto,
             modo_presupuesto=args.modo_presupuesto,
             sigma_nivel=args.sigma_nivel,
             regla_precio=args.regla_precio,
             despacho_vendedores=args.despacho_vendedores,
             mu_entropia=args.mu_entropia,
             nivel_acoplado=args.nivel_acoplado,
             # D68: las dos palancas del piso marginal del acoplado.
             costo_vendedor=args.costo_vendedor,
             piso_juego=args.piso_juego,
             # D71: la rama cuantal del reposo.
             mu_cuantal=args.mu_cuantal,
             # R2: las condiciones de estado del reposo.
             condiciones_estado=args.condiciones_estado,
             almacen=args.almacen,
             procesos=_procesos_pedidos(args),
             plazo_hora=args.plazo_hora,
             buyer_competition=args.buyer_competition,
             exencion_contribucion=args.exencion_contribucion,
             excluir_agente=args.excluir_agente,
             factor_generacion=lee_factor(args.factor_generacion),
             factor_demanda=lee_factor(args.factor_demanda),
             escala_agente=args.escala_agente, neto_cero=args.neto_cero,
             factor_cv=lee_factor(args.factor_cv),
             piso_mecanismo=args.piso_mecanismo,
             esquina=args.esquina, corte_piso=args.corte_piso,
             max_iter_corte=args.max_iter_corte)
    else:
        _, _p2p = main(
             use_real_data=(args.data == "real"),
             full_horizon=args.full,
             run_analysis=(args.analysis or args.analisis_ligero),
             analisis_ligero=args.analisis_ligero,
             paper_meters=args.paper_meters,
             include_c5=args.include_c5, out_dir=args.out_dir,
             paso=args.paso, desde=args.desde, hasta=args.hasta,
             metodo=args.metodo, t_span_acoplado=args.t_span_acoplado,
             rtol_acoplado=args.rtol_acoplado,
             horizonte_max_acoplado=args.horizonte_max_acoplado,
             presupuesto_eval_acoplado=args.presupuesto_eval_acoplado,
             arranque_acoplado=args.arranque_acoplado,
             criterio_estacionario=args.criterio_estacionario,
             tol_reparto=args.tol_reparto,
             modo_presupuesto=args.modo_presupuesto,
             sigma_nivel=args.sigma_nivel,
             regla_precio=args.regla_precio,
             despacho_vendedores=args.despacho_vendedores,
             mu_entropia=args.mu_entropia,
             nivel_acoplado=args.nivel_acoplado,
             # D68: las dos palancas del piso marginal del acoplado.
             costo_vendedor=args.costo_vendedor,
             piso_juego=args.piso_juego,
             # D71: la rama cuantal del reposo.
             mu_cuantal=args.mu_cuantal,
             # R2: las condiciones de estado del reposo.
             condiciones_estado=args.condiciones_estado,
             almacen=args.almacen,
             procesos=_procesos_pedidos(args),
             plazo_hora=args.plazo_hora,
             buyer_competition=args.buyer_competition,
             exencion_contribucion=args.exencion_contribucion,
             excluir_agente=args.excluir_agente,
             factor_generacion=lee_factor(args.factor_generacion),
             factor_demanda=lee_factor(args.factor_demanda),
             escala_agente=args.escala_agente, neto_cero=args.neto_cero,
             factor_cv=lee_factor(args.factor_cv),
             piso_mecanismo=args.piso_mecanismo,
             esquina=args.esquina, corte_piso=args.corte_piso,
             max_iter_corte=args.max_iter_corte)

    # ── D38: el codigo de salida, DESPUES de escribir todo ────────────────
    # `main` ya escribio todas sus salidas y cerro el almacen. Solo aqui, en
    # la linea de ordenes, se decide el codigo: las llamadas a `main` desde
    # pruebas o compuertas no cambian. Con 3, `PARA_EN_FALLO` del lanzador
    # detiene la matriz en vez de seguir con un caso sin mercado.
    if _p2p is not None:
        _codigo, _linea = salida_d38(_p2p, args.metodo)
        print(f"    {_linea}", flush=True)
        sys.exit(_codigo)
