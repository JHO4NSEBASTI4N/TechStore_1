"""Lógica de negocio para la entidad Producto.

Reglas de esta versión:

- El inventario solo lo controla el módulo Inventario: al crear un producto el
  stock nace en 0 y no se acepta stock_actual en el alta.
- El precio de venta se calcula desde el precio de compra y el porcentaje de
  ganancia (markup sobre el costo).
- No se permite registrar dos veces el mismo producto (misma categoría,
  proveedor, nombre y marca) aunque tenga otro SKU.
- El SKU y el nombre se pueden verificar en tiempo real antes de guardar.
"""

from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import MARGEN_GANANCIA_DEFECTO
from app.core.errors import raise_database_error
from app.core.precios import calcular_precio_venta
from app.models.compra import DetalleCompra
from app.models.movimiento_inventario import MovimientoInventario
from app.models.producto import Producto
from app.models.usuario import Usuario
from app.models.venta import DetalleVenta
from app.repositories import categoria_repo, producto_repo, proveedor_repo
from app.schemas.producto import ProductoCreate, ProductoUpdate
from app.services import auditoria_service


def _snapshot(p: Producto) -> dict:
    return {
        "id_producto": p.id_producto,
        "id_categoria": p.id_categoria,
        "id_proveedor": p.id_proveedor,
        "sku": p.sku,
        "nombre": p.nombre,
        "marca": p.marca,
        "precio_compra": p.precio_compra,
        "precio_venta": p.precio_venta,
        "stock_actual": p.stock_actual,
        "stock_minimo": p.stock_minimo,
        "estado": p.estado,
    }


def _resumen(p: Producto) -> dict:
    return {
        "id_producto": p.id_producto,
        "sku": p.sku,
        "nombre": p.nombre,
        "marca": p.marca,
        "categoria_nombre": p.categoria_nombre,
        "proveedor_nombre": p.proveedor_nombre,
        "stock_actual": p.stock_actual,
        "estado": p.estado,
    }


def _mensaje_duplicado(p: Producto) -> str:
    return (
        f"Ya existe un producto registrado con esas características: "
        f"'{p.nombre}' de la marca {p.marca} "
        f"(SKU {p.sku}, categoría {p.categoria_nombre or p.id_categoria}). "
        f"Puedes editarlo o actualizar sus existencias desde Inventario."
    )


def listar(
    db: Session,
    id_categoria: int | None = None,
    estado: str | None = None,
    buscar: str | None = None,
    solo_bajo_stock: bool = False,
) -> list[Producto]:
    return producto_repo.listar_productos(
        db,
        id_categoria=id_categoria,
        estado=estado,
        buscar=buscar,
        solo_bajo_stock=solo_bajo_stock,
    )


def obtener(db: Session, id_producto: int) -> Producto:
    producto = producto_repo.obtener_por_id(db, id_producto)
    if not producto:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No se encontró el producto con id {id_producto}.",
        )
    return producto


def consultar_existencias(db: Session, id_producto: int) -> dict:
    producto = obtener(db, id_producto)
    return {
        "id_producto": producto.id_producto,
        "sku": producto.sku,
        "nombre": producto.nombre,
        "categoria_nombre": producto.categoria_nombre,
        "id_proveedor": producto.id_proveedor,
        "proveedor_nombre": producto.proveedor_nombre,
        "stock_actual": producto.stock_actual,
        "stock_minimo": producto.stock_minimo,
        "bajo_stock": producto.stock_actual <= producto.stock_minimo,
        "precio_compra": producto.precio_compra,
        "precio_venta": producto.precio_venta,
        "porcentaje_ganancia": producto.porcentaje_ganancia,
        "estado": producto.estado,
    }


def verificar_sku(
    db: Session, sku: str, excluir_id: int | None = None
) -> dict:
    """Validación en tiempo real del código: responde si ya está registrado."""
    sku_limpio = (sku or "").strip().upper()
    if len(sku_limpio) < 2:
        return {
            "sku": sku_limpio,
            "disponible": False,
            "mensaje": "El código debe tener al menos 2 caracteres.",
            "producto_existente": None,
        }
    existente = producto_repo.obtener_por_sku(db, sku_limpio)
    if existente and existente.id_producto != excluir_id:
        return {
            "sku": sku_limpio,
            "disponible": False,
            "mensaje": f"El código '{sku_limpio}' ya está registrado.",
            "producto_existente": _resumen(existente),
        }
    return {
        "sku": sku_limpio,
        "disponible": True,
        "mensaje": f"El código '{sku_limpio}' está disponible.",
        "producto_existente": None,
    }


