import { useMemo, useState } from 'react'
import { apiDownload, dateTime, money, pretty } from '../../lib/api'
import type { User } from '../../lib/api'
import ReportChart from './ReportChart'
import type { Row } from './types'

type Props = {
  report: unknown
  reportType: string
  setReportType: (v: string) => void
  loading: boolean
  role: User['rol']
  token?: string | null
  onUnauthorized?: () => void
}

type KpiCard = {
  label: string
  value: string
  note: string
}

const REPORT_LABELS: Record<string, string> = {
  ventas: 'Ventas',
  compras: 'Compras',
  top: 'Productos más vendidos',
  finanzas: 'Resumen financiero',
}

function formatCell(key: string, value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  if (key.includes('fecha')) return dateTime(value)
  if (
    key.includes('total') ||
    key.includes('subtotal') ||
    key.includes('impuesto') ||
    key.includes('descuento') ||
    key.includes('ingreso') ||
    key.includes('utilidad') ||
    key.includes('costo') ||
    key.includes('precio') ||
    key.includes('valor_inventario')
  ) {
    return money(value)
  }
  return pretty(value)
}

export default function ReportsPage({
  report,
  reportType,
  setReportType,
  loading,
  role,
  token,
  onUnauthorized,
}: Props) {
  const [exporting, setExporting] = useState<'excel' | 'pdf' | null>(null)
  const [feedback, setFeedback] = useState<{ kind: 'success' | 'error'; text: string } | null>(null)

  const availableReports =
    role === 'administrador'
      ? [
          ['ventas', 'Ventas'],
          ['compras', 'Compras'],
          ['top', 'Productos más vendidos'],
          ['finanzas', 'Resumen financiero'],
        ]
      : role === 'vendedor'
        ? [
            ['ventas', 'Ventas'],
            ['top', 'Productos más vendidos'],
          ]
        : [['compras', 'Compras']]

  const data = report as Row | Row[] | null
  const rows = useMemo<Row[]>(
    () =>
      Array.isArray(data)
        ? data
        : data && typeof data === 'object'
          ? ((Object.values(data).find(Array.isArray) as Row[] | undefined) ?? [])
          : [],
    [data],
  )

  const kpis = useMemo<KpiCard[]>(() => {
    if (!data) return []

    if (reportType === 'ventas' && !Array.isArray(data)) {
      const ingresos = Number(data.ingresos_totales ?? 0)
      const cantidad = Number(data.cantidad_ventas ?? rows.length)
      const descuentos = Number(data.descuentos_totales ?? 0)
      const ticket = cantidad > 0 ? ingresos / cantidad : 0
      return [
        { label: 'Ingresos totales', value: money(ingresos), note: 'Ventas no anuladas' },
        { label: 'Ventas registradas', value: String(cantidad), note: 'Operaciones activas' },
        { label: 'Ticket promedio', value: money(ticket), note: 'Valor medio por venta' },
        { label: 'Descuentos totales', value: money(descuentos), note: 'Acumulado en periodo' },
      ]
    }

    if (reportType === 'compras' && !Array.isArray(data)) {
      const total = Number(data.valor_total_compras ?? 0)
      const cantidad = Number(data.cantidad_compras ?? rows.length)
      const promedio = cantidad > 0 ? total / cantidad : 0
      const pendientes = rows.filter(r => r.estado === 'pendiente').length
      return [
        { label: 'Inversión en compras', value: money(total), note: 'Órdenes activas' },
        { label: 'Órdenes registradas', value: String(cantidad), note: `${cantidad - pendientes} recibidas` },
        { label: 'Compra promedio', value: money(promedio), note: 'Valor medio por orden' },
        { label: 'Pendientes por recibir', value: String(pendientes), note: 'Seguimiento bodega' },
      ]
    }

    if (reportType === 'top' && Array.isArray(data)) {
      const unidades = rows.reduce((s, r) => s + Number(r.unidades_vendidas ?? 0), 0)
      const ingresos = rows.reduce((s, r) => s + Number(r.ingresos_generados ?? 0), 0)
      const utilidad = rows.reduce((s, r) => s + Number(r.utilidad_bruta ?? 0), 0)
      const margen = ingresos > 0 ? (utilidad / ingresos) * 100 : 0
      return [
        { label: 'Unidades vendidas', value: String(unidades), note: `Top ${rows.length} productos` },
        { label: 'Ingresos generados', value: money(ingresos), note: 'Facturación acumulada' },
        { label: 'Utilidad bruta', value: money(utilidad), note: 'Ganancia neta de costo' },
        { label: 'Margen promedio', value: `${margen.toFixed(1)}%`, note: 'Rentabilidad del top' },
      ]
    }

    if (reportType === 'finanzas' && !Array.isArray(data)) {
      const ingresos = Number(data.ingresos_por_ventas ?? 0)
      const utilidad = Number(data.utilidad_bruta ?? 0)
      const compras = Number(data.valor_total_compras ?? 0)
      const inventario = Number(data.valor_inventario_actual_al_costo ?? 0)
      const margen = ingresos > 0 ? (utilidad / ingresos) * 100 : 0
      return [
        { label: 'Ingresos por ventas', value: money(ingresos), note: `Costo: ${money(data.costo_productos_vendidos)}` },
        { label: 'Utilidad bruta', value: money(utilidad), note: `Margen global: ${margen.toFixed(1)}%` },
        { label: 'Total compras', value: money(compras), note: 'Inversión en abastecimiento' },
        { label: 'Inventario al costo', value: money(inventario), note: `${rows.length} productos activos` },
      ]
    }

    return []
  }, [data, reportType, rows])

  async function handleExport(format: 'excel' | 'pdf') {
    const authToken = token ?? localStorage.getItem('techstore_token')
    if (!authToken) {
      setFeedback({ kind: 'error', text: 'Sesión no disponible. Inicia sesión nuevamente.' })
      return
    }
    setExporting(format)
    setFeedback(null)
    try {
      const ext = format === 'excel' ? 'xlsx' : 'pdf'
      const fallback = `TechStore_Reporte_${reportType}.${ext}`
      const downloadedName = await apiDownload(
        `/reportes/exportar/${format}`,
        { token: authToken, query: { tipo: reportType } },
        fallback,
      )
      setFeedback({
        kind: 'success',
        text: `Archivo ${downloadedName} descargado correctamente.`,
      })
    } catch (e) {
      if (e && typeof e === 'object' && 'status' in e && (e as { status?: number }).status === 401) {
        onUnauthorized?.()
        return
      }
      setFeedback({
        kind: 'error',
        text: e instanceof Error ? e.message : 'No fue posible generar el archivo.',
      })
    } finally {
      setExporting(null)
    }
  }

  return (
    <div className="resource-page">
      <div className="page-heading">
        <div>
          <div className="eyebrow">ANÁLISIS DEL NEGOCIO</div>
          <h1>Reportes</h1>
          <p className="muted">
            Indicadores, gráficos y exportación ejecutiva para tomar mejores decisiones.
          </p>
        </div>

        <div className="report-controls">
          <label className="report-select">
            <span>Reporte</span>
            <select
              value={reportType}
              onChange={e => {
                setFeedback(null)
                setReportType(e.target.value)
              }}
            >
              {availableReports.map(([value, label]) => (
                <option value={value} key={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>

          <div className="export-actions">
            <button
              type="button"
              className="button export-btn excel"
              disabled={loading || exporting !== null}
              onClick={() => void handleExport('excel')}
              title="Descargar libro Excel con gráfico y tabla formateada"
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                <polyline points="14 2 14 8 20 8" />
                <path d="M8 13l4 5m0-5l-4 5" />
              </svg>
              {exporting === 'excel' ? 'Generando…' : 'Excel (.xlsx)'}
            </button>

            <button
              type="button"
              className="button export-btn pdf"
              disabled={loading || exporting !== null}
              onClick={() => void handleExport('pdf')}
              title="Descargar reporte ejecutivo en PDF con gráfico y análisis"
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                <polyline points="14 2 14 8 20 8" />
                <line x1="12" y1="18" x2="12" y2="12" />
                <polyline points="9 15 12 18 15 15" />
              </svg>
              {exporting === 'pdf' ? 'Generando…' : 'PDF (.pdf)'}
            </button>
          </div>
        </div>
      </div>

      {feedback && (
        <div className={`alert ${feedback.kind}`}>
          <span>{feedback.kind === 'success' ? '✓' : '!'}</span>
          {feedback.text}
          <button type="button" onClick={() => setFeedback(null)}>
            ×
          </button>
        </div>
      )}

      {kpis.length > 0 && (
        <div className="report-metrics">
          {kpis.map((kpi, idx) => (
            <div className={`report-metric kpi-accent-${idx % 4}`} key={kpi.label}>
              <small>{kpi.label}</small>
              <strong>{kpi.value}</strong>
              <span className="report-metric-note">{kpi.note}</span>
            </div>
          ))}
        </div>
      )}

      <ReportChart report={report} reportType={reportType} loading={loading} />

      <section className="panel table-panel">
        <div className="table-toolbar">
          <div>
            <strong>Detalle</strong>{' '}
            <span className="muted">
              · {REPORT_LABELS[reportType] ?? `reporte de ${reportType}`} ({rows.length} registros)
            </span>
          </div>
          <span className="status-chip">Actualizado al consultar</span>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                {rows[0] ? (
                  Object.keys(rows[0])
                    .slice(0, 8)
                    .map(key => <th key={key}>{key.replaceAll('_', ' ')}</th>)
                ) : (
                  <th>Información</th>
                )}
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td className="empty-state">
                    <span className="spinner" /> Cargando…
                  </td>
                </tr>
              ) : rows.length ? (
                rows.map((row, index) => (
                  <tr key={index}>
                    {Object.entries(row)
                      .slice(0, 8)
                      .map(([key, value]) => (
                        <td key={key}>
                          {key === 'estado' ? (
                            <span className="status-chip">{pretty(value)}</span>
                          ) : (
                            formatCell(key, value)
                          )}
                        </td>
                      ))}
                  </tr>
                ))
              ) : (
                <tr>
                  <td className="empty-state">No hay información disponible en este reporte.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <p className="report-note">
        Los datos y archivos exportados se generan directamente en el backend respetando los permisos de tu rol.
      </p>
    </div>
  )
}
