"""Pruebas unitarias de errores seguros, CORS y configuración."""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest
from fastapi import FastAPI

from tests._cliente_httpx import TestClient
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.config import _leer_origenes_cors
from app.core.errors import (
    database_http_exception,
    raise_database_error,
    register_exception_handlers,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "backend" / "app" / "core" / "config.py"


class TestErrores:
    def test_integrity_error_409_sin_detalle_interno(self):
        exc = IntegrityError("INSERT secreto", {"x": 1}, Exception("Duplicate entry 'a@b.com'"))
        http = database_http_exception("crear el registro", exc)
        assert http.status_code == 409
        assert "duplicado" in http.detail
        assert "Duplicate entry" not in http.detail
        assert "INSERT secreto" not in http.detail

    def test_error_sqlalchemy_500_seguro(self):
        http = database_http_exception("procesar", OperationalError("SELECT * FROM t", {}, Exception("caída")))
        assert http.status_code == 500
        assert "revertida" in http.detail
        assert "caída" not in http.detail

    def test_raise_database_error_conserva_causa(self):
        with pytest.raises(Exception) as exc:
            raise_database_error("guardar", IntegrityError("x", {}, Exception("duplicado")))
        assert getattr(exc.value, "status_code", None) == 409
        assert isinstance(exc.value.__cause__, IntegrityError)

    def test_handler_global_no_expone_sql(self):
        app = FastAPI()
        register_exception_handlers(app)

        @app.get("/falla")
        def falla():
            raise OperationalError("SELECT password_hash FROM usuarios", {}, Exception("error interno"))

        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.get("/falla")
        assert response.status_code == 500
        body = response.json()
        assert "detail" in body
        assert "password_hash" not in body["detail"]
        assert "SELECT" not in body["detail"]

    def test_handler_global_integrity(self):
        app = FastAPI()
        register_exception_handlers(app)

        @app.get("/conflicto")
        def conflicto():
            raise IntegrityError("INSERT", {}, Exception("Duplicate entry"))

        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.get("/conflicto")
        assert response.status_code == 409


class TestConfiguracion:
    def test_origenes_cors_por_defecto(self, monkeypatch):
        monkeypatch.delenv("CORS_ORIGINS", raising=False)
        assert _leer_origenes_cors() == [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]

    def test_origenes_cors_personalizados(self, monkeypatch):
        monkeypatch.setenv(
            "CORS_ORIGINS",
            "https://app.example.com/, http://localhost:3000,https://app.example.com",
        )
        assert _leer_origenes_cors() == [
            "https://app.example.com",
            "http://localhost:3000",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]

    def test_produccion_exige_jwt_secret(self, monkeypatch, tmp_path):
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
        # Se ejecuta una copia junto a un .env vacío para aislarla del entorno local.
        destino = tmp_path / "app" / "core"
        destino.mkdir(parents=True)
        copia = destino / "config.py"
        copia.write_text(CONFIG.read_text(encoding="utf-8"), encoding="utf-8")
        (tmp_path / ".env").write_text("", encoding="utf-8")
        spec = importlib.util.spec_from_file_location("config_prod_test", copia)
        modulo = importlib.util.module_from_spec(spec)
        with pytest.raises(RuntimeError, match="JWT_SECRET_KEY es obligatorio"):
            spec.loader.exec_module(modulo)

    def test_produccion_con_jwt_secret(self, monkeypatch, tmp_path):
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("JWT_SECRET_KEY", "clave-larga-y-aleatoria-de-prueba-123456")
        destino = tmp_path / "app" / "core"
        destino.mkdir(parents=True)
        copia = destino / "config.py"
        copia.write_text(CONFIG.read_text(encoding="utf-8"), encoding="utf-8")
        (tmp_path / ".env").write_text("", encoding="utf-8")
        spec = importlib.util.spec_from_file_location("config_prod_ok", copia)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        assert modulo.JWT_SECRET_KEY == "clave-larga-y-aleatoria-de-prueba-123456"
        assert modulo.JWT_ALGORITHM == "HS256"
        assert modulo.JWT_EXPIRE_MINUTES == 480
