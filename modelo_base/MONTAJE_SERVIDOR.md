# Montaje del modelo en un servidor Linux

Guía para correr las corridas largas del modelo (la matriz de trece casos, el
análisis de sensibilidad global y las validaciones) con
`modelo_base/run_servidor.sh`. Todas las órdenes se dan desde la raíz del
repositorio.

## Qué hace falta

| Pieza | De dónde |
|---|---|
| Código del proyecto | El repositorio, en la etiqueta que se quiera reproducir |
| `MedicionesMTE_v3/` | Las mediciones del proyecto MTE. No son públicas y se piden a los autores. Van en la raíz con ese nombre, o donde indique `MTE_ROOT` |
| `data/XM_Energía y Precios transados en contratos con destino a Mercado Regulado y No Regulado.xlsx` | La serie de precios de contratos de XM, pública. El `.gitignore` excluye los `.xlsx`. Sin ella, toda corrida con `--include-c5` falla al arrancar |
| El canon (`Documentos/canon_2026-09/`) y las corridas previas (`SALIDAS_SERVIDOR/`) | Solo para las acciones que comparan con la matriz canónica (`MATRIZ_CANON=...`) y para los guiones de cifras. No son públicos |

## Paso 1. El entorno exacto

Con versiones distintas del integrador, el mismo dato puede dar un resultado
distinto. Las corridas usan el entorno de `requirements-lock.txt`, con
Python 3.13.

