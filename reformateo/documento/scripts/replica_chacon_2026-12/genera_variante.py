"""Encargo V-R (14-dic-2026): una carpeta de corrida del codigo MATLAB original
de Chacon et al. (`Documentos/copy/JoinFinal.m`) sobre el caso de seis agentes
publicado (Chacon et al., SEGAN 45 (2026) 102114, Tablas 2 y 4). Actividad 1.1.

QUE HACE. Copia `JoinFinal.m` a RUNS/NOMBRE, byte a byte, y le aplica solo los
reemplazos de linea que se le pidan (ninguno = el original intacto). Escribe
al lado el Excel que el codigo lee en su linea 3,
`Demandaóptima_Comunidad8pp.xlsx`, que NO esta en `Documentos/copy/` (alli
solo hay el `6pp`, cuyas filas no son las de las Tablas 2 y 4). El Excel lleva
en sus 24 filas los literales Glim y Dopt de la tabla de la hora pedida, de
modo que la fila t = 14 que el codigo lee (linea 46) es la del caso, sin tocar
esa linea. Deja `cambios.txt` con las sha256 del original y de la copia y cada
linea cambiada (vieja --> nueva).

Uso:
    python genera_variante.py RUNS NOMBRE HORA [N=linea_nueva ...]
HORA es 14 o 22. N es el numero de linea (desde 1) del original.
SIN DATOS REALES: solo literales publicados.
"""
import hashlib
import os
import sys
from pathlib import Path

import openpyxl

RAIZ = Path(__file__).resolve().parents[4]
ORIGINAL = RAIZ / "Documentos" / "copy" / "JoinFinal.m"
# SEGAN 45 (2026) 102114, Tabla 2 (p. 12) y Tabla 4 (p. 13): G_klim y D*
CASOS = {"14": ([2.844, 3.738, 0.539, 0.624, 0.0, 0.0],
                [1.183, 0.516, 0.56, 3.467, 0.259, 0.114]),
         "22": ([2.844, 0.770, 0.0, 1.760, 0.0, 0.0],
                [3.421, 1.295, 0.534, 0.379, 0.262, 0.208])}


def main():
    runs, nombre, hora = sys.argv[1:4]
    reps = sys.argv[4:]
    d = Path(runs) / nombre
    d.mkdir(parents=True, exist_ok=True)
    raw = ORIGINAL.read_bytes()
    lineas = raw.split(b"\n")
    cambios = []
    for r in reps:
        n, nuevo = r.split("=", 1)
        n = int(n)
        viejo = lineas[n - 1]
        lineas[n - 1] = nuevo.encode("utf-8") + (b"\r" if viejo.endswith(b"\r") else b"")
        cambios.append(f"l.{n}: {viejo.decode('utf-8', 'replace').rstrip()}  -->  {nuevo}")
    out = b"\n".join(lineas)
    (d / "JoinFinal.m").write_bytes(out)
    G, D = CASOS[hora]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append([f"Glim{k}" for k in range(1, 7)] + [f"D{k}{k}" for k in range(1, 7)])
    for _ in range(24):
        ws.append(G + D)
    wb.save(d / "Demandaóptima_Comunidad8pp.xlsx")
    with open(d / "cambios.txt", "w", encoding="utf-8") as f:
        f.write(f"hora={hora}\nsha256_original={hashlib.sha256(raw).hexdigest()}\n"
                f"sha256_variante={hashlib.sha256(out).hexdigest()}\n")
        f.write("\n".join(cambios) if cambios else "SIN CAMBIOS (copia byte a byte)")
        f.write("\n")
    print(d, "cambios:", len(cambios))


if __name__ == "__main__":
    main()
