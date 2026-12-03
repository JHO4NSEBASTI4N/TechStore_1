"""Servicio de exportación de reportes a Excel (.xlsx) y PDF (.pdf).

Incluye diseño ejecutivo alineado a la identidad visual de TechStore,
gráficos coherentes para toma de decisiones y conclusiones automáticas.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.graphics.charts.barcharts import HorizontalBarChart, VerticalBarChart
from reportlab.graphics.charts.legends import Legend
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy.orm import Session

from app.models.usuario import Usuario
from app.services import reporte_service

# Paleta corporativa TechStore
COLOR_NAVY = "102536"
COLOR_TEAL = "087EAA"
COLOR_CYAN = "27B7D0"
COLOR_EMERALD = "159C72"
COLOR_BLUE = "4D8FD5"
COLOR_AMBER = "E09132"
COLOR_VIOLET = "7F74D5"
COLOR_MINT_BG = "EBF6FA"
COLOR_ZEBRA = "F5F9FB"
COLOR_BORDER = "D5E4EA"
COLOR_TEXT = "1E3640"
COLOR_MUTED = "677D86"

KPI_ACCENTS = [COLOR_TEAL, COLOR_BLUE, COLOR_AMBER, COLOR_VIOLET]

TIPOS_REPORTE_VALIDOS = ("ventas", "compras", "top", "finanzas")


def _fmt_cop(valor: float | int | None) -> str:
    """Formatea un número en pesos colombianos ($1.250.000)."""
    num = float(valor or 0)
    signo = "-" if num < 0 else ""
    entero = round(abs(num))
    return f"{signo}${entero:,}".replace(",", ".")


def _fmt_compacto(valor: float | int) -> str:
    """Formatea valores grandes para ejes de gráficos ($1.2M, $450k)."""
    num = float(valor or 0)
    signo = "-" if num < 0 else ""
    abs_val = abs(num)
    if abs_val >= 1_000_000_000:
        return f"{signo}${abs_val / 1_000_000_000:.1f}B"
    if abs_val >= 1_000_000:
        return f"{signo}${abs_val / 1_000_000:.1f}M"
    if abs_val >= 1_000:
        return f"{signo}${abs_val / 1_000:.0f}k"
    return f"{signo}${int(round(abs_val))}"


def _fmt_fecha(valor: Any) -> str:
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y %H:%M")
    if isinstance(valor, str) and valor:
        try:
            dt = datetime.fromisoformat(valor.replace("Z", "+00:00"))
            return dt.strftime("%d/%m/%Y %H:%M")
        except ValueError:
            return valor
    return "—"


def _truncar(texto: Any, maximo: int = 24) -> str:
    s = str(texto or "").strip()
    if len(s) <= maximo:
        return s
    return s[: maximo - 1].rstrip() + "…"


def _nombre_usuario(usuario: Usuario | None) -> str:
    if not usuario:
        return "Sistema TechStore"
    rol = (usuario.rol or "").capitalize()
    return f"{usuario.nombre} {usuario.apellido} ({rol})"


def construir_contexto_reporte(
    db: Session,
    tipo: str,
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
) -> dict[str, Any]:
    """Recopila y estructura datos, KPIs, serie de gráfico y conclusiones por reporte."""
    if tipo == "ventas":
        data = reporte_service.reporte_ventas(
            db, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta
        )
        items = data.get("ventas", [])
        cantidad = int(data.get("cantidad_ventas", 0))
        ingresos = float(data.get("ingresos_totales", 0.0))
        descuentos = float(data.get("descuentos_totales", 0.0))
        ticket_promedio = round(ingresos / cantidad, 2) if cantidad else 0.0
        pct_descuento = (descuentos / (ingresos + descuentos) * 100) if (ingresos + descuentos) > 0 else 0.0

        # Agrupar ingresos por cliente (Top 8) para el gráfico de decisión
        por_cliente: dict[str, float] = defaultdict(float)
        por_metodo: dict[str, float] = defaultdict(float)
        for v in items:
            por_cliente[str(v.get("cliente") or "Sin cliente")] += float(v.get("total") or 0)
            por_metodo[str(v.get("metodo_pago") or "otro").upper()] += float(v.get("total") or 0)

        top_clientes = sorted(por_cliente.items(), key=lambda x: x[1], reverse=True)[:8]
        metodo_lider = max(por_metodo.items(), key=lambda x: x[1]) if por_metodo else None

        conclusiones: list[str] = []
        if top_clientes and ingresos > 0:
            lider_nombre, lider_monto = top_clientes[0]
            share = (lider_monto / ingresos) * 100
            conclusiones.append(
                f"<b>Concentración comercial:</b> {lider_nombre} lidera con {_fmt_cop(lider_monto)} ({share:.1f}% del ingreso total)."
            )
        if metodo_lider and ingresos > 0:
            m_nombre, m_monto = metodo_lider
            conclusiones.append(
                f"<b>Canal de pago principal:</b> {m_nombre} concentra el {(m_monto / ingresos) * 100:.1f}% de la facturación ({_fmt_cop(m_monto)})."
            )
        conclusiones.append(
            f"<b>Ticket promedio:</b> {_fmt_cop(ticket_promedio)} por operación en {cantidad} ventas activas."
        )
        if descuentos > 0:
            conclusiones.append(
                f"<b>Política de descuentos:</b> Se otorgaron {_fmt_cop(descuentos)} ({pct_descuento:.1f}% sobre ventas brutas); evaluar impacto en margen."
            )
        else:
            conclusiones.append(
                "<b>Política de precios:</b> Ventas ejecutadas sin descuentos acumulados; margen de lista preservado."
            )

        return {
            "tipo": "ventas",
            "titulo": "Reporte de Ventas",
            "subtitulo": "Facturación comercial, comportamiento de clientes y canales de pago",
            "slug": "Ventas",
            "kpis": [
                {"label": "INGRESOS TOTALES", "valor": ingresos, "tipo": "money", "nota": "Ventas no anuladas"},
                {"label": "VENTAS REGISTRADAS", "valor": cantidad, "tipo": "int", "nota": "Operaciones activas"},
                {"label": "TICKET PROMEDIO", "valor": ticket_promedio, "tipo": "money", "nota": "Ingreso medio / factura"},
                {"label": "DESCUENTOS OTORGADOS", "valor": descuentos, "tipo": "money", "nota": f"{pct_descuento:.1f}% del bruto"},
            ],
            "chart": {
                "titulo": "Ingresos por Cliente (Top 8)",
                "subtitulo": "Identifica clientes clave y concentración de ingresos",
                "orientacion": "horizontal",
                "etiquetas": [c[0] for c in top_clientes],
                "series": [{"nombre": "Ingresos (COP)", "valores": [round(c[1], 2) for c in top_clientes], "color": COLOR_TEAL}],
                "formato": "money",
            },
            "conclusiones": conclusiones,
            "columnas": [
                {"key": "numero_factura", "label": "Factura", "tipo": "text", "peso": 1.1},
                {"key": "fecha_venta", "label": "Fecha", "tipo": "date", "peso": 1.2},
                {"key": "cliente", "label": "Cliente", "tipo": "text", "peso": 1.8},
                {"key": "metodo_pago", "label": "Método Pago", "tipo": "text", "peso": 1.0},
                {"key": "subtotal", "label": "Subtotal", "tipo": "money", "peso": 1.1, "sumar": True},
                {"key": "descuento_total", "label": "Descuento", "tipo": "money", "peso": 1.0, "sumar": True},
                {"key": "total", "label": "Total", "tipo": "money", "peso": 1.2, "sumar": True},
                {"key": "estado", "label": "Estado", "tipo": "status", "peso": 0.8},
            ],
            "filas": items,
        }

    if tipo == "compras":
        data = reporte_service.reporte_compras(
            db, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta
        )
        items = data.get("compras", [])
        cantidad = int(data.get("cantidad_compras", 0))
        valor_total = float(data.get("valor_total_compras", 0.0))
        promedio = round(valor_total / cantidad, 2) if cantidad else 0.0
        pendientes = sum(1 for c in items if c.get("estado") == "pendiente")
        recibidas = sum(1 for c in items if c.get("estado") == "recibida")

        por_proveedor: dict[str, float] = defaultdict(float)
        for c in items:
            por_proveedor[str(c.get("proveedor") or "Sin proveedor")] += float(c.get("total") or 0)
        top_prov = sorted(por_proveedor.items(), key=lambda x: x[1], reverse=True)[:8]

        conclusiones = []
        if top_prov and valor_total > 0:
            p_nombre, p_monto = top_prov[0]
            share = (p_monto / valor_total) * 100
            alerta = " (alta dependencia: conviene negociar volumen o diversificar)" if share >= 50 else ""
            conclusiones.append(
                f"<b>Proveedor principal:</b> {p_nombre} acumula {_fmt_cop(p_monto)} ({share:.1f}% del gasto){alerta}."
            )
        conclusiones.append(
            f"<b>Orden promedio:</b> {_fmt_cop(promedio)} en {cantidad} órdenes activas con {len(por_proveedor)} proveedor(es)."
        )
        if pendientes > 0:
            conclusiones.append(
                f"<b>Seguimiento logístico:</b> Hay {pendientes} compra(s) en estado pendiente por recibir en bodega."
            )
        else:
            conclusiones.append(
                f"<b>Cumplimiento de abastecimiento:</b> El 100% de las órdenes ({recibidas}) ya fueron recibidas en inventario."
            )

        return {
            "tipo": "compras",
            "titulo": "Reporte de Compras",
            "subtitulo": "Inversión de abastecimiento, dependencia de proveedores y estado logístico",
            "slug": "Compras",
            "kpis": [
                {"label": "INVERSIÓN EN COMPRAS", "valor": valor_total, "tipo": "money", "nota": "Órdenes activas"},
                {"label": "ÓRDENES REGISTRADAS", "valor": cantidad, "tipo": "int", "nota": f"{recibidas} recibidas · {pendientes} pendientes"},
                {"label": "COMPRA PROMEDIO", "valor": promedio, "tipo": "money", "nota": "Valor medio / orden"},
                {"label": "PROVEEDORES ACTIVOS", "valor": len(por_proveedor), "tipo": "int", "nota": "Con compras en periodo"},
            ],
            "chart": {
                "titulo": "Inversión en Compras por Proveedor",
                "subtitulo": "Evalúa concentración del gasto para negociar mejores condiciones",
                "orientacion": "horizontal",
                "etiquetas": [p[0] for p in top_prov],
                "series": [{"nombre": "Inversión (COP)", "valores": [round(p[1], 2) for p in top_prov], "color": COLOR_BLUE}],
                "formato": "money",
            },
            "conclusiones": conclusiones,
            "columnas": [
                {"key": "numero_factura", "label": "Factura", "tipo": "text", "peso": 1.1},
                {"key": "fecha_compra", "label": "Fecha", "tipo": "date", "peso": 1.2},
                {"key": "proveedor", "label": "Proveedor", "tipo": "text", "peso": 2.2},
                {"key": "subtotal", "label": "Subtotal", "tipo": "money", "peso": 1.1, "sumar": True},
                {"key": "impuesto", "label": "Impuesto", "tipo": "money", "peso": 1.0, "sumar": True},
                {"key": "total", "label": "Total", "tipo": "money", "peso": 1.2, "sumar": True},
                {"key": "estado", "label": "Estado", "tipo": "status", "peso": 0.9},
            ],
            "filas": items,
        }

    if tipo == "top":
        items = reporte_service.productos_mas_vendidos(db, limite=10)
        unidades = sum(int(p.get("unidades_vendidas") or 0) for p in items)
        ingresos = round(sum(float(p.get("ingresos_generados") or 0) for p in items), 2)
        utilidad = round(sum(float(p.get("utilidad_bruta") or 0) for p in items), 2)
        margen_prom = (utilidad / ingresos * 100) if ingresos > 0 else 0.0

        filas_enriquecidas = []
        for p in items:
            ing = float(p.get("ingresos_generados") or 0)
            ut = float(p.get("utilidad_bruta") or 0)
            filas_enriquecidas.append(
                {**p, "margen_pct": round((ut / ing * 100) if ing > 0 else 0.0, 1)}
            )

        chart_items = filas_enriquecidas[:7]
        bajo_stock_top = [p for p in filas_enriquecidas if int(p.get("stock_actual") or 0) <= 5]

        conclusiones = []
        if filas_enriquecidas:
            lider = filas_enriquecidas[0]
            conclusiones.append(
                f"<b>Producto estrella:</b> {lider['nombre']} lidera en rotación con {lider['unidades_vendidas']} uds. y {_fmt_cop(lider['utilidad_bruta'])} de utilidad ({lider['margen_pct']:.1f}% de margen)."
            )
            mas_rentable = max(filas_enriquecidas, key=lambda x: float(x.get("utilidad_bruta") or 0))
            if mas_rentable["id_producto"] != lider["id_producto"]:
                conclusiones.append(
                    f"<b>Mayor generador de ganancia:</b> {mas_rentable['nombre']} aporta {_fmt_cop(mas_rentable['utilidad_bruta'])} en utilidad bruta."
                )
        conclusiones.append(
            f"<b>Rentabilidad del Top:</b> Margen bruto promedio del {margen_prom:.1f}% sobre {_fmt_cop(ingresos)} en ventas."
        )
        if bajo_stock_top:
            nombres = ", ".join(p["nombre"] for p in bajo_stock_top[:3])
            conclusiones.append(
                f"<b>Alerta de reposición:</b> {len(bajo_stock_top)} producto(s) top tienen stock crítico (<=5 uds.): {nombres}."
            )
        else:
            conclusiones.append(
                "<b>Disponibilidad saludable:</b> Los productos más vendidos cuentan con existencias por encima del nivel crítico."
            )

        return {
            "tipo": "top",
            "titulo": "Productos Más Vendidos",
            "subtitulo": "Ranking de rotación, ingresos generados y utilidad bruta por producto",
            "slug": "Productos_Mas_Vendidos",
            "kpis": [
                {"label": "UNIDADES VENDIDAS", "valor": unidades, "tipo": "int", "nota": f"Top {len(items)} productos"},
                {"label": "INGRESOS GENERADOS", "valor": ingresos, "tipo": "money", "nota": "Facturación acumulada"},
                {"label": "UTILIDAD BRUTA", "valor": utilidad, "tipo": "money", "nota": "Ingresos menos costo"},
                {"label": "MARGEN PROMEDIO", "valor": margen_prom, "tipo": "percent", "nota": "Rentabilidad sobre venta"},
            ],
            "chart": {
                "titulo": "Ingresos vs. Utilidad Bruta (Top Productos)",
                "subtitulo": "Compara volumen facturado contra ganancia real para priorizar stock",
                "orientacion": "vertical",
                "etiquetas": [p["nombre"] for p in chart_items],
                "series": [
                    {"nombre": "Ingresos", "valores": [float(p["ingresos_generados"]) for p in chart_items], "color": COLOR_TEAL},
                    {"nombre": "Utilidad Bruta", "valores": [float(p["utilidad_bruta"]) for p in chart_items], "color": COLOR_EMERALD},
                ],
                "formato": "money",
            },
            "conclusiones": conclusiones,
            "columnas": [
                {"key": "sku", "label": "SKU", "tipo": "text", "peso": 0.9},
                {"key": "nombre", "label": "Producto", "tipo": "text", "peso": 2.1},
                {"key": "stock_actual", "label": "Stock", "tipo": "int", "peso": 0.7, "sumar": True},
                {"key": "unidades_vendidas", "label": "Vendidas", "tipo": "int", "peso": 0.8, "sumar": True},
                {"key": "ingresos_generados", "label": "Ingresos", "tipo": "money", "peso": 1.2, "sumar": True},
                {"key": "costo_productos_vendidos", "label": "Costo", "tipo": "money", "peso": 1.2, "sumar": True},
                {"key": "utilidad_bruta", "label": "Utilidad", "tipo": "money", "peso": 1.2, "sumar": True},
                {"key": "margen_pct", "label": "Margen", "tipo": "percent", "peso": 0.8},
            ],
            "filas": filas_enriquecidas,
        }

    # tipo == "finanzas"
    data = reporte_service.resumen_financiero(db)
    valor_compras = float(data.get("valor_total_compras") or 0)
    ingresos = float(data.get("ingresos_por_ventas") or 0)
    costo_vendido = float(data.get("costo_productos_vendidos") or 0)
    utilidad = float(data.get("utilidad_bruta") or 0)
    valor_inv = float(data.get("valor_inventario_actual_al_costo") or 0)
    existencias = data.get("existencias_finales", [])

    margen_bruto = (utilidad / ingresos * 100) if ingresos > 0 else 0.0
    bajo_minimo = [e for e in existencias if int(e.get("stock_actual") or 0) <= int(e.get("stock_minimo") or 0)]
    top_capital = max(existencias, key=lambda x: float(x.get("valor_inventario_costo") or 0)) if existencias else None

    conclusiones = [
        f"<b>Margen bruto global:</b> {margen_bruto:.1f}% ({_fmt_cop(utilidad)} de utilidad sobre {_fmt_cop(ingresos)} vendidos).",
        f"<b>Capital en bodega:</b> {_fmt_cop(valor_inv)} inmovilizados en inventario al costo en {len(existencias)} referencias activas.",
    ]
    if top_capital and valor_inv > 0:
        pct_cap = (float(top_capital["valor_inventario_costo"]) / valor_inv) * 100
        conclusiones.append(
            f"<b>Mayor peso en inventario:</b> {top_capital['nombre']} representa el {pct_cap:.1f}% del capital en stock ({_fmt_cop(top_capital['valor_inventario_costo'])})."
        )
    if bajo_minimo:
        conclusiones.append(
            f"<b>Acción recomendada:</b> {len(bajo_minimo)} producto(s) están en o por debajo del stock mínimo; planificar reposición."
        )
    else:
        conclusiones.append(
            "<b>Salud del inventario:</b> Todos los productos activos superan su stock mínimo configurado."
        )

    return {
        "tipo": "finanzas",
        "titulo": "Resumen Financiero Integral",
        "subtitulo": "Balance de compras, ingresos, costo de venta, utilidad bruta y valoración de inventario",
        "slug": "Resumen_Financiero",
        "kpis": [
            {"label": "INGRESOS POR VENTAS", "valor": ingresos, "tipo": "money", "nota": f"Costo vendido: {_fmt_cop(costo_vendido)}"},
            {"label": "UTILIDAD BRUTA", "valor": utilidad, "tipo": "money", "nota": f"Margen bruto: {margen_bruto:.1f}%"},
            {"label": "TOTAL COMPRAS", "valor": valor_compras, "tipo": "money", "nota": "Inversión acumulada"},
            {"label": "INVENTARIO AL COSTO", "valor": valor_inv, "tipo": "money", "nota": f"{len(existencias)} productos activos"},
        ],
        "chart": {
            "titulo": "Estructura Financiera Comparativa (COP)",
            "subtitulo": "Visión ejecutiva del flujo de compras, ingresos, costos, utilidad y capital en stock",
            "orientacion": "vertical",
            "etiquetas": ["Compras", "Ingresos Ventas", "Costo Vendido", "Utilidad Bruta", "Inv. al Costo"],
            "colores_barra": [COLOR_BLUE, COLOR_TEAL, COLOR_AMBER, COLOR_EMERALD, COLOR_VIOLET],
            "series": [
                {
                    "nombre": "Monto (COP)",
                    "valores": [valor_compras, ingresos, costo_vendido, utilidad, valor_inv],
                    "color": COLOR_TEAL,
                }
            ],
            "formato": "money",
        },
        "conclusiones": conclusiones,
        "columnas": [
            {"key": "sku", "label": "SKU", "tipo": "text", "peso": 0.9},
            {"key": "nombre", "label": "Producto", "tipo": "text", "peso": 2.2},
            {"key": "stock_actual", "label": "Stock", "tipo": "int", "peso": 0.7, "sumar": True},
            {"key": "stock_minimo", "label": "Mínimo", "tipo": "int", "peso": 0.7},
            {"key": "costo_unitario", "label": "Costo Unit.", "tipo": "money", "peso": 1.1},
            {"key": "precio_venta", "label": "Precio Venta", "tipo": "money", "peso": 1.1},
            {"key": "valor_inventario_costo", "label": "Valor Inventario", "tipo": "money", "peso": 1.3, "sumar": True},
        ],
        "filas": existencias,
    }


# =============================================================================
# EXPORTACIÓN A EXCEL (.xlsx) CON OPENPYXL
# =============================================================================


def generar_excel_reporte(
    db: Session,
    tipo: str,
    usuario: Usuario | None = None,
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
) -> tuple[bytes, str]:
    """Genera un libro Excel profesional con KPIs, gráfico nativo, análisis y tabla."""
    ctx = construir_contexto_reporte(
        db, tipo, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta
    )
    ahora = datetime.now()
    nombre_archivo = f"TechStore_Reporte_{ctx['slug']}_{ahora.strftime('%Y-%m-%d')}.xlsx"

    wb = Workbook()
    ws = wb.active
    ws.title = "Reporte Ejecutivo"
    ws.views.sheetView[0].showGridLines = False

    ws_chart = wb.create_sheet(title="Datos del Gráfico")
    ws_chart.views.sheetView[0].showGridLines = True

    columnas = ctx["columnas"]
    num_cols = max(len(columnas), 8)

    # Estilos reutilizables
    fill_navy = PatternFill("solid", fgColor=COLOR_NAVY)
    fill_mint = PatternFill("solid", fgColor=COLOR_MINT_BG)
    fill_zebra = PatternFill("solid", fgColor=COLOR_ZEBRA)
    fill_white = PatternFill("solid", fgColor="FFFFFF")
    fill_total = PatternFill("solid", fgColor="E2F3F8")

    thin_side = Side(style="thin", color=COLOR_BORDER)
    border_cell = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    border_total = Border(
        top=Side(style="medium", color=COLOR_TEAL),
        bottom=Side(style="double", color=COLOR_NAVY),
        left=thin_side,
        right=thin_side,
    )

    # 1. Encabezado corporativo (filas 1-3)
    for r in (1, 2, 3):
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=num_cols)
        for c in range(1, num_cols + 1):
            ws.cell(row=r, column=c).fill = fill_navy

    ws.cell(row=1, column=1, value="TECHSTORE  ·  REPORTE EJECUTIVO DE GESTIÓN").font = Font(
        name="Calibri", size=10, bold=True, color="71E3ED"
    )
    ws.cell(row=1, column=1).alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 22

    ws.cell(row=2, column=1, value=ctx["titulo"]).font = Font(
        name="Calibri", size=18, bold=True, color="FFFFFF"
    )
    ws.cell(row=2, column=1).alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 30

    meta_txt = (
        f"{ctx['subtitulo']}   |   Generado: {ahora.strftime('%d/%m/%Y %H:%M')}   |   "
        f"Usuario: {_nombre_usuario(usuario)}"
    )
    ws.cell(row=3, column=1, value=meta_txt).font = Font(
        name="Calibri", size=9.5, italic=True, color="C5DCE5"
    )
    ws.cell(row=3, column=1).alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[3].height = 20
    ws.row_dimensions[4].height = 10

    # 2. Tarjetas KPI (filas 5-7, 4 tarjetas de 2 columnas cada una)
    ws.row_dimensions[5].height = 18
    ws.row_dimensions[6].height = 28
    ws.row_dimensions[7].height = 18

    for idx, kpi in enumerate(ctx["kpis"][:4]):
        c_start = idx * 2 + 1
        c_end = c_start + 1
        accent = KPI_ACCENTS[idx % len(KPI_ACCENTS)]
        top_accent = Side(style="thick", color=accent)

        for r in (5, 6, 7):
            ws.merge_cells(start_row=r, start_column=c_start, end_row=r, end_column=c_end)
            for c in (c_start, c_end):
                cell = ws.cell(row=r, column=c)
                cell.fill = fill_white
                cell.border = Border(
                    top=top_accent if r == 5 else None,
                    bottom=thin_side if r == 7 else None,
                    left=thin_side if c == c_start else None,
                    right=thin_side if c == c_end else None,
                )

        c_lbl = ws.cell(row=5, column=c_start, value=kpi["label"])
        c_lbl.font = Font(name="Calibri", size=8.5, bold=True, color=COLOR_MUTED)
        c_lbl.alignment = Alignment(horizontal="left", vertical="bottom", indent=1)

        c_val = ws.cell(row=6, column=c_start)
        if kpi["tipo"] == "money":
            c_val.value = float(kpi["valor"])
            c_val.number_format = '"$"#,##0'
        elif kpi["tipo"] == "percent":
            c_val.value = float(kpi["valor"]) / 100.0
            c_val.number_format = "0.0%"
        else:
            c_val.value = int(kpi["valor"])
            c_val.number_format = "#,##0"
        c_val.font = Font(name="Calibri", size=14, bold=True, color=COLOR_NAVY)
        c_val.alignment = Alignment(horizontal="left", vertical="center", indent=1)

        c_nota = ws.cell(row=7, column=c_start, value=kpi["nota"])
        c_nota.font = Font(name="Calibri", size=8.5, italic=True, color=COLOR_MUTED)
        c_nota.alignment = Alignment(horizontal="left", vertical="top", indent=1)

    ws.row_dimensions[8].height = 10

    # 3. Bloque "Análisis para toma de decisiones"
    fila_actual = 9
    ws.merge_cells(start_row=fila_actual, start_column=1, end_row=fila_actual, end_column=num_cols)
    hdr_ins = ws.cell(
        row=fila_actual,
        column=1,
        value="ANÁLISIS Y RECOMENDACIONES PARA LA TOMA DE DECISIONES",
    )
    hdr_ins.font = Font(name="Calibri", size=10, bold=True, color=COLOR_TEAL)
    hdr_ins.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[fila_actual].height = 22
    for c in range(1, num_cols + 1):
        cell = ws.cell(row=fila_actual, column=c)
        cell.fill = fill_mint
        cell.border = Border(
            left=Side(style="thick", color=COLOR_TEAL) if c == 1 else None,
            top=thin_side,
            right=thin_side if c == num_cols else None,
        )

    conclusiones_limpias = [
        txt.replace("<b>", "").replace("</b>", "") for txt in ctx["conclusiones"]
    ]
    for i, texto in enumerate(conclusiones_limpias):
        fila_actual += 1
        ws.merge_cells(start_row=fila_actual, start_column=1, end_row=fila_actual, end_column=num_cols)
        cell = ws.cell(row=fila_actual, column=1, value=f"•  {texto}")
        cell.font = Font(name="Calibri", size=9.5, color=COLOR_TEXT)
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
        ws.row_dimensions[fila_actual].height = 20
        es_ultima = i == len(conclusiones_limpias) - 1
        for c in range(1, num_cols + 1):
            cel = ws.cell(row=fila_actual, column=c)
            cel.fill = fill_mint
            cel.border = Border(
                left=Side(style="thick", color=COLOR_TEAL) if c == 1 else None,
                bottom=thin_side if es_ultima else None,
                right=thin_side if c == num_cols else None,
            )

    fila_actual += 2

    # 4. Poblar hoja "Datos del Gráfico" e incrustar gráfico nativo en Hoja 1
    chart_cfg = ctx["chart"]
    etiquetas = chart_cfg["etiquetas"]
    series = chart_cfg["series"]

    ws_chart.cell(row=1, column=1, value=chart_cfg["titulo"]).font = Font(
        name="Calibri", size=13, bold=True, color=COLOR_NAVY
    )
    ws_chart.cell(row=2, column=1, value=chart_cfg["subtitulo"]).font = Font(
        name="Calibri", size=9.5, italic=True, color=COLOR_MUTED
    )

    # Encabezados tabla de gráfico (fila 4)
    ws_chart.cell(row=4, column=1, value="Categoría").font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    ws_chart.cell(row=4, column=1).fill = fill_navy
    ws_chart.cell(row=4, column=1).alignment = Alignment(horizontal="left", vertical="center")
    for s_idx, serie in enumerate(series, start=2):
        h = ws_chart.cell(row=4, column=s_idx, value=serie["nombre"])
        h.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        h.fill = fill_navy
        h.alignment = Alignment(horizontal="right", vertical="center")
    pct_col = len(series) + 2
    h_pct = ws_chart.cell(row=4, column=pct_col, value="% Participación")
    h_pct.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    h_pct.fill = fill_navy
    h_pct.alignment = Alignment(horizontal="right", vertical="center")

    if etiquetas:
        total_primera_serie = sum(series[0]["valores"]) or 1
        for row_idx, label in enumerate(etiquetas, start=5):
            c_cat = ws_chart.cell(row=row_idx, column=1, value=_truncar(label, 28))
            c_cat.font = Font(name="Calibri", size=10, color=COLOR_TEXT)
            c_cat.border = border_cell
            for s_idx, serie in enumerate(series, start=2):
                val = float(serie["valores"][row_idx - 5])
                c_val = ws_chart.cell(row=row_idx, column=s_idx, value=val)
                c_val.font = Font(name="Calibri", size=10, color=COLOR_TEXT)
                c_val.number_format = '"$"#,##0' if chart_cfg["formato"] == "money" else "#,##0"
                c_val.border = border_cell
            # Fórmula de participación respecto al total de la serie 1
            c_p = ws_chart.cell(
                row=row_idx,
                column=pct_col,
                value=float(series[0]["valores"][row_idx - 5]) / total_primera_serie,
            )
            c_p.font = Font(name="Calibri", size=10, color=COLOR_MUTED)
            c_p.number_format = "0.0%"
            c_p.border = border_cell

        ultima_fila_chart = 4 + len(etiquetas)

        # Ajustar anchos en hoja Datos del Gráfico
        ws_chart.column_dimensions["A"].width = 32
        for s_idx in range(2, pct_col + 1):
            ws_chart.column_dimensions[get_column_letter(s_idx)].width = 19

        # Construir BarChart nativo
        bar_chart = BarChart()
        bar_chart.type = "bar" if chart_cfg["orientacion"] == "horizontal" else "col"
        bar_chart.style = 10
        bar_chart.grouping = "clustered"
        bar_chart.title = chart_cfg["titulo"]
        bar_chart.y_axis.title = "Monto (COP)" if bar_chart.type == "col" else None
        bar_chart.x_axis.title = None
        if len(series) > 1:
            bar_chart.legend.position = "b"
        else:
            bar_chart.legend = None

        data_ref = Reference(
            ws_chart,
            min_col=2,
            max_col=1 + len(series),
            min_row=4,
            max_row=ultima_fila_chart,
        )
        cats_ref = Reference(
            ws_chart,
            min_col=1,
            min_row=5,
            max_row=ultima_fila_chart,
        )
        bar_chart.add_data(data_ref, titles_from_data=True)
        bar_chart.set_categories(cats_ref)

        for idx_s, s_obj in enumerate(bar_chart.series):
            color_hex = series[idx_s]["color"] if idx_s < len(series) else COLOR_TEAL
            s_obj.graphicalProperties.solidFill = color_hex
            s_obj.graphicalProperties.line.solidFill = color_hex

        bar_chart.width = 24
        bar_chart.height = 10.5

        ws.add_chart(bar_chart, f"A{fila_actual}")
        fila_actual += 22  # Espacio reservado para que el gráfico no tape la tabla

    # 5. Tabla de Detalle
    ws.merge_cells(start_row=fila_actual, start_column=1, end_row=fila_actual, end_column=len(columnas))
    sec_tbl = ws.cell(
        row=fila_actual,
        column=1,
        value=f"DETALLE DE REGISTROS ({len(ctx['filas'])} filas)",
    )
    sec_tbl.font = Font(name="Calibri", size=11, bold=True, color=COLOR_NAVY)
    ws.row_dimensions[fila_actual].height = 22
    fila_actual += 1

    fila_encabezado = fila_actual
    ws.row_dimensions[fila_encabezado].height = 24
    for col_idx, col_def in enumerate(columnas, start=1):
        c = ws.cell(row=fila_encabezado, column=col_idx, value=col_def["label"])
        c.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        c.fill = fill_navy
        horiz = "right" if col_def["tipo"] in ("money", "int", "percent") else "center" if col_def["tipo"] == "status" else "left"
        c.alignment = Alignment(horizontal=horiz, vertical="center")
        c.border = border_cell

    filas = ctx["filas"]
    fila_inicio_datos = fila_encabezado + 1

    if not filas:
        ws.merge_cells(
            start_row=fila_inicio_datos,
            start_column=1,
            end_row=fila_inicio_datos,
            end_column=len(columnas),
        )
        vacia = ws.cell(
            row=fila_inicio_datos,
            column=1,
            value="No se encontraron registros disponibles para este reporte.",
        )
        vacia.font = Font(name="Calibri", size=10, italic=True, color=COLOR_MUTED)
        vacia.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[fila_inicio_datos].height = 24
    else:
        for idx_f, row_data in enumerate(filas):
            r = fila_inicio_datos + idx_f
            ws.row_dimensions[r].height = 20
            row_fill = fill_zebra if idx_f % 2 == 1 else fill_white

            for col_idx, col_def in enumerate(columnas, start=1):
                raw = row_data.get(col_def["key"])
                cell = ws.cell(row=r, column=col_idx)
                cell.fill = row_fill
                cell.border = border_cell
                cell.font = Font(name="Calibri", size=9.5, color=COLOR_TEXT)

                tipo_col = col_def["tipo"]
                if tipo_col == "money":
                    cell.value = float(raw or 0)
                    cell.number_format = '"$"#,##0'
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                elif tipo_col == "int":
                    cell.value = int(raw or 0)
                    cell.number_format = "#,##0"
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                elif tipo_col == "percent":
                    cell.value = float(raw or 0) / 100.0
                    cell.number_format = "0.0%"
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                elif tipo_col == "date":
                    cell.value = _fmt_fecha(raw)
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                elif tipo_col == "status":
                    cell.value = str(raw or "").upper()
                    cell.font = Font(name="Calibri", size=9, bold=True, color=COLOR_TEAL)
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                else:
                    cell.value = str(raw if raw is not None else "—")
                    cell.alignment = Alignment(horizontal="left", vertical="center")

        # Fila de totales con fórmulas SUM()
        fila_fin_datos = fila_inicio_datos + len(filas) - 1
        fila_total = fila_fin_datos + 1
        ws.row_dimensions[fila_total].height = 23
        for col_idx, col_def in enumerate(columnas, start=1):
            cell = ws.cell(row=fila_total, column=col_idx)
            cell.fill = fill_total
            cell.border = border_total
            cell.font = Font(name="Calibri", size=10, bold=True, color=COLOR_NAVY)
            if col_idx == 1:
                cell.value = "TOTALES"
                cell.alignment = Alignment(horizontal="left", vertical="center")
            elif col_def.get("sumar"):
                col_letra = get_column_letter(col_idx)
                cell.value = f"=SUM({col_letra}{fila_inicio_datos}:{col_letra}{fila_fin_datos})"
                cell.number_format = '"$"#,##0' if col_def["tipo"] == "money" else "#,##0"
                cell.alignment = Alignment(horizontal="right", vertical="center")

    # Autoajuste de anchos de columna
    for col_idx in range(1, num_cols + 1):
        col_letra = get_column_letter(col_idx)
        ancho_base = 16
        if col_idx <= len(columnas):
            peso = columnas[col_idx - 1].get("peso", 1.0)
            ancho_base = max(13, int(peso * 14))
            # Revisar longitud real de valores en la tabla
            max_len = len(columnas[col_idx - 1]["label"])
            for row_data in filas[:60]:
                val_str = str(row_data.get(columnas[col_idx - 1]["key"]) or "")
                max_len = max(max_len, min(len(val_str), 36))
            ancho_base = max(ancho_base, max_len + 4)
        ws.column_dimensions[col_letra].width = min(ancho_base, 38)

    # Configuración de impresión (horizontal, ajustar a 1 página de ancho)
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue(), nombre_archivo


# =============================================================================
# EXPORTACIÓN A PDF (.pdf) CON REPORTLAB
# =============================================================================


class _NumberedCanvas(pdf_canvas.Canvas):
    """Canvas personalizado que agrega encabezado corporativo y 'Página X de Y'."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self._meta: dict[str, str] = kwargs.pop("report_meta", {})
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_paginas = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._dibujar_marco(total_paginas)
            super().showPage()
        super().save()

    def _dibujar_marco(self, total_paginas: int) -> None:
        w, h = self._pagesize
        self.saveState()

        # Barra superior corporativa
        self.setFillColor(colors.HexColor(f"#{COLOR_NAVY}"))
        self.rect(0, h - 58, w, 58, stroke=0, fill=1)
        self.setFillColor(colors.HexColor(f"#{COLOR_CYAN}"))
        self.rect(0, h - 61, w, 3, stroke=0, fill=1)

        # Marca y título
        self.setFillColor(colors.HexColor("#71E3ED"))
        self.setFont("Helvetica-Bold", 8)
        self.drawString(36, h - 22, "TECHSTORE  ·  SISTEMA DE GESTIÓN COMERCIAL")

        self.setFillColor(colors.white)
        self.setFont("Helvetica-Bold", 15)
        self.drawString(36, h - 42, self._meta.get("titulo", "Reporte Ejecutivo"))

        # Metadata a la derecha
        self.setFillColor(colors.HexColor("#CBE0E8"))
        self.setFont("Helvetica", 8.5)
        self.drawRightString(w - 36, h - 25, f"Generado: {self._meta.get('fecha', '')}")
        self.drawRightString(w - 36, h - 40, f"Usuario: {self._meta.get('usuario', '')}")

        # Pie de página
        self.setStrokeColor(colors.HexColor(f"#{COLOR_BORDER}"))
        self.setLineWidth(0.7)
        self.line(36, 30, w - 36, 30)

        self.setFillColor(colors.HexColor(f"#{COLOR_MUTED}"))
        self.setFont("Helvetica", 8)
        self.drawString(36, 18, "TechStore · Reporte ejecutivo para la toma de decisiones")
        self.drawRightString(w - 36, 18, f"Página {self._pageNumber} de {total_paginas}")

        self.restoreState()


