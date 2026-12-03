import { useMemo, useState } from 'react'
import { money } from '../../lib/api'
import type { Row } from './types'

type Props = {
  report: unknown
  reportType: string
  loading: boolean
}

type BarItem = {
  label: string
  value: number
  secondaryValue?: number
  meta?: string
  color?: string
  alert?: string
}

type DonutSlice = {
  label: string
  value: number
  color: string
}

type Insight = {
  title: string
  text: string
  tone: 'info' | 'good' | 'warn'
}

const PALETTE = ['#087eaa', '#159c72', '#4d8fd5', '#e09132', '#7f74d5', '#19a3be']

function compactCop(value: number): string {
  const sign = value < 0 ? '-' : ''
  const abs = Math.abs(value)
  if (abs >= 1_000_000_000) return `${sign}$${(abs / 1_000_000_000).toFixed(1)}B`
  if (abs >= 1_000_000) return `${sign}$${(abs / 1_000_000).toFixed(1)}M`
  if (abs >= 1_000) return `${sign}$${Math.round(abs / 1_000)}k`
  return `${sign}$${Math.round(abs)}`
}

function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text
}

function DonutChart({
  title,
  subtitle,
  slices,
  centerLabel,
  centerValue,
  formatAsMoney = true,
}: {
  title: string
  subtitle: string
  slices: DonutSlice[]
  centerLabel: string
  centerValue: string
  formatAsMoney?: boolean
}) {
  const [hovered, setHovered] = useState<number | null>(null)
  const total = slices.reduce((sum, s) => sum + Math.max(0, s.value), 0)
  const radius = 56
  const circumference = 2 * Math.PI * radius
  const segments = useMemo(() => {
    if (total <= 0) return []
    const out: { slice: DonutSlice; dash: number; offset: number }[] = []
    let acc = 0
    for (const slice of slices) {
      const frac = Math.max(0, slice.value) / total
      out.push({ slice, dash: frac * circumference, offset: -acc * circumference })
      acc += frac
    }
    return out
  }, [slices, total, circumference])

  return (
    <section className="panel chart-card">
      <div className="chart-card-head">
        <div>
          <h3>{title}</h3>
          <p className="muted">{subtitle}</p>
        </div>
      </div>

      {total <= 0 ? (
        <div className="chart-empty">Sin datos suficientes para distribuir.</div>
      ) : (
        <div className="donut-layout">
          <div className="donut-svg-wrap">
            <svg viewBox="0 0 156 156" className="donut-svg" role="img" aria-label={title}>
              <circle cx="78" cy="78" r={radius} fill="none" stroke="#edf4f6" strokeWidth="20" />
              {segments.map(({ slice, dash, offset }, idx) => {
                const isActive = hovered === idx
                return (
                  <circle
                    key={slice.label}
                    cx="78"
                    cy="78"
                    r={radius}
                    fill="none"
                    stroke={slice.color}
                    strokeWidth={isActive ? 24 : 20}
                    strokeDasharray={`${dash} ${circumference}`}
                    strokeDashoffset={offset}
                    transform="rotate(-90 78 78)"
                    style={{ transition: 'stroke-width 0.18s ease', cursor: 'pointer' }}
                    onMouseEnter={() => setHovered(idx)}
                    onMouseLeave={() => setHovered(null)}
                  />
                )
              })}
              <text x="78" y="72" textAnchor="middle" className="donut-center-label">
                {hovered !== null ? truncate(slices[hovered].label, 14) : centerLabel}
              </text>
              <text x="78" y="90" textAnchor="middle" className="donut-center-value">
                {hovered !== null
                  ? `${((slices[hovered].value / total) * 100).toFixed(1)}%`
                  : centerValue}
              </text>
            </svg>
          </div>

          <ul className="donut-legend">
            {slices.map((slice, idx) => {
              const pct = (slice.value / total) * 100
              return (
                <li
                  key={slice.label}
                  className={hovered === idx ? 'active' : ''}
                  onMouseEnter={() => setHovered(idx)}
                  onMouseLeave={() => setHovered(null)}
                >
                  <span className="legend-dot" style={{ background: slice.color }} />
                  <span className="legend-name">{slice.label}</span>
                  <strong>{formatAsMoney ? money(slice.value) : slice.value}</strong>
                  <small>{pct.toFixed(1)}%</small>
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </section>
  )
}

function HorizontalBarsCard({
  title,
  subtitle,
  items,
  totalReference,
  valueFormat = 'money',
}: {
  title: string
  subtitle: string
  items: BarItem[]
  totalReference: number
  valueFormat?: 'money' | 'percent'
}) {
  const maxVal = Math.max(...items.map(i => i.value), 1)
  return (
    <section className="panel chart-card">
      <div className="chart-card-head">
        <div>
          <h3>{title}</h3>
          <p className="muted">{subtitle}</p>
        </div>
      </div>

      {!items.length ? (
        <div className="chart-empty">No hay registros para graficar en este reporte.</div>
      ) : (
        <div className="hbar-list">
          {items.map((item, idx) => {
            const widthPct = Math.max(3, (item.value / maxVal) * 100)
            const sharePct = totalReference > 0 ? (item.value / totalReference) * 100 : 0
            return (
              <div className="hbar-row" key={`${item.label}-${idx}`}>
                <div className="hbar-top">
                  <span className="hbar-label" title={item.label}>
                    {truncate(item.label, 34)}
                    {item.alert && <em className="hbar-alert">{item.alert}</em>}
                  </span>
                  <span className="hbar-nums">
                    <strong>
                      {valueFormat === 'percent' ? `${item.value.toFixed(1)}%` : money(item.value)}
                    </strong>
                    {valueFormat === 'money' && totalReference > 0 && (
                      <small>{sharePct.toFixed(1)}%</small>
                    )}
                    {item.meta && <small className="hbar-meta">· {item.meta}</small>}
                  </span>
                </div>
                <div className="hbar-track">
                  <div
                    className="hbar-fill"
                    style={{
                      width: `${Math.min(100, widthPct)}%`,
                      background: item.color ?? PALETTE[idx % PALETTE.length],
                    }}
                  />
                </div>
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}

function VerticalComparisonChart({
  title,
  subtitle,
  items,
  primaryName,
  secondaryName,
  primaryColor = '#087eaa',
  secondaryColor = '#159c72',
  multiColorSingleSeries = false,
}: {
  title: string
  subtitle: string
  items: BarItem[]
  primaryName: string
  secondaryName?: string
  primaryColor?: string
  secondaryColor?: string
  multiColorSingleSeries?: boolean
}) {
  const [activeIdx, setActiveIdx] = useState<number | null>(null)
  const hasSecondary = Boolean(secondaryName)
  const maxVal = Math.max(
    ...items.flatMap(i => [Math.max(0, i.value), Math.max(0, i.secondaryValue ?? 0)]),
    1,
  )
  const chartW = 560
  const chartH = 225
  const padL = 56
  const padR = 16
  const padT = 20
  const padB = 46
  const plotW = chartW - padL - padR
  const plotH = chartH - padT - padB
  const ticks = [0, 0.25, 0.5, 0.75, 1]

  return (
    <section className="panel chart-card">
      <div className="chart-card-head">
        <div>
          <h3>{title}</h3>
          <p className="muted">{subtitle}</p>
        </div>
        {hasSecondary && (
          <div className="vbar-legend">
            <span>
              <i style={{ background: primaryColor }} />
              {primaryName}
            </span>
            <span>
              <i style={{ background: secondaryColor }} />
              {secondaryName}
            </span>
          </div>
        )}
      </div>

      {!items.length ? (
        <div className="chart-empty">No hay datos suficientes para graficar.</div>
      ) : (
        <div className="vbar-svg-wrap">
          <svg
            viewBox={`0 0 ${chartW} ${chartH}`}
            className="vbar-svg"
            role="img"
            aria-label={title}
          >
            {ticks.map(t => {
              const y = padT + plotH * (1 - t)
              return (
                <g key={t}>
                  <line
                    x1={padL}
                    x2={chartW - padR}
                    y1={y}
                    y2={y}
                    stroke={t === 0 ? '#cfe0e6' : '#edf4f6'}
                    strokeWidth={t === 0 ? 1.2 : 1}
                  />
                  <text x={padL - 8} y={y + 3} textAnchor="end" className="vbar-axis-tick">
                    {compactCop(maxVal * t)}
                  </text>
                </g>
              )
            })}

            {items.map((item, idx) => {
              const slotW = plotW / items.length
              const centerX = padL + slotW * idx + slotW / 2
              const isHover = activeIdx === idx
              const barW = hasSecondary
                ? Math.min(24, Math.max(12, slotW * 0.28))
                : Math.min(44, Math.max(18, slotW * 0.46))

              const h1 = Math.max(2, (Math.max(0, item.value) / maxVal) * plotH)
              const y1 = padT + plotH - h1
              const x1 = hasSecondary ? centerX - barW - 2 : centerX - barW / 2
              const fill1 = multiColorSingleSeries
                ? (item.color ?? PALETTE[idx % PALETTE.length])
                : primaryColor

              const val2 = Math.max(0, item.secondaryValue ?? 0)
              const h2 = Math.max(2, (val2 / maxVal) * plotH)
              const y2 = padT + plotH - h2
              const x2 = centerX + 2

              return (
                <g
                  key={`${item.label}-${idx}`}
                  onMouseEnter={() => setActiveIdx(idx)}
                  onMouseLeave={() => setActiveIdx(null)}
                  style={{ cursor: 'pointer' }}
                >
                  {isHover && (
                    <rect
                      x={padL + slotW * idx + 4}
                      y={padT}
                      width={slotW - 8}
                      height={plotH}
                      rx={6}
                      fill="#e5f4fa"
                      opacity={0.55}
                    />
                  )}
                  <rect
                    x={x1}
                    y={y1}
                    width={barW}
                    height={h1}
                    rx={4}
                    fill={fill1}
                    opacity={activeIdx === null || isHover ? 1 : 0.65}
                  />
                  {!hasSecondary && (
                    <text x={centerX} y={y1 - 6} textAnchor="middle" className="vbar-val-lbl">
                      {compactCop(item.value)}
                    </text>
                  )}
                  {hasSecondary && (
                    <rect
                      x={x2}
                      y={y2}
                      width={barW}
                      height={h2}
                      rx={4}
                      fill={secondaryColor}
                      opacity={activeIdx === null || isHover ? 1 : 0.65}
                    />
                  )}
                  <text
                    x={centerX}
                    y={padT + plotH + 16}
                    textAnchor="middle"
                    className="vbar-cat-lbl"
                  >
                    {truncate(item.label, items.length > 5 ? 11 : 15)}
                  </text>
                  {item.meta && (
                    <text
                      x={centerX}
                      y={padT + plotH + 29}
                      textAnchor="middle"
                      className="vbar-meta-lbl"
                    >
                      {item.meta}
                    </text>
                  )}
                </g>
              )
            })}
          </svg>

          {activeIdx !== null && items[activeIdx] && (
            <div className="vbar-hover-summary">
              <strong>{items[activeIdx].label}</strong>
              <span>
                {primaryName}: <b>{money(items[activeIdx].value)}</b>
              </span>
              {hasSecondary && items[activeIdx].secondaryValue !== undefined && (
                <span>
                  {secondaryName}: <b>{money(items[activeIdx].secondaryValue)}</b>
                </span>
              )}
              {items[activeIdx].meta && <small>{items[activeIdx].meta}</small>}
            </div>
          )}
        </div>
      )}
    </section>
  )
}

export default function ReportChart({ report, reportType, loading }: Props) {
  const analytics = useMemo(() => {
    if (!report) return null

    if (reportType === 'ventas' && !Array.isArray(report) && typeof report === 'object') {
      const obj = report as Row
      const ventas = Array.isArray(obj.ventas) ? (obj.ventas as Row[]) : []
      const ingresos = Number(obj.ingresos_totales ?? 0)
      const descuentos = Number(obj.descuentos_totales ?? 0)
      const cantidad = Number(obj.cantidad_ventas ?? ventas.length)

      const byClient = new Map<string, { total: number; count: number }>()
      const byMethod = new Map<string, number>()
      for (const v of ventas) {
        const client = String(v.cliente ?? 'Sin cliente')
        const total = Number(v.total ?? 0)
        const prev = byClient.get(client) ?? { total: 0, count: 0 }
        byClient.set(client, { total: prev.total + total, count: prev.count + 1 })
        const method = String(v.metodo_pago ?? 'otro').toUpperCase()
        byMethod.set(method, (byMethod.get(method) ?? 0) + total)
      }

      const clientBars: BarItem[] = [...byClient.entries()]
        .sort((a, b) => b[1].total - a[1].total)
        .slice(0, 6)
        .map(([label, info]) => ({
          label,
          value: info.total,
          meta: `${info.count} venta${info.count === 1 ? '' : 's'}`,
          color: '#087eaa',
        }))

      const methodSlices: DonutSlice[] = [...byMethod.entries()]
        .sort((a, b) => b[1] - a[1])
        .map(([label, value], idx) => ({
          label,
          value,
          color: PALETTE[idx % PALETTE.length],
        }))

      const ticket = cantidad > 0 ? ingresos / cantidad : 0
      const topClient = clientBars[0]
      const topMethod = methodSlices[0]
      const insights: Insight[] = []
      if (topClient && ingresos > 0) {
        const share = (topClient.value / ingresos) * 100
        insights.push({
          title: 'Concentración comercial',
          text: `${topClient.label} aporta ${money(topClient.value)} (${share.toFixed(1)}% de los ingresos).`,
          tone: share >= 50 ? 'warn' : 'info',
        })
      }
      if (topMethod && ingresos > 0) {
        insights.push({
          title: 'Método de pago líder',
          text: `${topMethod.label} representa el ${((topMethod.value / ingresos) * 100).toFixed(1)}% de lo facturado.`,
          tone: 'good',
        })
      }
      insights.push({
        title: 'Ticket promedio y descuentos',
        text: `Promedio de ${money(ticket)} por venta. Descuentos acumulados: ${money(descuentos)}.`,
        tone: 'info',
      })

      return { kind: 'ventas' as const, clientBars, methodSlices, ingresos, cantidad, insights }
    }

    if (reportType === 'compras' && !Array.isArray(report) && typeof report === 'object') {
      const obj = report as Row
      const compras = Array.isArray(obj.compras) ? (obj.compras as Row[]) : []
      const totalCompras = Number(obj.valor_total_compras ?? 0)
      const cantidad = Number(obj.cantidad_compras ?? compras.length)

      const byProvider = new Map<string, { total: number; count: number }>()
      let recibidas = 0
      let pendientes = 0
      for (const c of compras) {
        const prov = String(c.proveedor ?? 'Sin proveedor')
        const val = Number(c.total ?? 0)
        const prev = byProvider.get(prov) ?? { total: 0, count: 0 }
        byProvider.set(prov, { total: prev.total + val, count: prev.count + 1 })
        if (String(c.estado) === 'pendiente') pendientes += 1
        else recibidas += 1
      }

      const providerBars: BarItem[] = [...byProvider.entries()]
        .sort((a, b) => b[1].total - a[1].total)
        .slice(0, 6)
        .map(([label, info]) => ({
          label,
          value: info.total,
          meta: `${info.count} orden${info.count === 1 ? '' : 'es'}`,
          color: '#4d8fd5',
        }))

      const statusSlices: DonutSlice[] = [
        ...(recibidas > 0 ? [{ label: 'Recibidas', value: recibidas, color: '#159c72' }] : []),
        ...(pendientes > 0 ? [{ label: 'Pendientes', value: pendientes, color: '#e09132' }] : []),
      ]

      const topProv = providerBars[0]
      const insights: Insight[] = []
      if (topProv && totalCompras > 0) {
        const share = (topProv.value / totalCompras) * 100
        insights.push({
          title: 'Dependencia de proveedor',
          text: `${topProv.label} concentra el ${share.toFixed(1)}% del gasto (${money(topProv.value)}). ${share >= 50 ? 'Conviene negociar descuento por volumen o diversificar.' : 'Buen equilibrio de abastecimiento.'}`,
          tone: share >= 50 ? 'warn' : 'good',
        })
      }
      insights.push({
        title: 'Estado logístico',
        text:
          pendientes > 0
            ? `Hay ${pendientes} orden(es) pendiente(s) por ingresar a bodega.`
            : `Todas las ${recibidas} órdenes registradas ya fueron recibidas en inventario.`,
        tone: pendientes > 0 ? 'warn' : 'good',
      })
      insights.push({
        title: 'Valor promedio de compra',
        text: `Cada orden promedia ${money(cantidad > 0 ? totalCompras / cantidad : 0)} entre ${byProvider.size} proveedor(es).`,
        tone: 'info',
      })

      return { kind: 'compras' as const, providerBars, statusSlices, totalCompras, cantidad, insights }
    }

    if (reportType === 'top' && Array.isArray(report)) {
      const items = report as Row[]
      const topItems = items.slice(0, 6)
      const totalIng = items.reduce((s, p) => s + Number(p.ingresos_generados ?? 0), 0)
      const totalUt = items.reduce((s, p) => s + Number(p.utilidad_bruta ?? 0), 0)
      const avgMargin = totalIng > 0 ? (totalUt / totalIng) * 100 : 0

      const comparisonBars: BarItem[] = topItems.map(p => ({
        label: String(p.nombre ?? p.sku ?? 'Producto'),
        value: Number(p.ingresos_generados ?? 0),
        secondaryValue: Number(p.utilidad_bruta ?? 0),
        meta: `${Number(p.unidades_vendidas ?? 0)} uds.`,
      }))

      const marginBars: BarItem[] = topItems.map((p, idx) => {
        const ing = Number(p.ingresos_generados ?? 0)
        const ut = Number(p.utilidad_bruta ?? 0)
        const margin = ing > 0 ? (ut / ing) * 100 : 0
        const stock = Number(p.stock_actual ?? 0)
        return {
          label: String(p.nombre ?? p.sku ?? 'Producto'),
          value: margin,
          meta: `Stock: ${stock}`,
          alert: stock <= 5 ? 'Stock crítico' : undefined,
          color: stock <= 5 ? '#e09132' : PALETTE[idx % PALETTE.length],
        }
      })

      const lowStockTop = items.filter(p => Number(p.stock_actual ?? 0) <= 5)
      const star = items[0]
      const insights: Insight[] = []
      if (star) {
        insights.push({
          title: 'Producto líder en ventas',
          text: `${String(star.nombre)} encabeza el ranking con ${Number(star.unidades_vendidas ?? 0)} uds. y ${money(star.utilidad_bruta)} de utilidad bruta.`,
          tone: 'good',
        })
      }
      insights.push({
        title: 'Margen bruto del Top',
        text: `Rentabilidad promedio del ${avgMargin.toFixed(1)}% (${money(totalUt)} de utilidad sobre ${money(totalIng)}).`,
        tone: 'info',
      })
      insights.push({
        title: lowStockTop.length > 0 ? 'Alerta de reposición prioritaria' : 'Disponibilidad saludable',
        text:
          lowStockTop.length > 0
            ? `${lowStockTop.length} producto(s) estrella tienen stock <= 5 uds. (${lowStockTop.slice(0, 2).map(p => String(p.nombre)).join(', ')}). Reponer pronto para no perder ventas.`
            : 'Todos los productos más vendidos mantienen stock por encima del nivel crítico.',
        tone: lowStockTop.length > 0 ? 'warn' : 'good',
      })

      return { kind: 'top' as const, comparisonBars, marginBars, insights }
    }

    if (reportType === 'finanzas' && !Array.isArray(report) && typeof report === 'object') {
      const obj = report as Row
      const compras = Number(obj.valor_total_compras ?? 0)
      const ingresos = Number(obj.ingresos_por_ventas ?? 0)
      const costo = Number(obj.costo_productos_vendidos ?? 0)
      const utilidad = Number(obj.utilidad_bruta ?? 0)
      const inventario = Number(obj.valor_inventario_actual_al_costo ?? 0)
      const existencias = Array.isArray(obj.existencias_finales) ? (obj.existencias_finales as Row[]) : []

      const financeBars: BarItem[] = [
        { label: 'Compras', value: compras, color: '#4d8fd5' },
        { label: 'Ingresos', value: ingresos, color: '#087eaa' },
        { label: 'Costo Vendido', value: costo, color: '#e09132' },
        { label: 'Utilidad Bruta', value: utilidad, color: '#159c72' },
        { label: 'Inv. al Costo', value: inventario, color: '#7f74d5' },
      ]

      const invBars: BarItem[] = [...existencias]
        .sort((a, b) => Number(b.valor_inventario_costo ?? 0) - Number(a.valor_inventario_costo ?? 0))
        .slice(0, 5)
        .map(e => {
          const stock = Number(e.stock_actual ?? 0)
          const min = Number(e.stock_minimo ?? 0)
          return {
            label: String(e.nombre ?? e.sku ?? 'Producto'),
            value: Number(e.valor_inventario_costo ?? 0),
            meta: `${stock} uds.`,
            alert: stock <= min ? 'Bajo mínimo' : undefined,
            color: stock <= min ? '#e09132' : '#7f74d5',
          }
        })

      const margin = ingresos > 0 ? (utilidad / ingresos) * 100 : 0
      const lowMin = existencias.filter(e => Number(e.stock_actual ?? 0) <= Number(e.stock_minimo ?? 0))
      const insights: Insight[] = [
        {
          title: 'Rentabilidad operativa',
          text: `Margen bruto global de ${margin.toFixed(1)}% (${money(utilidad)} de ganancia sobre ${money(ingresos)} vendidos).`,
          tone: margin >= 20 ? 'good' : 'warn',
        },
        {
          title: 'Capital inmovilizado',
          text: `${money(inventario)} invertidos en inventario activo (${existencias.length} referencias).`,
          tone: 'info',
        },
        {
          title: lowMin.length > 0 ? 'Reposición requerida' : 'Niveles de stock en orden',
          text:
            lowMin.length > 0
              ? `${lowMin.length} producto(s) se encuentran en o por debajo de su stock mínimo configurado.`
              : 'Todas las referencias activas superan el stock mínimo definido.',
          tone: lowMin.length > 0 ? 'warn' : 'good',
        },
      ]

      return { kind: 'finanzas' as const, financeBars, invBars, inventario, insights }
    }

    return null
  }, [report, reportType])

  if (loading || !analytics) return null

  return (
    <div className="report-analytics">
      <div className="report-analytics-grid">
        {analytics.kind === 'ventas' && (
          <>
            <HorizontalBarsCard
              title="Ingresos por cliente (Top 6)"
              subtitle="Identifica clientes clave y concentración de facturación"
              items={analytics.clientBars}
              totalReference={analytics.ingresos}
            />
            <DonutChart
              title="Distribución por método de pago"
              subtitle="Participación de canales de recaudo"
              slices={analytics.methodSlices}
              centerLabel="Ventas"
              centerValue={String(analytics.cantidad)}
            />
          </>
        )}

        {analytics.kind === 'compras' && (
          <>
            <HorizontalBarsCard
              title="Inversión en compras por proveedor"
              subtitle="Evalúa concentración de gasto para negociar mejores precios"
              items={analytics.providerBars}
              totalReference={analytics.totalCompras}
            />
            <DonutChart
              title="Estado de órdenes de compra"
              subtitle="Cumplimiento de recepción en bodega"
              slices={analytics.statusSlices}
              centerLabel="Órdenes"
              centerValue={String(analytics.cantidad)}
              formatAsMoney={false}
            />
          </>
        )}

        {analytics.kind === 'top' && (
          <>
            <VerticalComparisonChart
              title="Ingresos vs. Utilidad Bruta (Top productos)"
              subtitle="Compara facturación contra ganancia real para priorizar inventario"
              items={analytics.comparisonBars}
              primaryName="Ingresos"
              secondaryName="Utilidad bruta"
            />
            <HorizontalBarsCard
              title="Margen de rentabilidad y alerta de stock"
              subtitle="Porcentaje de utilidad bruta por producto destacado"
              items={analytics.marginBars}
              totalReference={0}
              valueFormat="percent"
            />
          </>
        )}

        {analytics.kind === 'finanzas' && (
          <>
            <VerticalComparisonChart
              title="Estructura financiera comparativa"
              subtitle="Balance entre inversión en compras, ventas, costo, utilidad e inventario"
              items={analytics.financeBars}
              primaryName="Monto"
              multiColorSingleSeries
            />
            <HorizontalBarsCard
              title="Capital inmovilizado en inventario (Top 5)"
              subtitle="Productos con mayor valor acumulado al costo en bodega"
              items={analytics.invBars}
              totalReference={analytics.inventario}
            />
          </>
        )}
      </div>

      {analytics.insights.length > 0 && (
        <section className="decision-box">
          <div className="decision-head">
            <span className="decision-badge">✦ TOMA DE DECISIONES</span>
            <strong>Conclusiones automáticas del reporte</strong>
          </div>
          <div className="decision-grid">
            {analytics.insights.map(item => (
              <div className={`decision-item tone-${item.tone}`} key={item.title}>
                <small>{item.title}</small>
                <p>{item.text}</p>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
