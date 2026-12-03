"""Repositorio de acceso a datos para movimientos_inventario (Kardex)."""

from datetime import datetime

from sqlalchemy.orm import Session, joinedload

from app.models.movimiento_inventario import MovimientoInventario


def listar_movimientos(
    db: Session,
    id_producto: int | None = None,
    tipo_movimiento: str | None = None,
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
    limite: int = 200,
) -> list[MovimientoInventario]:
    query = db.query(MovimientoInventario).options(
        joinedload(MovimientoInventario.producto),
        joinedload(MovimientoInventario.usuario),
        joinedload(MovimientoInventario.compra),
        joinedload(MovimientoInventario.venta),
    )
    if id_producto is not None:
        query = query.filter(MovimientoInventario.id_producto == id_producto)
    if tipo_movimiento:
        query = query.filter(MovimientoInventario.tipo_movimiento == tipo_movimiento)
    if fecha_desde:
        query = query.filter(MovimientoInventario.fecha_movimiento >= fecha_desde)
    if fecha_hasta:
        query = query.filter(MovimientoInventario.fecha_movimiento <= fecha_hasta)
    return (
        query.order_by(MovimientoInventario.id_movimiento.desc())
        .limit(limite)
        .all()
    )


def obtener_movimiento_por_id(
    db: Session, id_movimiento: int
) -> MovimientoInventario | None:
    """Obtiene un movimiento con sus relaciones para la respuesta del ajuste."""
    return (
        db.query(MovimientoInventario)
        .options(
            joinedload(MovimientoInventario.producto),
            joinedload(MovimientoInventario.usuario),
            joinedload(MovimientoInventario.compra),
            joinedload(MovimientoInventario.venta),
        )
        .filter(MovimientoInventario.id_movimiento == id_movimiento)
        .first()
    )


def totales(db: Session) -> dict:
    """Cuenta movimientos y suma unidades por sentido del flujo."""
    from sqlalchemy import case, func

    entrada = MovimientoInventario.stock_nuevo > MovimientoInventario.stock_anterior
    fila = (
        db.query(
            func.count(MovimientoInventario.id_movimiento),
            func.sum(case((entrada, 1), else_=0)),
            func.sum(
                case(
                    (
                        entrada,
                        MovimientoInventario.stock_nuevo
                        - MovimientoInventario.stock_anterior,
                    ),
                    else_=0,
                )
            ),
            func.sum(
                case(
                    (
                        ~entrada,
                        MovimientoInventario.stock_anterior
                        - MovimientoInventario.stock_nuevo,
                    ),
                    else_=0,
                )
            ),
            func.count(func.distinct(MovimientoInventario.id_producto)),
            func.max(MovimientoInventario.fecha_movimiento),
        )
        .one()
    )
    total, entradas, unidades_in, unidades_out, productos, ultimo = fila
    return {
        "total_movimientos": int(total or 0),
        "entradas": int(entradas or 0),
        "salidas": int(total or 0) - int(entradas or 0),
        "unidades_ingresadas": int(unidades_in or 0),
        "unidades_egresadas": int(unidades_out or 0),
        "productos_con_movimiento": int(productos or 0),
        "ultimo_movimiento": ultimo,
        "diferencia_compra_venta": int(unidades_in or 0) - int(unidades_out or 0),
    }
