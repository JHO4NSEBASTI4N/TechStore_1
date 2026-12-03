# TechStore

Sistema web para gestión de inventario, compras, ventas, usuarios, auditoría y reportes. El backend usa **FastAPI + SQLAlchemy + MySQL/MariaDB** y el frontend **React + TypeScript + Vite**.

## Requisitos

- Python 3.11 o superior.
- Node.js 20 o superior.
- MySQL 8 / MariaDB 10.4 o superior.

## 1. Base de datos

Importa el script principal en un servidor vacío:

```bash
mysql -u root -p < backend/app/database/techstore_db.sql
```

> El script elimina y vuelve a crear `techstore_db`. No lo ejecutes sobre una base con información que debas conservar.

Si ya tienes una base creada con una versión anterior del proyecto, aplica la migración (costos históricos y proveedor de productos):

```bash
mysql -u root -p < backend/app/database/migracion_costos_historicos.sql
```

La migración es idempotente: se puede ejecutar más de una vez sin duplicar columnas.

## 2. Backend

Copia la plantilla de variables y ajusta las credenciales:

```bash
cp backend/.env.example backend/.env
```

Configura como mínimo `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` y `JWT_SECRET_KEY`.

Instala dependencias y levanta la API desde la raíz del repositorio:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python backend/app/inicializar_claves.py
uvicorn app.main:app --reload --app-dir backend
```

- API: `http://127.0.0.1:8000`
- Swagger: `http://127.0.0.1:8000/docs`
- Salud: `http://127.0.0.1:8000/api/v1/health`

Usuarios de prueba (solo para ambiente académico/local): `admin@techstore.com`, `vendedor@techstore.com` y `bodega@techstore.com`. Sus claves se asignan con `inicializar_claves.py`.

## 3. Frontend

En otra terminal:

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Abre `http://localhost:5173`. Si el backend usa otra dirección, cambia `VITE_API_URL` en `frontend/.env.local` (sin incluir `/api/v1`).

Comandos útiles:

```bash
npm run build   # compilación de producción
npm run lint    # análisis estático
npm run preview # vista previa del build
```

## 4. Pruebas

La suite automatizada crea su propia base temporal, carga el esquema, aplica la migración y la elimina al terminar. No toca `techstore_db`:

```bash
python -m pip install -r tests/requirements.txt
pytest
```

Para medir cobertura (queda en `docs/evidencias/cobertura_backend/`):

```bash
pytest --cov=app --cov-report=term-missing \
  --cov-report=html:docs/evidencias/cobertura_backend \
  --cov-report=xml:docs/evidencias/cobertura_backend.xml
```

Detalle de categorías, variables de entorno y alcance en `tests/README.md`.

Scripts manuales complementarios, con la base importada, las claves inicializadas y el backend corriendo:

```bash
python backend/app/probar_conexion.py
python backend/app/probar_api.py
python tests/test_regresiones.py
```

Reto integrador de la guía (requiere una base limpia para que los totales coincidan exactamente con el enunciado):

```bash
TECHSTORE_API_URL=http://127.0.0.1:8000/api/v1 \
TECHSTORE_RETO_OUTPUT=docs/evidencias/reto_integrador.json \
python tests/reto_integrador.py
```

Las pruebas funcionales de la Actividad 7 están en `backend/app/probar_api.py`; la matriz documental y la trazabilidad frente a la guía están en `docs/MATRIZ_PRUEBAS_SENA.md` y `docs/TRAZABILIDAD_GUIA_SENA.md`.

## Notas de seguridad y configuración

- `backend/.env` no debe versionarse ni compartirse. El repositorio incluye únicamente `backend/.env.example`. Si una versión anterior del repositorio ya lo tiene versionado, retíralo del índice sin borrarlo localmente con `git rm --cached backend/.env`.
- En `APP_ENV=production`, el backend exige una `JWT_SECRET_KEY` real; no arranca con la clave de desarrollo.
- `CORS_ORIGINS` acepta una lista separada por comas.
- **El stock no se digita en el formulario de productos**: el alta nace con 0 y las existencias solo cambian con compras, ventas o ajustes desde el módulo **Inventario**, que muestra el historial completo (qué pasó, cuánto cambió, stock antes → después y responsable).
- **El precio de venta se calcula automáticamente**: `precio_venta = precio_compra × (1 + % ganancia)`. El porcentaje por defecto es `MARGEN_GANANCIA_DEFECTO` (30 en `backend/.env`) y el administrador puede elegir otro (20, 25, 35, 40 o uno propio) al registrar el producto. Es el método de *markup sobre el costo* que usa el comercio; no equivale al margen sobre el precio de venta.
- **No se permiten productos repetidos**: si coinciden categoría, proveedor, nombre y marca (ignorando mayúsculas, tildes y espacios), la API responde 409 aunque el SKU sea distinto.
- **Validación en tiempo real**: al escribir el código o el nombre, el formulario consulta `/productos/verificar-sku` y `/productos/verificar-nombre` y muestra el resultado antes de guardar.
- Cada detalle de compra/venta conserva el costo histórico usado por los reportes; cambiar el costo actual de un producto no altera la utilidad de operaciones anteriores.
