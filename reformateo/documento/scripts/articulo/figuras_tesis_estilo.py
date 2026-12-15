"""Identidad visual UNICA de las figuras que entran al manuscrito de tesis.

Extiende `estilo_convergencia.py` (la batería de validación) en vez de duplicarlo:
un mismo color significa lo mismo en las figuras de la batería y en las del
manuscrito. Lo que este módulo añade es lo específico del DOCUMENTO:

- Ancho de caja: el documento LaTeX es `IEEEtran[letterpaper,journal]`, es decir
  dos columnas. `ANCHO_COL` = 3,5 pulgadas es el ancho de UNA columna
  (`\\columnwidth`) y `ANCHO_DOBLE` = 7,16 pulgadas el de la caja completa
  (`\\textwidth`, entorno `figure*`). Las figuras se AUTORAN a su tamaño final,
  de modo que `\\includegraphics[width=...]` no reescale la tipografía.
- Tipografía dimensionada para lectura a 1:1 en esa caja.
- Salida simultánea en PNG (rasterizado, para el Markdown) y PDF (vectorial,
  para el LaTeX), con el mismo nombre base.

Regla heredada e inviolable: la identidad de una serie nunca se codifica SOLO
por color (siempre color + estilo de línea, marcador o etiqueta directa), la
paleta es segura para daltonismo y nunca se cicla, hay un solo eje por panel y
el texto va en negro/gris, jamás del color de una serie.

"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from estilo_convergencia import (  # noqa: F401  (re-exportados a propósito)
    COLOR_FALLO,
    COLOR_PI,
    COLOR_REF,
    COLOR_SELLER,
    COLOR_TEXTO,
    COLOR_TEXTO_SUAVE,
    COLOR_WI,
    COLOR_WJ,
    COLOR_W_TOTAL,
    LS_MATLAB,
    LS_PYTHON,
    LS_REF,
    LW_REF,
    LW_SERIE,
    MARKER_BUYER,
    MARKER_FALLO,
    aplicar_estilo_ejes as _aplicar_estilo_ejes_base,
    color_pi,
    color_seller,
    eje_x_entero,
    espaciar_etiquetas_y,
    linea_referencia,
    marker_buyer,
)

# ── Caja de texto del documento (IEEEtran letterpaper, journal, dos columnas) ──
ANCHO_COL = 3.50      # pulgadas — \columnwidth
ANCHO_DOBLE = 7.16    # pulgadas — \textwidth (entorno figure*)

DPI_PNG = 200         # por encima del 150 de la batería: el PNG va al Markdown

# ── Colores adicionales de rol, para las figuras nuevas del manuscrito ──
COLOR_ACENTO = "#B02418"     # rojo oscuro — resaltar el subconjunto bajo estudio
COLOR_NEUTRO = "#7A7A7A"     # gris medio — el resto de la población
COLOR_FONDO_BANDA = "#0072B2"  # azul Okabe-Ito, siempre con alpha bajo

# Estados de un contraste (usados en las figuras de invariancia y de ciclo).
COLOR_ESTADO = {
    "cumple": "#009E73",     # verde Okabe-Ito
    "incumple": "#D55E00",   # naranja Okabe-Ito
    "neutro": COLOR_NEUTRO,
}

# ── Tipografía. Se aplica como rcParams para que TODAS las figuras del
# manuscrito compartan tamaños, sin que cada script los redefina. ──
RC_TESIS = {
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans"],
    "font.size": 8.0,
    "axes.titlesize": 8.5,
    "axes.labelsize": 8.0,
    "xtick.labelsize": 7.0,
    "ytick.labelsize": 7.0,
    "legend.fontsize": 7.0,
    "figure.titlesize": 9.5,
    "axes.linewidth": 0.7,
    "lines.linewidth": 1.4,
    "legend.frameon": True,
    "legend.framealpha": 0.85,
    "legend.edgecolor": "#CCCCCC",
    "legend.borderpad": 0.35,
    "legend.handlelength": 1.9,
    "savefig.facecolor": "white",
    "figure.facecolor": "white",
    "pdf.fonttype": 42,      # TrueType incrustado: el PDF queda editable/buscable
    "ps.fonttype": 42,
}


def aplicar_estilo_ejes(ax, *, xlabel: str = "", ylabel: str = "", grid_alpha: float = 0.25):
    """Estilo común de ejes, con los tamaños de tick del MANUSCRITO.

    El ayudante homónimo de la batería fija el tamaño de los rótulos de tick en
    9 puntos, valor pensado para sus figuras a lienzo libre. En la caja de este
    documento pisaría los 7 puntos que declara ``RC_TESIS``, de modo que dos
    figuras del mismo capítulo saldrían con tipografía distinta según qué
    ayudante hubiera llamado cada script. Esta envoltura delega en el original y
    después restituye el tamaño declarado, tomándolo de los rcParams vigentes en
    lugar de repetir la constante."""
    _aplicar_estilo_ejes_base(ax, xlabel=xlabel, ylabel=ylabel, grid_alpha=grid_alpha)
    ax.tick_params(axis="x", labelsize=plt.rcParams["xtick.labelsize"])
    ax.tick_params(axis="y", labelsize=plt.rcParams["ytick.labelsize"])


def aplicar_rc() -> None:
    """Fija los rcParams del manuscrito. Llamar UNA vez al inicio de cada script
    generador, antes de crear cualquier figura."""
    plt.rcParams.update(RC_TESIS)


def figura(*, doble: bool = False, alto: float = 2.6, **kwargs):
    """Crea una figura con el ancho exacto de la caja de destino.

    ``doble=False`` produce una figura de una columna (3,5 pulgadas); ``True``,
    una que cruza las dos columnas (7,16 pulgadas). ``alto`` va en pulgadas.
    Los argumentos restantes se pasan a ``plt.subplots``."""
    ancho = ANCHO_DOBLE if doble else ANCHO_COL
    return plt.subplots(figsize=(ancho, alto), **kwargs)


def rotulo_panel(ax, letra: str, *, dx: float = -0.02, dy: float = 1.06) -> None:
    """Rótulo (a), (b), (c)... en la esquina superior izquierda del panel, en
    negro. Convención de los informes de referencia: el pie de figura los cita
    con esa misma letra entre paréntesis."""
    ax.text(dx, dy, f"({letra})", transform=ax.transAxes, ha="left", va="bottom",
            fontsize=8.5, fontweight="bold", color=COLOR_TEXTO)


def anotar(ax, x, y, texto: str, *, ha: str = "left", va: str = "bottom",
           fontsize: float = 6.8, con_caja: bool = True):
    """Anotación en coordenadas de dato, en gris, opcionalmente sobre una caja
    blanca semitransparente para que no compita con las series."""
    bbox = dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.8) if con_caja else None
    return ax.text(x, y, texto, ha=ha, va=va, fontsize=fontsize,
                   color=COLOR_TEXTO_SUAVE, zorder=6, bbox=bbox)


def guardar(fig, ruta_base: Path, *, ajustar: bool = True) -> Path:
    """Guarda PNG (200 dpi) + PDF vectorial con el mismo nombre base.

    ``ajustar=True`` aplica ``tight_layout`` antes de guardar. Se evita
    ``bbox_inches='tight'`` a propósito: recortaría el lienzo y el ancho final
    dejaría de coincidir con la caja de texto declarada, que es justamente lo
    que este módulo garantiza."""
    ruta_base = Path(ruta_base)
    ruta_base.parent.mkdir(parents=True, exist_ok=True)
    if ajustar:
        fig.tight_layout(pad=0.4)
    fig.savefig(ruta_base.with_suffix(".png"), dpi=DPI_PNG)
    fig.savefig(ruta_base.with_suffix(".pdf"))
    plt.close(fig)
    print(f"  escrito {ruta_base.name}.png / .pdf")
    return ruta_base
