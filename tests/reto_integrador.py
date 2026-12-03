"""Reto integrador de transferencia de la Guía de Aprendizaje TechStore.

Ejecuta el ciclo completo compra -> inventario -> ventas -> reporte y verifica
las cifras del enunciado. Debe apuntar a una base limpia para que los totales
sean exactamente los del ejercicio (sin otras compras ni ventas).

Variables opcionales:
  TECHSTORE_API_URL       URL base de la API (por defecto http://127.0.0.1:8000/api/v1)
  TECHSTORE_RETO_OUTPUT   Ruta para guardar la evidencia JSON
"""

import json
import os
from decimal import Decimal
from pathlib import Path

import httpx

BASE = os.getenv("TECHSTORE_API_URL", "http://127.0.0.1:8000/api/v1")
SALIDA = os.getenv("TECHSTORE_RETO_OUTPUT")

PRODUCTOS = [
    # nombre, sku, costo, precio, cantidad comprada, cantidad vendida
    ("Portátil", "RETO-PORTATIL", Decimal("2000000"), Decimal("2500000"), 10, 2),
    ("Mouse inalámbrico", "RETO-MOUSE", Decimal("35000"), Decimal("55000"), 20, 3),
    ("Teclado mecánico", "RETO-TECLADO", Decimal("120000"), Decimal("180000"), 15, 1),
    ("Monitor", "RETO-MONITOR", Decimal("650000"), Decimal("850000"), 8, 2),
]

ESPERADO = {
    "existencias": {"RETO-PORTATIL": 8, "RETO-MOUSE": 17, "RETO-TECLADO": 14, "RETO-MONITOR": 6},
    "valor_total_compras": Decimal("27700000"),
    "ingresos_por_ventas": Decimal("7045000"),
    "costo_productos_vendidos": Decimal("5525000"),
    "utilidad_bruta": Decimal("1520000"),
}


def dec(valor: object) -> Decimal:
    return Decimal(str(valor)).quantize(Decimal("0.01"))