def verificar_nombre(
    db: Session,
    nombre: str,
    marca: str,
    id_categoria: int | None = None,
    id_proveedor: int | None = None,
    excluir_id: int | None = None,
) -> dict:
    """Validación en tiempo real del nombre comercial del producto."""
    nombre_limpio = (nombre or "").strip()
    marca_limpia = (marca or "").strip()
    base = {
        "nombre": nombre_limpio,
        "marca": marca_limpia,
        "id_categoria": id_categoria,
        "disponible": True,
        "mensaje": "El producto no está registrado todavía.",
        "producto_existente": None,
    }
    if len(nombre_limpio) < 2 or not marca_limpia:
        return {**base, "disponible": True, "mensaje": "Completa nombre y marca."}
    if id_categoria is None or id_proveedor is None:
        return {
            **base,
            "disponible": True,
            "mensaje": "Selecciona categoría y proveedor para verificar duplicados.",
        }
    duplicado = producto_repo.obtener_duplicado(
        db,
        id_categoria=id_categoria,
        id_proveedor=id_proveedor,
        nombre=nombre_limpio,
        marca=marca_limpia,
        excluir_id=excluir_id,
    )
    if duplicado:
        return {
            **base,
            "disponible": False,
            "mensaje": _mensaje_duplicado(duplicado),
            "producto_existente": _resumen(duplicado),
        }
    return base


def _validar_referencias(
    db: Session, id_categoria: int | None, id_proveedor: int | None
) -> None:
    if id_categoria is not None and not categoria_repo.obtener_por_id(
        db, id_categoria
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No existe la categoría con id {id_categoria}.",
        )
    if id_proveedor is not None and not proveedor_repo.obtener_por_id(
        db, id_proveedor
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No existe el proveedor con id {id_proveedor}.",
        )


def _validar_unicos(
    db: Session,
    *,
    sku: str,
    id_categoria: int,
    id_proveedor: int,
    nombre: str,
    marca: str,
    excluir_id: int | None = None,
) -> None:
    existente_sku = producto_repo.obtener_por_sku(db, sku)
    if existente_sku and existente_sku.id_producto != excluir_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un producto registrado con el código SKU '{sku}'.",
        )
    duplicado = producto_repo.obtener_duplicado(
        db,
        id_categoria=id_categoria,
        id_proveedor=id_proveedor,
        nombre=nombre,
        marca=marca,
        excluir_id=excluir_id,
    )
    if duplicado:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_mensaje_duplicado(duplicado),
        )


def crear(
    db: Session,
    datos: ProductoCreate,
    actor: Usuario,
    direccion_ip: str | None = None,
) -> Producto:
    _validar_referencias(db, datos.id_categoria, datos.id_proveedor)

    sku_limpio = datos.sku.strip().upper()
    nombre_limpio = datos.nombre.strip()
    marca_limpia = datos.marca.strip()
    _validar_unicos(
        db,
        sku=sku_limpio,
        id_categoria=datos.id_categoria,
        id_proveedor=datos.id_proveedor,
        nombre=nombre_limpio,
        marca=marca_limpia,
    )

    porcentaje = (
        datos.porcentaje_ganancia
        if datos.porcentaje_ganancia is not None
        else Decimal(str(MARGEN_GANANCIA_DEFECTO))
    )
    precio_venta = datos.precio_venta
    if precio_venta is None:
        precio_venta = calcular_precio_venta(datos.precio_compra, porcentaje)

    nuevo = Producto(
        id_categoria=datos.id_categoria,
        id_proveedor=datos.id_proveedor,
        sku=sku_limpio,
        nombre=nombre_limpio,
        marca=marca_limpia,
        descripcion=datos.descripcion.strip() if datos.descripcion else None,
        precio_compra=datos.precio_compra,
        precio_venta=precio_venta,
        stock_actual=0,
        stock_minimo=datos.stock_minimo,
        estado=datos.estado,
    )
    try:
        db.add(nuevo)
        db.flush()
        auditoria_service.registrar_evento(
            db,
            id_usuario=actor.id_usuario,
            modulo="productos",
            tabla_afectada="productos",
            registro_id=nuevo.id_producto,
            accion="INSERT",
            datos_nuevos=_snapshot(nuevo),
            direccion_ip=direccion_ip,
        )
        db.commit()
        return obtener(db, nuevo.id_producto)
    except Exception as exc:
        db.rollback()
        raise_database_error("guardar el producto", exc)


