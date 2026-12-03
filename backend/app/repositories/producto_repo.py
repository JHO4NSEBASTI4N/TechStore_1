"""Repositorio de acceso a datos para la tabla productos."""

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.texto import normalizar
from app.models.producto import Producto


def listar_productos(
    db: Session,
    buscar: str | None = None,
    id_categoria: int | None = None,
    estado: str | None = None,
    solo_bajo_stock: bool = False,
) -> list[Producto]:
    query = db.query(Producto).options(
        joinedload(Producto.categoria), joinedload(Producto.proveedor)
    )

    if buscar:
        patron = f"%{buscar.strip()}%"
        query = query.filter(
            or_(
                Producto.nombre.ilike(patron),
                Producto.sku.ilike(patron),
                Producto.marca.ilike(patron),
            )
        )
    if id_categoria is not None:
        query = query.filter(Producto.id_categoria == id_categoria)
    if estado:
        query = query.filter(Producto.estado == estado)
    if solo_bajo_stock:
        query = query.filter(Producto.stock_actual <= Producto.stock_minimo)

    return query.order_by(Producto.id_producto.asc()).all()


def obtener_por_id(db: Session, id_producto: int) -> Producto | None:
    return (
        db.query(Producto)
        .options(joinedload(Producto.categoria), joinedload(Producto.proveedor))
        .filter(Producto.id_producto == id_producto)
        .first()
    )


def obtener_por_sku(db: Session, sku: str) -> Producto | None:
    return db.query(Producto).filter(Producto.sku == sku).first()


def _clave_comercial(
    id_categoria: int, id_proveedor: int, nombre: str, marca: str
) -> tuple[int, int, str, str]:
    return (id_categoria, id_proveedor, normalizar(nombre), normalizar(marca))


def obtener_duplicado(
    db: Session,
    *,
    id_categoria: int,
    id_proveedor: int,
    nombre: str,
    marca: str,
    excluir_id: int | None = None,
) -> Producto | None:
    """Busca un producto equivalente aunque tenga otro código SKU.

    Dos productos se consideran el mismo cuando coinciden en categoría,
    proveedor, nombre y marca (sin distinguir mayúsculas, tildes ni espacios).
    """
    duplicado = _obtener_por_clave_en_sql(
        db,
        id_categoria=id_categoria,
        id_proveedor=id_proveedor,
        nombre=normalizar(nombre),
        marca=normalizar(marca),
        excluir_id=excluir_id,
    )
    if duplicado:
        return duplicado

    # Respaldo en Python: cubre datos cargados con espacios internos dobles.
    candidatos = (
        db.query(Producto)
        .filter(
            Producto.id_categoria == id_categoria,
            Producto.id_proveedor == id_proveedor,
        )
        .all()
    )
    buscada = (normalizar(nombre), normalizar(marca))
    for candidato in candidatos:
        if excluir_id is not None and candidato.id_producto == excluir_id:
            continue
        if (normalizar(candidato.nombre), normalizar(candidato.marca)) == buscada:
            return candidato
    return None


def _obtener_por_clave_en_sql(
    db: Session,
    *,
    id_categoria: int,
    id_proveedor: int,
    nombre: str,
    marca: str,
    excluir_id: int | None = None,
) -> Producto | None:
    query = db.query(Producto).filter(
        Producto.id_categoria == id_categoria,
        Producto.id_proveedor == id_proveedor,
        func.lower(Producto.nombre) == nombre,
        func.lower(Producto.marca) == marca,
    )
    if excluir_id is not None:
        query = query.filter(Producto.id_producto != excluir_id)
    return query.first()


def crear_producto(db: Session, producto: Producto) -> Producto:
    db.add(producto)
    db.commit()
    db.refresh(producto)
    return obtener_por_id(db, producto.id_producto) or producto


def guardar_producto(db: Session, producto: Producto) -> Producto:
    db.commit()
    db.refresh(producto)
    return obtener_por_id(db, producto.id_producto) or producto


def eliminar_producto(db: Session, producto: Producto) -> None:
    db.delete(producto)
    db.commit()