def main() -> None:
    cliente = httpx.Client(base_url=BASE, timeout=30)

    def login(email: str, password: str) -> dict[str, str]:
        respuesta = cliente.post("/auth/login", json={"email": email, "password": password})
        assert respuesta.status_code == 200, (respuesta.status_code, respuesta.text)
        return {"Authorization": f"Bearer {respuesta.json()['access_token']}"}

    admin = login("admin@techstore.com", "Admin123*")
    bodega = login("bodega@techstore.com", "Bodega123*")
    vendedor = login("vendedor@techstore.com", "Vendedor123*")

    categorias = cliente.get("/categorias/?estado=activa", headers=admin).json()
    proveedores = cliente.get("/proveedores/?estado=activo", headers=admin).json()
    clientes = cliente.get("/clientes/?estado=activo", headers=admin).json()
    id_categoria = categorias[0]["id_categoria"]
    id_proveedor = proveedores[0]["id_proveedor"]
    id_cliente = clientes[0]["id_cliente"]

    creados: dict[str, dict] = {}
    for nombre, sku, costo, precio, _, _ in PRODUCTOS:
        respuesta = cliente.post(
            "/productos/",
            headers=admin,
            json={
                "id_categoria": id_categoria,
                "id_proveedor": id_proveedor,
                "sku": sku,
                "nombre": nombre,
                "marca": "TechStore Reto",
                "precio_compra": float(costo),
                "precio_venta": float(precio),
                "stock_minimo": 1,
                "estado": "activo",
            },
        )
        assert respuesta.status_code == 201, (sku, respuesta.status_code, respuesta.text)
        producto = respuesta.json()
        assert producto["id_proveedor"] == id_proveedor
        assert producto["proveedor_nombre"]
        creados[sku] = producto

    compra_respuesta = cliente.post(
        "/compras/",
        headers=bodega,
        json={
            "id_proveedor": id_proveedor,
            "numero_factura": "FC-RETO-INTEGRADOR-001",
            "impuesto_porcentaje": 0,
            "estado": "recibida",
            "observaciones": "Compra del reto integrador de la guía",
            "detalles": [
                {
                    "id_producto": creados[sku]["id_producto"],
                    "cantidad": comprada,
                    "precio_unitario": float(costo),
                }
                for _, sku, costo, _, comprada, _ in PRODUCTOS
            ],
        },
    )
    assert compra_respuesta.status_code == 201, compra_respuesta.text
    compra = compra_respuesta.json()
    assert dec(compra["subtotal"]) == ESPERADO["valor_total_compras"]
    assert dec(compra["total"]) == ESPERADO["valor_total_compras"]
    costos_compra = {
        item["producto_sku"]: dec(item["costo_unitario"])
        for item in compra["detalles"]
    }
    for _, sku, costo, _, _, _ in PRODUCTOS:
        assert costos_compra[sku] == costo, (sku, costos_compra.get(sku))

    ventas = []
    for indice, (_, sku, _, _, _, vendida) in enumerate(PRODUCTOS, start=1):
        respuesta = cliente.post(
            "/ventas/",
            headers=vendedor,
            json={
                "id_cliente": id_cliente,
                "numero_factura": f"FV-RETO-INTEGRADOR-{indice:03d}",
                "metodo_pago": "efectivo",
                "impuesto_porcentaje": 0,
                "detalles": [
                    {
                        "id_producto": creados[sku]["id_producto"],
                        "cantidad": vendida,
                        "descuento": 0,
                    }
                ],
            },
        )
        assert respuesta.status_code == 201, (sku, respuesta.status_code, respuesta.text)
        ventas.append(respuesta.json())

    existencias = {}
    for _, sku, _, _, _, _ in PRODUCTOS:
        respuesta = cliente.get(
            f"/productos/{creados[sku]['id_producto']}/existencias", headers=vendedor
        )
        assert respuesta.status_code == 200, respuesta.text
        existencias[sku] = respuesta.json()["stock_actual"]
    assert existencias == ESPERADO["existencias"], existencias

    resumen_respuesta = cliente.get("/reportes/resumen-financiero", headers=admin)
    assert resumen_respuesta.status_code == 200, resumen_respuesta.text
    resumen = resumen_respuesta.json()
    for clave in (
        "valor_total_compras",
        "ingresos_por_ventas",
        "costo_productos_vendidos",
        "utilidad_bruta",
    ):
        assert dec(resumen[clave]) == ESPERADO[clave], (clave, resumen[clave])

    auditoria = cliente.get(
        "/auditoria/?modulo=ventas&accion=INSERT&limite=20", headers=admin
    )
    assert auditoria.status_code == 200
    ids_auditados = {str(evento["registro_id"]) for evento in auditoria.json()}
    assert all(str(venta["id_venta"]) in ids_auditados for venta in ventas)

    evidencia = {
        "resultado": "APROBADO",
        "compra": {
            "id_compra": compra["id_compra"],
            "numero_factura": compra["numero_factura"],
            "subtotal": str(dec(compra["subtotal"])),
            "impuesto": str(dec(compra["impuesto"])),
            "total": str(dec(compra["total"])),
        },
        "ventas": [
            {
                "id_venta": venta["id_venta"],
                "numero_factura": venta["numero_factura"],
                "total": str(dec(venta["total"])),
            }
            for venta in ventas
        ],
        "existencias_finales": existencias,
        "resumen_financiero": {
            clave: str(dec(resumen[clave]))
            for clave in (
                "valor_total_compras",
                "ingresos_por_ventas",
                "costo_productos_vendidos",
                "utilidad_bruta",
            )
        },
        "auditoria_ventas": "Las 4 ventas quedaron registradas",
        "roles": {
            "compra": "bodeguero",
            "ventas": "vendedor",
            "reporte_y_auditoria": "administrador",
        },
    }

    print(json.dumps(evidencia, indent=2, ensure_ascii=False))
    if SALIDA:
        ruta = Path(SALIDA)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(evidencia, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\nEvidencia guardada en {ruta}")
    cliente.close()


if __name__ == "__main__":
    main()
