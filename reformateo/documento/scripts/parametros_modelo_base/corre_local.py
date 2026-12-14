"""Corre un guion de parametros_modelo_base con la salida en otra carpeta.

K-11 (revisión del 14-dic-2026). Los guiones recuperados del servidor
escriben en `comun.OUT` = SALIDAS_SERVIDOR/parametros_modelo_base_2026-10-24/,
que ahora guarda las salidas del servidor del 5-nov. Este envoltorio no toca
los guiones (su sha256 queda igual al del servidor): importa `comun`, cambia
`comun.OUT` y `comun.LOGS` a la carpeta pedida y ejecuta el guion como
`__main__`. Todos los guiones leen `comun.OUT` al llamar, no al importar
(salvo t1_servidor.py, que no se corre en local).

Uso:  .venv/Scripts/python.exe -u corre_local.py SALIDA guion.py [args ...]
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import comun  # noqa: E402


def main() -> int:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    salida = Path(sys.argv[1]).resolve()
    guion = (AQUI / sys.argv[2]).resolve()
    if not guion.is_file():
        raise FileNotFoundError(guion)
    if "SALIDAS_SERVIDOR" in salida.parts:
        raise ValueError("la salida local no va en SALIDAS_SERVIDOR/")
    salida.mkdir(parents=True, exist_ok=True)
    comun.OUT = salida
    comun.LOGS = salida / "logs"
    if guion.name == "junta.py":
        # junta.py escribe las rutas de HUELLAS_propuestas.csv relativas a
        # comun.SALIDAS; aquí, relativas a la carpeta madre de la salida
        # (p. ej. «parametros_modelo_base_2026-12-14/...»). Solo junta: los
        # demás guiones leen con comun.SALIDAS las entradas del canon.
        comun.SALIDAS = salida.parent
    print(f"corre_local: {guion.name} -> {salida}", flush=True)
    sys.argv = [str(guion)] + sys.argv[3:]
    runpy.run_path(str(guion), run_name="__main__")  # sale con sys.exit
    return 0


if __name__ == "__main__":
    sys.exit(main())
