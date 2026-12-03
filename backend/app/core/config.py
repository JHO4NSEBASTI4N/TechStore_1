"""Configuración general del backend TechStore (variables de entorno)."""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger("techstore.config")

BASE_DIR = Path(__file__).resolve().parents[2]  # apunta a backend/
load_dotenv(BASE_DIR / ".env")

APP_ENV: str = (os.getenv("APP_ENV") or "development").strip().lower()

_default_dev_secret = "techstore-sena-clave-secreta-cambiar-en-produccion-2026"
JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY") or _default_dev_secret
if JWT_SECRET_KEY == _default_dev_secret:
    if APP_ENV == "production":
        raise RuntimeError(
            "JWT_SECRET_KEY es obligatorio cuando APP_ENV=production. "
            "Define una clave larga y aleatoria en backend/.env."
        )
    logger.warning(
        "JWT_SECRET_KEY no está definida; se usa una clave de desarrollo. "
        "Configura backend/.env antes de desplegar."
    )

JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM") or "HS256"
JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES") or "480")

# Porcentaje de ganancia aplicado al costo para sugerir el precio de venta.
# Es solo un valor por defecto: el administrador puede cambiarlo en cada producto.
MARGEN_GANANCIA_DEFECTO: float = float(
    os.getenv("MARGEN_GANANCIA_DEFECTO") or "30"
)


def _leer_origenes_cors() -> list[str]:
    """Lee CORS_ORIGINS separado por comas y conserva los orígenes locales."""
    configurados = os.getenv("CORS_ORIGINS", "")
    origenes = list(
        dict.fromkeys(
            origen.strip().rstrip("/")
            for origen in configurados.split(",")
            if origen.strip()
        )
    )
    for origen in ("http://localhost:5173", "http://127.0.0.1:5173"):
        if origen not in origenes:
            origenes.append(origen)
    return origenes


CORS_ORIGINS: list[str] = _leer_origenes_cors()