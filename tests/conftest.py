"""
Configuración global de pytest.

Forza UTF-8 en stdout para Windows: el modo `--capture=no` (fijado en
pytest.ini para evitar el bug de captura de pytest 9.0.2 + Python 3.13.7)
expone los caracteres Unicode (█, ░) de la barra de progreso de
`core/ems_p2p.py`; sin esto, el codec cp1252 trunca con UnicodeEncodeError.

CAL-39 (2026-06-10): se usa ``reconfigure()`` EN SITIO en lugar de
reemplazar ``sys.stdout`` con un TextIOWrapper nuevo. El reemplazo dejaba
huérfano al wrapper original; el recolector de basura cerraba el buffer
compartido y el terminal de pytest (que conserva la referencia original)
moría con "I/O operation on closed file" en un punto aleatorio de la
suite — por eso la suite completa nunca había podido correr de una sola
pasada en Windows.
"""
import sys

if sys.platform == "win32":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

import pytest


def _regimen_restituido():
    """Devuelve el regimen tarifario global a como estaba.

    `aplicar_regimen_no_regulado` y `forzar_comercializador` mutan
    `INSTITUTION_PROFILE` en sitio. Sin esto, una prueba que los llama le
    cambia la tarifa a las siguientes y el resultado depende del orden.
    """
    from data.cedenar_tariff import INSTITUTION_PROFILE
    antes = dict(INSTITUTION_PROFILE)
    yield
    INSTITUTION_PROFILE.clear()
    INSTITUTION_PROFILE.update(antes)


# Dos alcances: el de modulo cubre lo que cambian los fixtures de modulo, que
# se preparan antes que los de cada prueba.
@pytest.fixture(scope="module", autouse=True)
def _regimen_por_modulo():
    yield from _regimen_restituido()


@pytest.fixture(autouse=True)
def _regimen_por_prueba():
    yield from _regimen_restituido()