def _construir_grafico_pdf(chart_cfg: dict[str, Any], width: float = 455, height: float = 192) -> Drawing:
    """Genera un gráfico vectorial limpio con ReportLab (horizontal o vertical)."""
    d = Drawing(width, height)

    # Fondo de tarjeta blanca con borde suave
    d.add(
        Rect(
            0,
            0,
            width,
            height,
            rx=6,
            ry=6,
            fillColor=colors.white,
            strokeColor=colors.HexColor(f"#{COLOR_BORDER}"),
            strokeWidth=0.8,
        )
    )

    # Título y subtítulo del gráfico
    d.add(
        String(
            14,
            height - 19,
            chart_cfg["titulo"],
            fontName="Helvetica-Bold",
            fontSize=10,
            fillColor=colors.HexColor(f"#{COLOR_NAVY}"),
        )
    )
    d.add(
        String(
            14,
            height - 31,
            chart_cfg["subtitulo"],
            fontName="Helvetica",
            fontSize=7.5,
            fillColor=colors.HexColor(f"#{COLOR_MUTED}"),
        )
    )

    etiquetas = chart_cfg["etiquetas"]
    series = chart_cfg["series"]

    if not etiquetas or not any(any(v != 0 for v in s["valores"]) for s in series):
        d.add(
            String(
                width / 2,
                height / 2 - 6,
                "Sin datos suficientes para graficar en este reporte.",
                fontName="Helvetica-Oblique",
                fontSize=9,
                fillColor=colors.HexColor(f"#{COLOR_MUTED}"),
                textAnchor="middle",
            )
        )
        return d

    todos_valores = [v for s in series for v in s["valores"]]
    max_val = max(todos_valores) if todos_valores else 1
    min_val = min(0, min(todos_valores)) if todos_valores else 0
    techo = max_val * 1.18 if max_val > 0 else 10

    orientacion = chart_cfg.get("orientacion", "vertical")
    if orientacion == "horizontal":
        bc = HorizontalBarChart()
        bc.x = 128
        bc.y = 22
        bc.width = width - 148
        bc.height = height - 66
        # Mostrar el mayor arriba
        etiquetas_rev = list(reversed([_truncar(e, 22) for e in etiquetas]))
        bc.data = [list(reversed(s["valores"])) for s in series]
        bc.categoryAxis.categoryNames = etiquetas_rev
        bc.categoryAxis.labels.fontName = "Helvetica"
        bc.categoryAxis.labels.fontSize = 7.5
        bc.categoryAxis.labels.fillColor = colors.HexColor(f"#{COLOR_TEXT}")
        bc.categoryAxis.strokeColor = colors.HexColor(f"#{COLOR_BORDER}")

        bc.valueAxis.valueMin = min_val
        bc.valueAxis.valueMax = techo
        bc.valueAxis.labels.fontName = "Helvetica"
        bc.valueAxis.labels.fontSize = 7
        bc.valueAxis.labels.fillColor = colors.HexColor(f"#{COLOR_MUTED}")
        bc.valueAxis.labelTextFormat = _fmt_compacto
        bc.valueAxis.strokeColor = colors.HexColor(f"#{COLOR_BORDER}")
        bc.valueAxis.visibleGrid = True
        bc.valueAxis.gridStrokeColor = colors.HexColor("#EDF3F6")
        bc.barSpacing = 2
        bc.groupSpacing = 6
    else:
        bc = VerticalBarChart()
        bc.x = 56
        bc.y = 32 if len(series) == 1 else 36
        bc.width = width - 74
        bc.height = height - (76 if len(series) == 1 else 84)
        bc.data = [s["valores"] for s in series]
        rotar = len(etiquetas) > 5
        bc.categoryAxis.categoryNames = [_truncar(e, 16) for e in etiquetas]
        bc.categoryAxis.labels.fontName = "Helvetica"
        bc.categoryAxis.labels.fontSize = 7
        bc.categoryAxis.labels.fillColor = colors.HexColor(f"#{COLOR_TEXT}")
        bc.categoryAxis.labels.boxAnchor = "ne" if rotar else "n"
        bc.categoryAxis.labels.angle = 16 if rotar else 0
        bc.categoryAxis.labels.dy = -4
        bc.categoryAxis.strokeColor = colors.HexColor(f"#{COLOR_BORDER}")

        bc.valueAxis.valueMin = min_val
        bc.valueAxis.valueMax = techo
        bc.valueAxis.labels.fontName = "Helvetica"
        bc.valueAxis.labels.fontSize = 7
        bc.valueAxis.labels.fillColor = colors.HexColor(f"#{COLOR_MUTED}")
        bc.valueAxis.labelTextFormat = _fmt_compacto
        bc.valueAxis.strokeColor = colors.HexColor(f"#{COLOR_BORDER}")
        bc.valueAxis.visibleGrid = True
        bc.valueAxis.gridStrokeColor = colors.HexColor("#EDF3F6")
        bc.barSpacing = 2
        bc.groupSpacing = 10

    bc.strokeColor = None
    colores_barra = chart_cfg.get("colores_barra")
    for idx_s, serie in enumerate(series):
        bc.bars[idx_s].fillColor = colors.HexColor(f"#{serie['color']}")
        bc.bars[idx_s].strokeColor = None
    if colores_barra and len(series) == 1:
        for idx_b, col_hex in enumerate(colores_barra):
            bc.bars[(0, idx_b)].fillColor = colors.HexColor(f"#{col_hex}")
            bc.bars[(0, idx_b)].strokeColor = None

    d.add(bc)

    # Leyenda si hay múltiples series
    if len(series) > 1:
        legend = Legend()
        legend.x = width - 160
        legend.y = height - 18
        legend.alignment = "right"
        legend.fontName = "Helvetica-Bold"
        legend.fontSize = 7.5
        legend.dx = 8
        legend.dy = 7
        legend.dxTextSpace = 4
        legend.deltax = 78
        legend.strokeWidth = 0
        legend.strokeColor = None
        legend.columnMaximum = 1
        legend.colorNamePairs = [
            (colors.HexColor(f"#{s['color']}"), s["nombre"]) for s in series
        ]
        d.add(legend)

    return d


