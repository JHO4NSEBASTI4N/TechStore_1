"""Manejo uniforme de errores de base de datos para la API.

Evita exponer trazas o detalles internos de MySQL al cliente y convierte las
violaciones de integridad (duplicados, llaves foráneas, CHECK) en respuestas
HTTP coherentes.
"""

import logging

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

logger = logging.getLogger("techstore.database")


def database_http_exception(accion: str, exc: Exception) -> HTTPException:
    """Convierte una excepción SQLAlchemy en una HTTPException segura."""
    if isinstance(exc, IntegrityError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"No se pudo {accion}: el registro está duplicado o viola "
                "una restricción de integridad de los datos."
            ),
        )
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=(
            f"Error de base de datos al {accion}; la transacción fue revertida. "
            "Intenta nuevamente o contacta al administrador."
        ),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Registra un último resguardo para errores SQLAlchemy no capturados."""

    @app.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(
        request: Request, exc: SQLAlchemyError
    ) -> JSONResponse:
        logger.exception(
            "Error de base de datos no controlado en %s %s",
            request.method,
            request.url.path,
            exc_info=exc,
        )
        http_exc = database_http_exception("procesar la solicitud", exc)
        return JSONResponse(
            status_code=http_exc.status_code,
            content={"detail": http_exc.detail},
        )


def raise_database_error(accion: str, exc: Exception) -> None:
    """Lanza la HTTPException segura correspondiente a un error SQLAlchemy."""
    raise database_http_exception(accion, exc) from exc
