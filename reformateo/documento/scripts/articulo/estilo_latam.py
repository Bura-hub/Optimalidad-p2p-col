"""Identidad visual de las figuras del articulo para IEEE Latin America Transactions.

Este modulo NO duplica el estilo del manuscrito de tesis: lo HEREDA de
`figuras_tesis_estilo.py` (en esta misma carpeta) y sobrescribe unicamente
lo que cambia al pasar del documento de tesis a la plantilla de la revista.

Lo que cambia son exactamente dos cosas:

1. **El ancho de la caja.** La caja se MIDIO sobre la plantilla oficial de la
   revista, no se supuso:

       \\columnwidth = 252.0 pt TeX = 3.48692 in
       \\textwidth   = 516.0 pt TeX = 7.13989 in

   El modulo de tesis usa 3.50 / 7.16, que es el valor redondeado habitual de
   IEEEtran. El desvio es de -0.37 % y -0.28 %: pequeno, pero el modulo base evita
   deliberadamente `bbox_inches='tight'` para que el ancho coincida EXACTO con la
   caja y `\\includegraphics[width=\\columnwidth]` no reescale la tipografia. Si se
   genera a 3.50 y se inserta en 3.48693, LaTeX encoge la figura un 0.37 % y con
   ella todas sus fuentes: los 8 pt declarados se imprimen a 7.97 pt.

2. **El idioma de las etiquetas.** El articulo va en ingles. El diccionario `EN`
   traduce los rotulos recurrentes para que dos figuras del mismo manuscrito no
   usen terminos distintos para lo mismo.

Todo lo demas -paleta Okabe-Ito, tipografia, reglas inviolables de identidad de
serie, salida dual PNG+PDF- se hereda sin tocar.

Uso:
    import sys; sys.path.insert(0, <ruta a este directorio>)
    from estilo_latam import aplicar_rc, figura, guardar, rotulo_panel, EN
    aplicar_rc()
    fig, ax = figura(doble=True, alto=2.8)
    ...
    guardar(fig, DIR / "fig_04_robustez")
"""
from __future__ import annotations

import sys
from pathlib import Path

# ── El modulo base esta en esta misma carpeta ───────────────────────────────
_SCRIPTS_BASE = Path(__file__).resolve().parent
if str(_SCRIPTS_BASE) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_BASE))

import figuras_tesis_estilo as _base                  # noqa: E402

# Re-exportar todo lo heredado, para que los guiones importen solo de aqui.
from figuras_tesis_estilo import (                    # noqa: E402,F401
    COLOR_ACENTO,
    COLOR_ESTADO,
    COLOR_FALLO,
    COLOR_FONDO_BANDA,
    COLOR_NEUTRO,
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
    RC_TESIS,
    anotar,
    aplicar_estilo_ejes,
    color_pi,
    color_seller,
    eje_x_entero,
    espaciar_etiquetas_y,
    figura,
    guardar,
    linea_referencia,
    marker_buyer,
    rotulo_panel,
)

# ── (1) La caja MEDIDA de la plantilla oficial ───────────────────────────────
# Fuente: una prueba de caja compilada con la plantilla oficial de la revista.
# TeX mide en puntos de 1/72.27 in (comprobado: paperwidth 614.295 pt = 8.5 in).
_PT_TEX_POR_PULGADA = 72.27

COLUMNWIDTH_PT = 252.0        # \columnwidth, leido del .log
TEXTWIDTH_PT = 516.0          # \textwidth,   leido del .log

ANCHO_COL = COLUMNWIDTH_PT / _PT_TEX_POR_PULGADA      # 3.48692 in
ANCHO_DOBLE = TEXTWIDTH_PT / _PT_TEX_POR_PULGADA      # 7.13989 in

# `figura()` resuelve estas constantes en el espacio de nombres del modulo BASE
# en el momento de la llamada, de modo que reasignarlas alli es lo que hace que
# la funcion heredada produzca el ancho correcto. Reasignarlas solo aqui no
# tendria efecto alguno.
_base.ANCHO_COL = ANCHO_COL
_base.ANCHO_DOBLE = ANCHO_DOBLE

