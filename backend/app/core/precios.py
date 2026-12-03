"""Cálculo del precio de venta sugerido a partir del costo y un porcentaje de ganancia.

Método usado en el comercio (markup sobre el costo):

    precio_venta = precio_compra x (1 + porcentaje / 100)

Ejemplo: costo $1.000.000 con 30 % -> precio de venta $1.300.000.
No debe confundirse con el margen sobre el precio de venta, cuya fórmula es
precio = costo / (1 - porcentaje). Un markup del 30 % equivale a un margen
del 23,1 % sobre el precio final.
"""

from decimal import ROUND_CEILING, Decimal

PORCENTAJE_MINIMO = Decimal("0")
PORCENTAJE_MAXIMO = Decimal("500")
REDONDEO = Decimal("100")  # precios comerciales en múltiplos de 100


def calcular_precio_venta(
    precio_compra: Decimal | int | float | str,
    porcentaje_ganancia: Decimal | int | float | str,
) -> Decimal:
    """Devuelve el precio de venta redondeado hacia arriba a múltiplos de 100.

    Redondear hacia arriba evita que una compra posterior del mismo costo deje
    el precio de venta por debajo del costo por un céntimo.
    """
    costo = Decimal(str(precio_compra))
    porcentaje = Decimal(str(porcentaje_ganancia))
    if costo < 0:
        raise ValueError("El precio de compra no puede ser negativo.")
    if not (PORCENTAJE_MINIMO <= porcentaje <= PORCENTAJE_MAXIMO):
        raise ValueError(
            f"El porcentaje de ganancia debe estar entre "
            f"{PORCENTAJE_MINIMO} y {PORCENTAJE_MAXIMO}."
        )
    precio = costo * (Decimal("1") + porcentaje / Decimal("100"))
    return (precio / REDONDEO).to_integral_value(rounding=ROUND_CEILING) * REDONDEO


def redondear_precio(precio: Decimal | int | float | str) -> Decimal:
    """Redondea un precio ya definido a múltiplos de 100 sin bajarlo."""
    valor = Decimal(str(precio))
    if valor < 0:
        raise ValueError("El precio no puede ser negativo.")
    return (valor / REDONDEO).to_integral_value(rounding=ROUND_CEILING) * REDONDEO
