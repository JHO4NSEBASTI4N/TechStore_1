"""Cliente de pruebas compatible con Starlette antiguas y nuevas.

Starlette 1.x intenta importar ``httpx2`` y, si no lo encuentra, usa ``httpx``
con una advertencia. Cuando no hay ninguno de los dos lanza un ``RuntimeError``
poco descriptivo. Este módulo centraliza el import y, si faltan las
dependencias, muestra cómo instalarlas.
"""

from __future__ import annotations

import warnings

_MENSAJE = """
Falta el cliente HTTP que necesita starlette.testclient para las pruebas.

Instala las dependencias de prueba del proyecto (incluye httpx y httpx2):

    python -m pip install -r tests/requirements.txt

Si solo quieres agregar el cliente a un entorno existente:

    python -m pip install httpx httpx2

No basta con tener pytest instalado: estos paquetes son propios de la suite.
""".strip()

try:
    with warnings.catch_warnings():
        # Starlette avisa cuando solo encuentra ``httpx``; no es un fallo real.
        warnings.simplefilter("ignore")
        from fastapi.testclient import TestClient  # noqa: F401
except ModuleNotFoundError as exc:  # httpx / httpx2 ausentes
    raise ModuleNotFoundError(
        f"{exc}\n\n{_MENSAJE}"
    ) from exc
except RuntimeError as exc:  # Starlette detecta la ausencia y lanza RuntimeError
    raise RuntimeError(f"{exc}\n\n{_MENSAJE}") from exc

__all__ = ["TestClient"]