def generar_pdf_reporte(
    db: Session,
    tipo: str,
    usuario: Usuario | None = None,
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
) -> tuple[bytes, str]:
    """Genera un reporte PDF ejecutivo en horizontal con KPIs, gráfico, análisis y tabla."""
    ctx = construir_contexto_reporte(
        db, tipo, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta
    )
    ahora = datetime.now()
    nombre_archivo = f"TechStore_Reporte_{ctx['slug']}_{ahora.strftime('%Y-%m-%d')}.pdf"

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=36,
        rightMargin=36,
        topMargin=74,
        bottomMargin=40,
        title=f"TechStore - {ctx['titulo']}",
        author=_nombre_usuario(usuario),
    )

    styles = getSampleStyleSheet()
    st_kpi_lbl = ParagraphStyle(
        "KpiLbl", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=7.2,
        textColor=colors.HexColor(f"#{COLOR_MUTED}"), leading=9,
    )
    st_kpi_val = ParagraphStyle(
        "KpiVal", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=14,
        textColor=colors.HexColor(f"#{COLOR_NAVY}"), leading=17, spaceBefore=2, spaceAfter=2,
    )
    st_kpi_nota = ParagraphStyle(
        "KpiNota", parent=styles["Normal"], fontName="Helvetica", fontSize=7.2,
        textColor=colors.HexColor(f"#{COLOR_MUTED}"), leading=9,
    )
    st_ins_title = ParagraphStyle(
        "InsTitle", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=9,
        textColor=colors.HexColor(f"#{COLOR_TEAL}"), leading=12, spaceAfter=5,
    )
    st_ins_item = ParagraphStyle(
        "InsItem", parent=styles["Normal"], fontName="Helvetica", fontSize=8.2,
        textColor=colors.HexColor(f"#{COLOR_TEXT}"), leading=11.5, spaceAfter=5,
    )
    st_sec = ParagraphStyle(
        "Sec", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=10.5,
        textColor=colors.HexColor(f"#{COLOR_NAVY}"), spaceBefore=6, spaceAfter=6,
    )
    st_th = ParagraphStyle(
        "Th", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=8.2,
        textColor=colors.white, leading=10,
    )
    st_td_l = ParagraphStyle(
        "TdL", parent=styles["Normal"], fontName="Helvetica", fontSize=8,
        textColor=colors.HexColor(f"#{COLOR_TEXT}"), leading=10, alignment=TA_LEFT,
    )
    st_td_r = ParagraphStyle(
        "TdR", parent=st_td_l, alignment=TA_RIGHT,
    )
    st_td_c = ParagraphStyle(
        "TdC", parent=st_td_l, alignment=TA_CENTER,
    )
    st_td_status = ParagraphStyle(
        "TdSt", parent=st_td_c, fontName="Helvetica-Bold", fontSize=7.5,
        textColor=colors.HexColor(f"#{COLOR_TEAL}"),
    )

    ancho_util = 720.0  # landscape(letter) 792 - 72
    elementos: list[Any] = []

    # 1. Tarjetas KPI (4 columnas)
    kpi_celdas = []
    kpi_styles = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]
    for idx, kpi in enumerate(ctx["kpis"][:4]):
        if kpi["tipo"] == "money":
            val_txt = _fmt_cop(kpi["valor"])
        elif kpi["tipo"] == "percent":
            val_txt = f"{float(kpi['valor']):.1f}%"
        else:
            val_txt = f"{int(kpi['valor']):,}".replace(",", ".")

        card_inner = Table(
            [
                [Paragraph(kpi["label"], st_kpi_lbl)],
                [Paragraph(val_txt, st_kpi_val)],
                [Paragraph(kpi["nota"], st_kpi_nota)],
            ],
            colWidths=[(ancho_util - 24) / 4],
        )
        accent = KPI_ACCENTS[idx % len(KPI_ACCENTS)]
        card_inner.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                    ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor(f"#{COLOR_BORDER}")),
                    ("LINEABOVE", (0, 0), (-1, 0), 3, colors.HexColor(f"#{accent}")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, 0), 7),
                    ("BOTTOMPADDING", (0, -1), (-1, -1), 7),
                    ("TOPPADDING", (0, 1), (-1, -1), 1),
                    ("BOTTOMPADDING", (0, 0), (-1, -2), 1),
                ]
            )
        )
        kpi_celdas.append(card_inner)

    kpi_grid = Table(
        [kpi_celdas],
        colWidths=[ancho_util / 4] * 4,
    )
    kpi_grid.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    elementos.append(kpi_grid)
    elementos.append(Spacer(1, 12))

    # 2. Sección Visual: Gráfico de Decisiones (izq) + Panel de Conclusiones (der)
    chart_drawing = _construir_grafico_pdf(ctx["chart"], width=452, height=190)

    ins_rows = [[Paragraph("ANÁLISIS PARA TOMA DE DECISIONES", st_ins_title)]]
    for texto in ctx["conclusiones"]:
        ins_rows.append([Paragraph(f"• {texto}", st_ins_item)])

    ins_card = Table(ins_rows, colWidths=[254])
    ins_card.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(f"#{COLOR_MINT_BG}")),
                ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor(f"#{COLOR_BORDER}")),
                ("LINEBEFORE", (0, 0), (0, -1), 3.2, colors.HexColor(f"#{COLOR_TEAL}")),
                ("LEFTPADDING", (0, 0), (-1, -1), 11),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, 0), 10),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
                ("TOPPADDING", (0, 1), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -2), 2),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )

    visual_row = Table(
        [[chart_drawing, ins_card]],
        colWidths=[462, 258],
    )
    visual_row.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    elementos.append(visual_row)
    elementos.append(Spacer(1, 14))

    # 3. Tabla de Detalle
    columnas = ctx["columnas"]
    filas = ctx["filas"]
    elementos.append(
        Paragraph(f"Detalle de registros ({len(filas)} fila{'s' if len(filas) != 1 else ''})", st_sec)
    )

    suma_pesos = sum(float(c.get("peso", 1.0)) for c in columnas)
    col_widths = [ancho_util * (float(c.get("peso", 1.0)) / suma_pesos) for c in columnas]

    header_cells = []
    for c in columnas:
        align = TA_RIGHT if c["tipo"] in ("money", "int", "percent") else TA_CENTER if c["tipo"] in ("status", "date") else TA_LEFT
        header_cells.append(
            Paragraph(c["label"], ParagraphStyle("ThCol", parent=st_th, alignment=align))
        )

    tabla_data: list[list[Any]] = [header_cells]

    if not filas:
        tabla_data.append(
            [Paragraph("No hay registros disponibles para este reporte.", st_td_c)]
            + [""] * (len(columnas) - 1)
        )
    else:
        for row_data in filas:
            fila_pdf = []
            for c in columnas:
                raw = row_data.get(c["key"])
                t = c["tipo"]
                if t == "money":
                    fila_pdf.append(Paragraph(_fmt_cop(raw), st_td_r))
                elif t == "int":
                    fila_pdf.append(Paragraph(f"{int(raw or 0):,}".replace(",", "."), st_td_r))
                elif t == "percent":
                    fila_pdf.append(Paragraph(f"{float(raw or 0):.1f}%", st_td_r))
                elif t == "date":
                    fila_pdf.append(Paragraph(_fmt_fecha(raw), st_td_c))
                elif t == "status":
                    fila_pdf.append(Paragraph(str(raw or "").upper(), st_td_status))
                else:
                    fila_pdf.append(Paragraph(str(raw if raw is not None else "—"), st_td_l))
            tabla_data.append(fila_pdf)

        # Fila de totales
        st_tot_l = ParagraphStyle("TotL", parent=st_td_l, fontName="Helvetica-Bold", textColor=colors.HexColor(f"#{COLOR_NAVY}"))
        st_tot_r = ParagraphStyle("TotR", parent=st_td_r, fontName="Helvetica-Bold", textColor=colors.HexColor(f"#{COLOR_NAVY}"))
        fila_tot = []
        for idx_c, c in enumerate(columnas):
            if idx_c == 0:
                fila_tot.append(Paragraph("TOTALES", st_tot_l))
            elif c.get("sumar"):
                suma = sum(float(r.get(c["key"]) or 0) for r in filas)
                txt = _fmt_cop(suma) if c["tipo"] == "money" else f"{int(round(suma)):,}".replace(",", ".")
                fila_tot.append(Paragraph(txt, st_tot_r))
            else:
                fila_tot.append("")
        tabla_data.append(fila_tot)

    tbl = Table(tabla_data, colWidths=col_widths, repeatRows=1)
    tbl_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(f"#{COLOR_NAVY}")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, 0), 7),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 7),
        ("TOPPADDING", (0, 1), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 5),
        ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor(f"#{COLOR_BORDER}")),
    ]
    if not filas:
        tbl_style.append(("SPAN", (0, 1), (-1, 1)))
    else:
        for r_idx in range(1, len(tabla_data) - 1):
            if r_idx % 2 == 0:
                tbl_style.append(("BACKGROUND", (0, r_idx), (-1, r_idx), colors.HexColor(f"#{COLOR_ZEBRA}")))
        # Estilo fila totales
        last_r = len(tabla_data) - 1
        tbl_style.extend(
            [
                ("BACKGROUND", (0, last_r), (-1, last_r), colors.HexColor("#E2F3F8")),
                ("LINEABOVE", (0, last_r), (-1, last_r), 1.4, colors.HexColor(f"#{COLOR_TEAL}")),
                ("TOPPADDING", (0, last_r), (-1, last_r), 6),
                ("BOTTOMPADDING", (0, last_r), (-1, last_r), 6),
            ]
        )

    tbl.setStyle(TableStyle(tbl_style))
    elementos.append(tbl)

    report_meta = {
        "titulo": ctx["titulo"],
        "fecha": ahora.strftime("%d/%m/%Y %H:%M"),
        "usuario": _nombre_usuario(usuario),
    }

    doc.build(
        elementos,
        canvasmaker=lambda *args, **kwargs: _NumberedCanvas(
            *args, report_meta=report_meta, **kwargs
        ),
    )
    return buffer.getvalue(), nombre_archivo