DPI_PNG = _base.DPI_PNG       # 200; el PDF vectorial es lo que entra al LaTeX


# ── (2) Etiquetas en ingles ──────────────────────────────────────────────────
# Un unico termino por concepto en todo el manuscrito. Si una figura necesita un
# rotulo que no esta aqui, se ANADE aqui antes de usarlo.
EN = {
    # Ejes de tiempo y de mercado
    "hora": "Hour of day",
    "hora_local": "Local hour (America/Bogota)",
    "iteracion": "Stackelberg iteration",
    "tiempo_s": "Pseudo-time (s)",
    "dia": "Day",
    "mes": "Month",
    # Magnitudes
    "precio": "Price (COP/kWh)",
    "precio_equilibrio": "Clearing price (COP/kWh)",
    "energia": "Traded energy (kWh)",
    "potencia": "Power (kW)",
    "beneficio": "Net benefit (COP)",
    "beneficio_m": "Net benefit (MCOP)",
    "bienestar": "Welfare",
    "volumen": "Traded volume (kW)",
    "cobertura": "PV coverage of demand (%)",
    # Metricas
    "autoconsumo": "Self-consumption (SC)",
    "autosuficiencia": "Self-sufficiency (SS)",
    "equidad": "Equity index (IE)",
    "gini": "Gini coefficient",
    # Sensibilidad
    "indice_s1": "First-order index $S_1$",
    "indice_st": "Total index $S_T$",
    "parametro": "Parameter",
    "salida": "Output",
    # Roles y mecanismos
    "vendedor": "Seller",
    "comprador": "Buyer",
    "vendedores": "Sellers",
    "compradores": "Buyers",
    "linea_base": "Grid baseline (B0)",
    "mercado_activo": "Market active",
    "mercado_inactivo": "No market",
    # Coberturas de medicion
    "m1": "M1 - campus totalizers (19.1 %)",
    "m3": "M3 - PV-circuit submeters (91.2 %)",
    # Motores
    "matlab": "Original MATLAB program",
    "python": "Python replica",
    "acoplado": "Coupled ODE solver",
    "alternancia": "Alternating best response",
}

# Nombres de las cinco instituciones tal como deben aparecer en las figuras.
INSTITUCIONES_EN = {
    "Udenar": "Univ. de Narino",
    "Mariana": "Univ. Mariana",
    "UCC": "UCC",
    "HUDN": "Narino Univ. Hospital",
    "Cesmag": "Univ. CESMAG",
}

# Etiquetas de mecanismo, con la nomenclatura del ARTICULO (no la de la tesis).
MECANISMOS_EN = {
    "P2P": "P2P",
    "C1": "C1 (CREG 174/2021)",
    "C4": "C4 (CREG 101 072/2025)",
    "C5": "C5 (CREG 101 099/2026)",
    "B0": "B0 (grid baseline)",
    "C2": "C2 (bilateral PPA)",
    "C3": "C3 (spot)",
}


def aplicar_rc() -> None:
    """Fija los rcParams del articulo. Llamar UNA vez al inicio de cada guion,
    antes de crear cualquier figura. Delega en el modulo base: la tipografia no
    cambia entre la tesis y el articulo, solo la caja y el idioma."""
    _base.aplicar_rc()


def caja(doble: bool = False) -> float:
    """Ancho en pulgadas de la caja de destino. Util para los guiones que
    construyen su figura con `plt.figure` en vez de `figura()`."""
    return ANCHO_DOBLE if doble else ANCHO_COL


def _autocomprobacion() -> None:
    """Verifica que la sobrescritura de la caja llego al modulo base."""
    assert abs(_base.ANCHO_COL - ANCHO_COL) < 1e-9, "la caja no se propago al modulo base"
    assert abs(_base.ANCHO_DOBLE - ANCHO_DOBLE) < 1e-9, "la caja no se propago al modulo base"
    print(f"estilo_latam OK  ANCHO_COL={ANCHO_COL:.5f} in  ANCHO_DOBLE={ANCHO_DOBLE:.5f} in")


if __name__ == "__main__":
    _autocomprobacion()
