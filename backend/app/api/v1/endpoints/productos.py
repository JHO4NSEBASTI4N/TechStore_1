"""Endpoints CRUD para Productos (/api/v1/productos) con existencias, roles y auditoría."""

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import MARGEN_GANANCIA_DEFECTO
from app.core.security import obtener_ip_cliente, require_roles
from app.database.conexion import get_db
from app.models.usuario import Usuario
from app.schemas.producto import (
    ProductoCreate,
    ProductoOut,
    ProductoUpdate,
    VerificacionNombreOut,
    VerificacionSkuOut,
)
from app.services import producto_service

router = APIRouter(prefix="/productos", tags=["Productos"])

todos_roles = require_roles("administrador", "vendedor", "bodeguero")
solo_admin = require_roles("administrador")


@router.get("/", response_model=list[ProductoOut], summary="Listar productos")
def listar_productos(
    id_categoria: int | None = Query(default=None, gt=0),
    estado: Literal["activo", "inactivo"] | None = Query(default=None),
    buscar: str | None = Query(default=None, description="Buscar por nombre, SKU o marca"),
    solo_bajo_stock: bool = Query(default=False, description="Solo stock_actual <= stock_minimo"),
    db: Session = Depends(get_db),
    _: Usuario = Depends(todos_roles),
):
    return producto_service.listar(
        db,
        id_categoria=id_categoria,
        estado=estado,
        buscar=buscar,
        solo_bajo_stock=solo_bajo_stock,
    )


@router.get(
    "/bajo-stock",
    response_model=list[ProductoOut],
    summary="Consultar productos con stock bajo",
)
def listar_productos_bajo_stock(
    db: Session = Depends(get_db),
    _: Usuario = Depends(todos_roles),
):
    return producto_service.listar(db, estado="activo", solo_bajo_stock=True)


# --- Validaciones en tiempo real (antes de enviar el formulario) -------------
# Se declaran antes de "/{id_producto}" para que FastAPI no interprete
# "verificar-sku" como un identificador numérico.


@router.get(
    "/configuracion-precios",
    summary="Porcentaje de ganancia por defecto para calcular el precio de venta",
)
def configuracion_precios(_: Usuario = Depends(solo_admin)):
    return {
        "margen_ganancia_defecto": MARGEN_GANANCIA_DEFECTO,
        "porcentajes_sugeridos": [20, 25, 30, 35, 40],
        "formula": "precio_venta = precio_compra x (1 + porcentaje / 100)",
        "descripcion": (
            "Porcentaje de ganancia sobre el costo. Ejemplo: costo 1.000.000 "
            "con 30 % sugiere un precio de venta de 1.300.000."
        ),
    }


@router.get(
    "/verificar-sku",
    response_model=VerificacionSkuOut,
    summary="Verificar en tiempo real si un código SKU está disponible",
)
def verificar_sku(
    sku: str = Query(..., min_length=1, max_length=50),
    excluir_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    _: Usuario = Depends(solo_admin),
):
    return producto_service.verificar_sku(db, sku, excluir_id=excluir_id)


@router.get(
    "/verificar-nombre",
    response_model=VerificacionNombreOut,
    summary="Verificar en tiempo real si el producto ya está registrado",
)
def verificar_nombre(
    nombre: str = Query(..., min_length=1, max_length=150),
    marca: str = Query(..., min_length=1, max_length=80),
    id_categoria: int | None = Query(default=None, gt=0),
    id_proveedor: int | None = Query(default=None, gt=0),
    excluir_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    _: Usuario = Depends(solo_admin),
):
    return producto_service.verificar_nombre(
        db,
        nombre=nombre,
        marca=marca,
        id_categoria=id_categoria,
        id_proveedor=id_proveedor,
        excluir_id=excluir_id,
    )


@router.get(
    "/{id_producto}",
    response_model=ProductoOut,
    summary="Consultar un producto por ID",
)
def obtener_producto(
    id_producto: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(todos_roles),
):
    return producto_service.obtener(db, id_producto)


@router.get(
    "/{id_producto}/existencias",
    summary="Consultar existencias disponibles de un producto",
)
def consultar_existencias_producto(
    id_producto: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(todos_roles),
):
    return producto_service.consultar_existencias(db, id_producto)


@router.post(
    "/",
    response_model=ProductoOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un nuevo producto",
)
def crear_producto(
    datos: ProductoCreate,
    request: Request,
    db: Session = Depends(get_db),
    actor: Usuario = Depends(solo_admin),
):
    return producto_service.crear(
        db, datos, actor=actor, direccion_ip=obtener_ip_cliente(request)
    )


@router.put(
    "/{id_producto}",
    response_model=ProductoOut,
    summary="Actualizar un producto existente",
)
def actualizar_producto(
    id_producto: int,
    datos: ProductoUpdate,
    request: Request,
    db: Session = Depends(get_db),
    actor: Usuario = Depends(solo_admin),
):
    return producto_service.actualizar(
        db, id_producto, datos, actor=actor, direccion_ip=obtener_ip_cliente(request)
    )


@router.patch(
    "/{id_producto}/desactivar",
    response_model=ProductoOut,
    summary="Desactivar un producto (borrado lógico)",
)
def desactivar_producto(
    id_producto: int,
    request: Request,
    db: Session = Depends(get_db),
    actor: Usuario = Depends(solo_admin),
):
    return producto_service.desactivar(
        db, id_producto, actor=actor, direccion_ip=obtener_ip_cliente(request)
    )


@router.delete(
    "/{id_producto}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar un producto sin historial comercial",
)
def eliminar_producto(
    id_producto: int,
    request: Request,
    db: Session = Depends(get_db),
    actor: Usuario = Depends(solo_admin),
):
    producto_service.eliminar(
        db, id_producto, actor=actor, direccion_ip=obtener_ip_cliente(request)
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)

