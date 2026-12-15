"""
Arma el paquete que se lleva al servidor.

Sirve cuando el arbol de trabajo tiene cambios que el servidor no tiene por
el clon. Recoge exactamente los ficheros que las mediciones necesitan y los
mete en un tar.gz, junto con un manifiesto que dice de que arbol salieron.

No toca git ni el indice: solo lee ficheros y escribe el archivo.

Uso:
    python modelo_base/empaquetar.py
    python modelo_base/empaquetar.py --salida /ruta/al/paquete.tar.gz
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import tarfile
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# Lo que el servidor necesita y no viene del repositorio. Se enumera a mano
# a proposito: un comodin acabaria metiendo mediciones viejas y cache.
NUCLEO = [
    "core/coupled_ode_convergence.py",   # las tres formas de competencia
    "core/replicator_buyers.py",         # idem, y la nota corregida
    "core/ems_p2p.py",                   # metodo y t_span acoplado
    "core/market_prep.py",               # techo vectorial
    "core/settlement.py",                # cotas vectoriales
    "core/opciones_externas.py",         # permuta y pisos
    "data/cedenar_tariff.py",            # dos comercializadores, no regulados
    "data/tarifas_asc_mensual.csv",      # tarifas de ASC
    "data/xm_prices.py",                 # el techo de escasez y su guarda
    "data/precios_bolsa_xm_api.csv",     # la serie de bolsa, que el techo acota
    # La tabla de techos cubre todo el horizonte: un mes fuera de la tabla es
    # un error.
    "data/precios_escasez_creg.csv",
    # La serie de contratos de XM que usa C5 (precios_contratos.py). El
    # .gitignore excluye los .xlsx, asi que no llega con el clon: sin ella
    # toda corrida con --include-c5 falla al arrancar. Se descarga de XM.
    "data/XM_Energía y Precios transados en contratos con destino a "
    "Mercado Regulado y No Regulado.xlsx",
    "main_simulation.py",
    # La corrida canonica toca ademas la comparacion y la liquidacion
    "scenarios/comparison_engine.py",
    # El Anexo 4 de la CREG 101 072 y el escalado de la comunidad. Sin estos,
    # la matriz y las pruebas de mas abajo fallan con ImportError.
    "data/escalado.py",                        # escala la comunidad
    "data/capacidad_instalada.py",             # el numeral del art. 25
    "data/base_case_data.py",                  # parametros del caso sintetico
    "data/preprocessing.py",                   # PAPER_METER_DEMAND_CONFIG
    "data/xm_data_loader.py",                  # MTEDataLoader; lo usa paso_a_paso.carga
    "analysis/coincidencia.py",                # factor de coincidencia
    "analysis/feasibility.py",                 # FA-3: riesgo de desercion
    "scenarios/scenario_c1_creg174.py",        # C1: Anexo 4, permuta y excedente
    "scenarios/scenario_c3_spot.py",           # C3
    "scenarios/scenario_c4_creg101072.py",     # C4 mensual y P2P_colectivo
    "scenarios/scenario_c5_agr_creg101099.py", # C5, Resolucion 101 099
    "scenarios/scenario_p2p_colectivo.py",     # el reparto en dos niveles
    # La equidad por periodo de cada caso.
    "analysis/equidad_periodo.py",
    # El nucleo del reposo en forma cerrada, que el motor importa, y el
    # almacen, con la columna `precio_reposo` en los flujos.
    "core/reposo_mercado.py",
    "core/almacen.py",
]
SONDAS = [
    "reformateo/documento/scripts/estilo.py",
    "reformateo/documento/scripts/sonda/paso_a_paso.py",
    "reformateo/documento/scripts/sonda/recoge.py",         # plazo por tarea
    # El oraculo del Anexo 4
    "reformateo/documento/scripts/sonda/oraculo_anexo4.py",  # lo importa el test
    # La comparacion de los dos arranques del acoplado. La corre la accion
    # `arranque` y la importa su prueba.
    "reformateo/documento/scripts/sonda/compara_arranque.py",
    # El resumen del costo del criterio sobre el reparto. Lo corre la accion
    # `convergencia`, al final de la campana.
    "reformateo/documento/scripts/sonda/censo_convergencia.py",
    # La compuerta de salida de cada caso de `matriz_reposo` y
    # `barrido_sigma`, y la comparacion con la matriz anterior. Las corre el
    # lanzador y las importan sus pruebas.
    "reformateo/documento/scripts/sonda/compuertas_matriz_reposo.py",
    "reformateo/documento/scripts/sonda/compara_matriz_reposo.py",
    # El arnes acelerado de la validacion de la forma cerrada y sus
    # guiones de medicion, que corre la accion `validacion_reposo`. El arnes es
    # una copia del lado derecho del motor con la aceleracion k, y su primera
    # orden de la noche comprueba que no se desvio; sin estos ficheros la
    # accion no arranca. `paso_a_paso.py` (arriba) es su cargador de horas.
    "reformateo/documento/scripts/sonda/consenso/arnes.py",
    "reformateo/documento/scripts/sonda/consenso/caso_publicado_chacon.py",
    "reformateo/documento/scripts/sonda/consenso/preparacion.py",
    "reformateo/documento/scripts/sonda/consenso/corre_mediciones.py",
    "reformateo/documento/scripts/sonda/consenso/veredicto.py",
    "reformateo/documento/scripts/sonda/consenso/selecciona_horas.py",
    "reformateo/documento/scripts/sonda/consenso/medicion_regimenes.py",
    "reformateo/documento/scripts/sonda/consenso/medicion_merito_vendedores.py",
    "reformateo/documento/scripts/sonda/consenso/medicion_suma_no_cabe.py",
    "reformateo/documento/scripts/sonda/consenso/medicion_estabilidad.py",
    "reformateo/documento/scripts/sonda/consenso/medicion_mu.py",
    "reformateo/documento/scripts/sonda/consenso/medicion_chacon.py",
    "reformateo/documento/scripts/sonda/consenso/README.md",
    # La liquidacion por institucion de cada caso.
    "reformateo/documento/scripts/liquidacion.py",
]
COMPUERTAS = [
    "tests/gate_c138_bienestar_comprador.py",
    "tests/gate_cal47_solucionador.py",
    "tests/gate_cal46_paso_horario.py",
    "tests/gate_cal49_competencia.py",
    "tests/gate_python310.py",
    "tests/gate_h45_techo_por_comprador.py",
    "tests/gate_h46_peso_virtual.py",
    "tests/gate_c146_techo_en_el_juego.py",       # el techo llega al juego
    "tests/gate_c151_participacion_motor.py",     # la restriccion de participar
    "tests/gate_h55_bienestar_precio.py",         # el bienestar no arbitra
    "tests/gate_c156_plazo_por_tarea.py",         # el plazo por tarea corta
    "tests/golden_test_sofia.py",
    # Las del almacen y del contrato.
    "tests/gate_almacen.py",
    "tests/gate_almacen_cruzado.py",
    "tests/gate_cal51_contrato.py",
    "tests/gate_cal52_contrato_interno.py",
    "tests/gate_c164_autoconsumo_autosuficiencia.py",
    # El Anexo 4 y el escalado. El desglose horario corre con --horas 48 en
    # `compuertas` y con 72 (su defecto) en `humo_linux`.
    "tests/gate_c165_desglose_horario.py",
    "tests/test_anexo4_tramo.py",
    "tests/test_escalado_umbrales.py",
    "tests/test_p2p_residual_art25.py",
    "tests/test_c4_mensual_norma.py",
    "tests/test_p2p_colectivo.py",
    "tests/test_c5_101099.py",
    "tests/test_mensual_suma_total.py",
    "tests/test_coincidencia.py",
    "tests/test_c3_costos_mem.py",
    "tests/test_plazo_por_hora.py",
    "tests/test_analisis_ligero.py",
    "tests/test_fa3_cumplimiento.py",
    "tests/test_analysis_numeral2.py",
    "tests/test_palancas_acoplado.py",     # importa tests/gate_c165_desglose_horario
    "tests/test_oraculo_anexo4.py",        # importa la sonda oraculo_anexo4
    "tests/test_presupuesto_acoplado.py",  # importa main_simulation
    "tests/test_piso_P.py",                # importa el desglose horario
    "tests/test_arranque_acoplado.py",     # importa el desglose horario
    "tests/test_compara_arranque.py",      # importa la sonda
    "tests/test_criterio_reparto.py",      # importa el desglose horario
    "tests/test_censo_convergencia.py",    # importa la sonda
    "tests/test_reposo_mercado.py",        # el nucleo del reposo
    "tests/test_reposo_motor.py",          # la via por reposo en el motor
    "tests/test_compuertas_matriz_reposo.py",  # la compuerta de salida
    "tests/test_compara_matriz_reposo.py",     # la comparacion con la matriz anterior
    # La dinamica regularizada y su compuerta. `compuertas` la corre con
    # -k "not lenta" (las dos horas rapidas); las dos lentas van aparte, con
    # las ordenes del docstring de la compuerta. La prueba importa la
    # compuerta, de modo que las dos viajan.
    "tests/test_dinamica_regularizada.py",
    "tests/gate_reposo_cero_dinamica.py",
    # Que el arnes de la validacion no se desvio del motor. Rapida y
    # sin datos reales (usa el caso publicado y los literales de
    # `test_reposo_mercado.py`, que ya viaja).
    "tests/test_arnes_consenso.py",
    # El trabajador falso con que esa prueba mata el pool; la prueba
    # lo importa, y los procesos del pool tambien.
    "tests/_trabajador_falso_consenso.py",
]
LANZADOR = [
    "modelo_base/run_servidor.sh",
    "modelo_base/MONTAJE_SERVIDOR.md",
]


# El arbol de Windows tiene finales de linea CRLF: asi los deja el checkout.
# Llevados tal cual a Linux, bash lee un retorno de carro pegado a la ultima
# opcion de `set` y responde «invalid option».
#
# El paquete se NORMALIZA a LF al armarlo. Es el sitio correcto: el arbol
# local se queda como esta y lo que viaja es siempre valido en el destino.
TEXTO = {".sh", ".py", ".md", ".csv", ".tex", ".txt", ".cfg", ".toml", ".yml"}

# Construidos con chr() a proposito: un literal con barra invertida
# no sobrevive a un heredoc del shell.
CRLF = (chr(13) + chr(10)).encode()
LF = chr(10).encode()


def contenido(p: Path) -> bytes:
    """Los bytes que van al paquete, con LF si el fichero es de texto."""
    crudo = p.read_bytes()
    if p.suffix.lower() in TEXTO:
        return crudo.replace(CRLF, LF)
    return crudo


def sha(p: Path) -> str:
    h = hashlib.sha256()
    h.update(contenido(p))          # la huella es la de lo que VIAJA
    return h.hexdigest()[:16]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", default=None)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    marca = datetime.now().strftime("%Y-%m-%d_%H%M")
    destino = Path(args.salida) if args.salida else (
        RAIZ / "modelo_base" / f"paquete_modelo_base_{marca}.tar.gz")

    todos = NUCLEO + SONDAS + COMPUERTAS + LANZADOR
    faltan = [f for f in todos if not (RAIZ / f).exists()]
    if faltan:
        print("  faltan ficheros, no se empaqueta:")
        for f in faltan:
            print(f"    {f}")
        raise SystemExit(1)

    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                                cwd=RAIZ, capture_output=True, text=True,
                                check=True).stdout.strip()
        rama = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"],
                              cwd=RAIZ, capture_output=True, text=True,
                              check=True).stdout.strip()
    except Exception:
        commit, rama = "desconocido", "desconocida"

    lineas = [
        "Paquete de mediciones del modelo base",
        f"armado el {datetime.now():%Y-%m-%d %H:%M}",
        f"sobre la rama {rama}, commit {commit}",
        "",
        "ATENCION: estos ficheros NO estan commiteados. El commit de arriba",
        "es el del arbol del que salieron, no el que los contiene.",
        "",
        f"{'sha256':>16s}  {'bytes':>9s}  fichero",
    ]
    for f in todos:
        p = RAIZ / f
        lineas.append(f"{sha(p):>16s}  {p.stat().st_size:9d}  {f}")

    manifiesto = RAIZ / "modelo_base" / "MANIFIESTO.txt"
    manifiesto.write_text("\n".join(lineas) + "\n", encoding="utf-8")

    destino.parent.mkdir(parents=True, exist_ok=True)
    import io

    def mete(tar, ruta: Path, nombre: str) -> None:
        datos = contenido(ruta)
        info = tar.gettarinfo(str(ruta), arcname=nombre)
        info.size = len(datos)               # cambia al normalizar
        if nombre.endswith(".sh"):
            info.mode |= 0o111               # ejecutable, por si acaso
        tar.addfile(info, io.BytesIO(datos))

    with tarfile.open(destino, "w:gz") as tar:
        for f in todos:
            mete(tar, RAIZ / f, f)
        mete(tar, manifiesto, "modelo_base/MANIFIESTO.txt")

    mb = destino.stat().st_size / 1e6
    print(f"  paquete: {destino}")
    print(f"  {len(todos) + 1} ficheros · {mb:.2f} MB")
    print(f"  rama {rama} · commit {commit}")
    print()
    print("  En el servidor:")
    print("    tar xzf paquete_modelo_base_*.tar.gz -C /ruta/al/repo")
    print("    bash modelo_base/run_servidor.sh entorno")
    print("    bash modelo_base/run_servidor.sh compuertas")
    print("    bash modelo_base/run_servidor.sh humo_linux     # antes de la matriz")
    print("    bash modelo_base/run_servidor.sh arranque       # los dos arranques, E0 y E4")
    print("    bash modelo_base/run_servidor.sh convergencia   # el costo del criterio del reparto")
    print("    bash modelo_base/run_servidor.sh matriz_reposo  # las 13 corridas por reposo, con su compuerta de salida")
    print("    bash modelo_base/run_servidor.sh barrido_sigma  # las 13 con sigma 0, 0,5 y 1, despues")
    print("    bash modelo_base/run_servidor.sh validacion_reposo  # reposo verificado o regla declarada")
    print("  (antes de nada, SECO=1 bash modelo_base/run_servidor.sh matriz_reposo imprime")
    print("   las ordenes sin ejecutar ninguna)")


if __name__ == "__main__":
    main()
