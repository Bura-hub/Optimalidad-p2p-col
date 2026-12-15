"""Estilo COMÚN de la batería de figuras de convergencia estilo Chacón (Figs 9-11):
trayectorias de precio pi_i(t) MATLAB vs Python sobre los casos 1-3.

Reglas de estilo (fijas, NO improvisar por figura):
- Paleta Okabe-Ito por índice de comprador (colorblind-safe, orden fijo, nunca ciclada).
- Identidad de motor por LINESTYLE ademas de leyenda: MATLAB = solido, Python = discontinuo.
  Nunca distinguir el motor SOLO por color.
- Lineas de referencia/cota (equilibrios, pi_gs/pi_gb) en gris #999 punteado fino,
  con etiqueta directa pequena (nunca solo en la leyenda).
- Un eje por panel (nunca eje-Y dual).
- Leyenda siempre presente. Grid sutil (alpha=0.25).
- Texto (labels, anotaciones, ticks) en negro/gris — nunca en el color de una serie."""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

# ── Paleta Okabe-Ito por índice de comprador (1-indexado, como las columnas pi_i) ──
COLOR_PI = {1: "#0072B2", 2: "#D55E00", 3: "#009E73", 4: "#CC79A7"}

LS_MATLAB = "-"
LS_PYTHON = "--"
LW_SERIE = 1.6
MARKER_FALLO = "x"
COLOR_FALLO = "#D62728"          # rojo, reservado para el marcador de fallo del integrador

COLOR_REF = "#999999"
LS_REF = ":"
LW_REF = 1.2
FS_REF_LABEL = 8.0

COLOR_TEXTO = "#222222"
COLOR_TEXTO_SUAVE = "#555555"

DPI_PNG = 150


def color_pi(i: int) -> str:
    """Color Okabe-Ito del comprador i (1-indexado). Fallback gris si i>4 (no ocurre
    en esta batería: I<=3 en los tres casos)."""
    return COLOR_PI.get(i, "#555555")


# ── Ampliación (figuras fig_full_<caso>): color por VENDEDOR j y
# marcador por comprador i, para los paneles (b) potencia y (d) demanda/
# generación. Se reutiliza deliberadamente el MISMO diccionario Okabe-Ito de
# color_pi (mismo hex para índice 1, 2, 3...) para que un color dado "signifique
# lo mismo" (índice de agente dentro de su rol) en todos los paneles de una
# misma figura fig_full_<caso> -- consistencia entre paneles
# (autorevisión Paso 4). El ROL (vendedor vs comprador) se distingue por el eje/
# panel y por el texto de la leyenda, nunca por un color distinto.
COLOR_SELLER = {1: "#0072B2", 2: "#D55E00", 3: "#009E73", 4: "#CC79A7"}
MARKER_BUYER = {1: "o", 2: "s", 3: "^", 4: "D"}


def color_seller(j: int) -> str:
    """Color del vendedor j (1-indexado) -- mismos hex que color_pi, eje distinto
    (vendedores vs compradores), consistente entre paneles (b) y (d)."""
    return COLOR_SELLER.get(j, "#555555")


def marker_buyer(i: int) -> str:
    """Forma de marcador del comprador i (1-indexado), para desambiguar pares
    P_j_i que comparten color de vendedor en el panel (b)."""
    return MARKER_BUYER.get(i, "x")


# ── Colores de ROL para el panel de bienestar (c): W total / Wj / Wi. Fijos,
# independientes del índice de agente (son series AGREGADAS de la comunidad,
# no series por agente) -- mismos hex que usa visualization/plots.py:plot_convergence
# (Fig 22) para dar continuidad visual con el pipeline de producción.
COLOR_W_TOTAL = "#534AB7"   # morado -- W = Wj + Wi
COLOR_WJ = "#D85A30"        # naranja/rojizo -- vendedores
COLOR_WI = "#378ADD"        # azul -- compradores


def espaciar_etiquetas_y(valores_y: list[float], min_gap: float) -> list[float]:
    """Declutter simple de posiciones y para etiquetas directas: ordena por valor
    y empuja hacia arriba cualquier etiqueta que quede a menos de ``min_gap`` de
    la anterior (mismas unidades que ``valores_y``). Devuelve las posiciones
    AJUSTADAS en el mismo orden de entrada (no ordenado). Uso: panel (b), hasta
    9 pares P_j_i cuyos valores finales pueden caer muy cerca entre sí."""
    orden = sorted(range(len(valores_y)), key=lambda k: valores_y[k])
    ajustado = [0.0] * len(valores_y)
    y_prev = None
    for k in orden:
        y = valores_y[k]
        if y_prev is not None and y < y_prev + min_gap:
            y = y_prev + min_gap
        ajustado[k] = y
        y_prev = y
    return ajustado


def aplicar_estilo_ejes(ax, *, xlabel: str = "", ylabel: str = "", grid_alpha: float = 0.25):
    """Aplica el estilo común de ejes: grid sutil, texto en negro/gris, spines suaves."""
    if xlabel:
        ax.set_xlabel(xlabel, color=COLOR_TEXTO)
    if ylabel:
        ax.set_ylabel(ylabel, color=COLOR_TEXTO)
    ax.grid(alpha=grid_alpha, lw=0.6)
    ax.tick_params(colors=COLOR_TEXTO, labelsize=9)
    for spine in ax.spines.values():
        spine.set_color("#444444")
    ax.set_axisbelow(True)


def linea_referencia(ax, y: float, etiqueta: str, *, x_dato: float | None = None,
                      va: str = "bottom", ha: str = "right", fontsize: float = FS_REF_LABEL,
                      x_frac: float | None = 0.99):
    """Línea horizontal gris punteada con etiqueta directa pequeña (regla: nunca solo
    color, nunca solo leyenda). ``x_dato`` posiciona la etiqueta en coordenadas de
    DATO del eje x (útil para separar etiquetas de líneas cercanas en y); si es None,
    usa ``x_frac`` (fracción del eje, 0-1) con y en coordenadas de dato."""
    ax.axhline(y, color=COLOR_REF, ls=LS_REF, lw=LW_REF, zorder=1)
    if x_dato is not None:
        ax.text(x_dato, y, etiqueta, ha=ha, va=va, fontsize=fontsize,
                 color=COLOR_TEXTO_SUAVE, zorder=5,
                 bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75))
    else:
        ax.text(x_frac, y, f" {etiqueta}", transform=ax.get_yaxis_transform(),
                 ha=ha, va=va, fontsize=fontsize, color=COLOR_TEXTO_SUAVE, zorder=5,
                 bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75))


def eje_x_entero(ax, *, max_nbins: int = 10):
    """Fuerza ticks enteros en el eje x (uso: F2, eje de iteración externa)."""
    ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=max_nbins))


def guardar_figura(fig, ruta_base: Path):
    """Guarda PNG (150 dpi) + PDF. ``ruta_base`` sin extensión."""
    ruta_base = Path(ruta_base)
    ruta_base.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ruta_base.with_suffix(".png"), dpi=DPI_PNG, bbox_inches="tight")
    fig.savefig(ruta_base.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)
    print(f"  escrito {ruta_base.name}.png / .pdf")