def actualizar(
    db: Session,
    id_producto: int,
    datos: ProductoUpdate,
    actor: Usuario,
    direccion_ip: str | None = None,
) -> Producto:
    producto = obtener(db, id_producto)
    antes = _snapshot(producto)
    cambios = datos.model_dump(exclude_unset=True)

    _validar_referencias(
        db, cambios.get("id_categoria"), cambios.get("id_proveedor")
    )

    # El esquema rechaza stock_actual con 422; esta guarda protege llamadas
    # internas que construyan el diccionario por otra vía.
    if "stock_actual" in cambios:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "El stock actual no se puede editar desde el catálogo. "
                "Usa compras, ventas o ajustes de inventario para modificarlo."
            ),
        )

    categoria_final = cambios.get("id_categoria") or producto.id_categoria
    proveedor_final = cambios.get("id_proveedor") or producto.id_proveedor
    nombre_final = (cambios.get("nombre") or producto.nombre).strip()
    marca_final = (cambios.get("marca") or producto.marca).strip()
    sku_final = (
        cambios["sku"].strip().upper() if cambios.get("sku") else producto.sku
    )

    if any(
        campo in cambios
        for campo in ("sku", "nombre", "marca", "id_categoria", "id_proveedor")
    ):
        _validar_unicos(
            db,
            sku=sku_final,
            id_categoria=categoria_final,
            id_proveedor=proveedor_final,
            nombre=nombre_final,
            marca=marca_final,
            excluir_id=id_producto,
        )

    if "sku" in cambios and cambios["sku"] is not None:
        cambios["sku"] = sku_final

    # El precio de venta se recalcula solo si envían explícitamente el
    # porcentaje de ganancia; si solo cambia el costo, se conserva el precio
    # actual para no alterar ventas ya pactadas sin avisar.
    if cambios.get("porcentaje_ganancia") is not None:
        costo_base = cambios.get("precio_compra", producto.precio_compra)
        cambios["precio_venta"] = calcular_precio_venta(
            costo_base, cambios["porcentaje_ganancia"]
        )

    precio_compra_final = cambios.get("precio_compra", producto.precio_compra)
    precio_venta_final = cambios.get("precio_venta", producto.precio_venta)
    if precio_venta_final < precio_compra_final:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El precio_venta debe ser mayor o igual al precio_compra.",
        )

    for campo in ("nombre", "descripcion", "marca"):
        if campo in cambios and cambios[campo] is not None:
            cambios[campo] = cambios[campo].strip()

    cambios.pop("porcentaje_ganancia", None)
    for campo, valor in cambios.items():
        setattr(producto, campo, valor)

    try:
        auditoria_service.registrar_evento(
            db,
            id_usuario=actor.id_usuario,
            modulo="productos",
            tabla_afectada="productos",
            registro_id=producto.id_producto,
            accion="UPDATE",
            datos_anteriores=antes,
            datos_nuevos=_snapshot(producto),
            direccion_ip=direccion_ip,
        )
        db.commit()
        return obtener(db, producto.id_producto)
    except Exception as exc:
        db.rollback()
        raise_database_error("actualizar el producto", exc)


def desactivar(
    db: Session,
    id_producto: int,
    actor: Usuario,
    direccion_ip: str | None = None,
) -> Producto:
    producto = obtener(db, id_producto)
    antes = _snapshot(producto)
    producto.estado = "inactivo"
    try:
        auditoria_service.registrar_evento(
            db,
            id_usuario=actor.id_usuario,
            modulo="productos",
            tabla_afectada="productos",
            registro_id=producto.id_producto,
            accion="UPDATE",
            datos_anteriores=antes,
            datos_nuevos=_snapshot(producto),
            direccion_ip=direccion_ip,
        )
        db.commit()
        return obtener(db, producto.id_producto)
    except Exception as exc:
        db.rollback()
        raise_database_error("desactivar el producto", exc)


def eliminar(
    db: Session,
    id_producto: int,
    actor: Usuario,
    direccion_ip: str | None = None,
) -> None:
    producto = obtener(db, id_producto)
    tiene_historial = (
        db.query(DetalleCompra)
        .filter(DetalleCompra.id_producto == id_producto)
        .first()
        is not None
        or db.query(DetalleVenta)
        .filter(DetalleVenta.id_producto == id_producto)
        .first()
        is not None
        or db.query(MovimientoInventario)
        .filter(MovimientoInventario.id_producto == id_producto)
        .first()
        is not None
    )
    if tiene_historial:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No se puede eliminar físicamente el producto porque tiene compras, "
                "ventas o movimientos históricos. Desactívalo con PATCH /desactivar."
            ),
        )
    antes = _snapshot(producto)
    try:
        db.delete(producto)
        auditoria_service.registrar_evento(
            db,
            id_usuario=actor.id_usuario,
            modulo="productos",
            tabla_afectada="productos",
            registro_id=id_producto,
            accion="DELETE",
            datos_anteriores=antes,
            direccion_ip=direccion_ip,
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        raise_database_error("eliminar el producto", exc)