Si el servidor ya tiene Python 3.13:

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements-lock.txt
```

Si no lo tiene, `uv` lo instala en el directorio del usuario, sin tocar el
Python del sistema ni pedir permisos de administrador:

```bash
python3 -m pip install --user uv
python3 -m uv python install 3.13
python3 -m uv venv --seed --python 3.13 .venv
python3 -m uv pip install --python .venv/bin/python -r requirements-lock.txt
```

La comprobación de versiones:

```bash
.venv/bin/python -c "import sys, numpy, scipy, pandas; print(sys.version.split()[0], numpy.__version__, scipy.__version__, pandas.__version__)"
```

Tiene que imprimir las versiones de `requirements-lock.txt`. El lanzador toma
`.venv/bin/python` por su cuenta. La acción `entorno` del lanzador instala
`requirements.txt`, con las versiones libres, y no se corre sobre el entorno
exacto.

**Las cifras entre máquinas se comparan solo con el mismo entorno.** Con
versiones distintas, una diferencia entre dos máquinas no dice nada del
modelo: puede venir del integrador.

## Paso 2. Las mediciones

Los cargadores buscan por defecto `MedicionesMTE_v3` en la raíz del
repositorio. Con otro nombre o en otra ruta, la variable de entorno es
obligatoria:

```bash
export MTE_ROOT=$PWD/MedicionesMTE_v3
```

Las acciones de la matriz la exigen y se detienen si falta.

## Paso 3. Medir

Las corridas largas se lanzan dentro de `tmux`, con la salida redirigida a un
fichero y sin tubería:

```bash
tmux new -s corridas
bash modelo_base/run_servidor.sh compuertas
bash modelo_base/run_servidor.sh matriz_reposo > modelo_base/logs/matriz_reposo.consola 2>&1
# Ctrl-b d para salir y dejar tmux vivo
```

Cada orden escribe su registro fechado en `modelo_base/logs/`. Cada registro
abre con el commit en uso, el número de ficheros versionados con cambios y la
orden exacta. La cabecera de `run_servidor.sh` lista todas las acciones y sus
variables.

Con `SECO=1` delante, cualquier acción imprime las órdenes que correría sin
ejecutar ni escribir nada:

```bash
SECO=1 bash modelo_base/run_servidor.sh matriz_reposo
```

## Paso 4. Traer los resultados

```bash
bash modelo_base/run_servidor.sh recoger matriz_reposo
```

Deja un `modelo_base/resultados_<fecha>.tar.gz` con las salidas y los
registros de esa acción, y comprueba que lo que estaba en disco llegó al tar.
Se descomprime en la raíz del repositorio de la máquina de trabajo.

Si los cambios del árbol de trabajo no llegan al servidor por el clon,
`python modelo_base/empaquetar.py` arma un tar con los ficheros que las
mediciones necesitan y un manifiesto con la huella de cada uno.

## El análisis de sensibilidad global

`gsa_directo` corre el análisis de Sobol directo sobre el reposo en doce casos
(CV2 queda solo en la compuerta del punto base). Cada evaluación liquida
también H1, el autogenerador colectivo de crédito mutualizado. La acción se
niega a usar una carpeta con corridas sin la columna `H1`, y `GSA_SALIDAS`
tiene que estar dentro de `SALIDAS_SERVIDOR/`.

De día, primero las pruebas, el punto base y el humo, sin el Sobol:

```bash
tmux new -s gsa
export MTE_ROOT=$PWD/MedicionesMTE_v3
export MATRIZ_CANON=SALIDAS_SERVIDOR/matriz_reposo
export GSA_SALIDAS=SALIDAS_SERVIDOR/gsa_directo_h1_2026-10-04
SECO=1 bash modelo_base/run_servidor.sh gsa_directo
SOLO_HUMO=1 TOPE_NOCHE_H=10 bash modelo_base/run_servidor.sh gsa_directo
```

El humo imprime el plan de la noche, con los casos que caben en
`TOPE_NOCHE_H` horas. Con 16 procesos, los doce casos tardan unas seis horas.
De noche, en la misma sesión de `tmux`:

```bash
TOPE_NOCHE_H=10 bash modelo_base/run_servidor.sh gsa_directo
```

Si el humo aplazó casos, la acción imprime al final la orden de la noche
siguiente, con la misma `GSA_SALIDAS` exportada:

```bash
CASOS="<los que quedaron>" bash modelo_base/run_servidor.sh gsa_directo
```

## La contención

El lanzador está pensado para un servidor que comparte la máquina con otros
servicios. Antes de hacer nada, cada acción se vuelve a lanzar a sí misma:

- encerrada en la mitad alta de los núcleos (`taskset`), con la prioridad
  mínima de CPU (`nice 19`) y de disco (`ionice`, clase ociosa).
- con un tope duro de memoria para todo el árbol de procesos
  (`systemd-run --user --scope -p MemoryMax=... -p MemorySwapMax=0`).
- con los procesos del mercado recortados a los núcleos del tramo.

Las variables que la controlan:

| Variable | Qué hace |
|---|---|
| `CONTENCION=0` | Quita el encierro. Solo con los demás servicios parados o avisados |
| `NUCLEOS_TESIS=24-31` | Otro tramo de núcleos |
| `MEMORIA_TESIS=16G` | El tope duro de memoria del árbol (16G por defecto) |
| `PROCS=N` | Los procesos del mercado, como mucho la mitad de los núcleos |
| `SIN_LINGER_OK=1` | Permite arrancar sin `linger` fuera de `tmux` o `screen` |
| `DIA_OK=1` | Permite lanzar de día las acciones que por defecto van de noche |
| `ESTADO_SERVIDOR=<guion>` | Un guion que comprueba que los demás servicios responden antes de empezar. Si no existe, se avisa y se sigue |

**`linger`.** El tope de memoria vive en el gestor de servicios del usuario,
que se detiene al cerrarse la última sesión si el usuario no tiene `linger`.
Por eso, sin `linger`, el lanzador se niega a arrancar fuera de `tmux` o
`screen`.

**El lanzador exporta `OMP_NUM_THREADS=1`.** Un guion externo que cuente
núcleos con `nproc` tiene que llamarse con
`env -u OMP_NUM_THREADS -u OMP_THREAD_LIMIT`, o verá un solo núcleo.

## Cómo retomar

Un caso que sale con código distinto de cero, o cuya compuerta de salida
falla, detiene la cadena con sus salidas escritas. Se retoma sin repetir lo
que ya corrió:

| Acción | Cómo se retoma |
|---|---|
| `matriz_reposo`, `matriz_mecanismo`, `barrido_sigma` | `DESDE=<caso>` |
| `gsa_directo` | `DESDE=<caso>`. Dentro del caso, el guion sigue con `--reanudar` |
| `validacion_ampliada`, `dinamica_extrema` | `RETOMA=<k>`, desde la corrida `k` del plan |
| `validacion_reposo` | `PASOS="3 4"`, solo los pasos que fallaron |
| `revision_r1_resuelta` | `SIN_COMPUERTAS=1 RETOMA_PASO=<VAR=valor> RETOMA_CASO=<caso>`, como dice el propio lanzador al detenerse |
| `equidad_caja` | `REANUDAR=1` |

Un `DESDE` que no es ninguno de los casos se rechaza antes de correr nada.

## Lo que el lanzador no hace

- **No interpreta los resultados.** Deja cifras, registros y compuertas en
  verde o en rojo.
- **No sustituye al canon.** Una corrida nueva solo cambia las cifras citables
  cuando se registra con su huella.
