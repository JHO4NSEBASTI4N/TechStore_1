import { useMemo, useState } from 'react'
import { dateTime, money, pretty } from '../../lib/api'
import type { ResourcePageProps } from './types'

type Detalle = {
  id_detalle_compra?: number
  id_detalle_venta?: number
  producto_sku?: string
  producto_nombre?: string
  cantidad?: number
  precio_unitario?: string | number
  costo_unitario?: string | number
  descuento?: string | number
  subtotal?: string | number
}

/** Devuelve los productos (líneas) de una compra o venta. */
function detallesDe(row: Record<string, unknown>): Detalle[] {
  const detalles = row.detalles
  return Array.isArray(detalles) ? (detalles as Detalle[]) : []
}

/** Suma la cantidad de unidades de todas las líneas. */
function unidadesDe(detalles: Detalle[]): number {
  return detalles.reduce((total, linea) => total + Number(linea.cantidad ?? 0), 0)
}

export default function ResourcePage({ resource, rows, loading, search, setSearch, onCreate, onEdit, canCreate, canEdit, user, onDeactivate, onRowAction, onRefresh }: ResourcePageProps) {
  const [verDetalle, setVerDetalle] = useState<Record<string, unknown> | null>(null)
  // El buscador también mira dentro de las líneas del documento (nombre y SKU de cada producto).
  const displayRows = useMemo(() => {
    const term = search.trim().toLowerCase()
    if (!term) return rows
    return rows.filter(row => {
      const texto = Object.entries(row)
        .flatMap(([clave, valor]) => clave === 'detalles' && Array.isArray(valor)
          ? valor.map(linea => Object.values(linea as Record<string, unknown>).map(c => String(c ?? '')).join(' '))
          : [String(valor ?? '')])
        .join(' ')
        .toLowerCase()
      return texto.includes(term)
    })
  }, [rows, search])
  const canDeactivate = Boolean(resource.deactivate && user.rol === 'administrador')
  const canReceive = Boolean(resource.rowActions?.includes('recibir') && ['administrador', 'bodeguero'].includes(user.rol))
  const canCancel = Boolean(resource.rowActions?.includes('anular') && user.rol === 'administrador')
  const esTransaccion = resource.transaction === 'venta' || resource.transaction === 'compra'
  const hasActions = canEdit || canDeactivate || canReceive || canCancel || esTransaccion
  const columnas = resource.columns.length + (hasActions ? 1 : 0)

  return <div className="resource-page">
    <div className="page-heading"><div><div className="eyebrow">GESTIÓN TECHSTORE</div><h1>{resource.title}</h1><p className="muted">Consulta y administra los registros de {resource.title.toLowerCase()}.</p></div><div className="heading-actions"><button className="button secondary" onClick={onRefresh} title="Actualizar">↻ <span className="desktop-only">Actualizar</span></button>{canCreate && <button className="button primary" onClick={onCreate}><span>＋</span> {resource.transaction ? resource.transaction === 'venta' ? 'Nueva venta' : resource.transaction === 'compra' ? 'Nueva compra' : 'Registrar ajuste' : 'Nuevo registro'}</button>}</div></div>
    <section className="panel table-panel">
      <div className="table-toolbar"><div><strong>{displayRows.length}</strong> registros <span className="muted">· {resource.title}</span></div><label className="search-box"><span>⌕</span><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Buscar en la tabla…" /></label></div>
      <div className="table-wrap">
        <table>
          <thead><tr>{resource.columns.map(col => <th key={col.key}>{col.label}</th>)}{hasActions && <th className="actions-head">Acciones</th>}</tr></thead>
          <tbody>
            {loading ? <tr><td colSpan={columnas} className="empty-state"><span className="spinner"/> Cargando información…</td></tr>
              : displayRows.length ? displayRows.map((row, index) => <tr key={String(row[resource.id] ?? index)}>
                {resource.columns.map(col => {
                  if (resource.title === 'Productos' && col.key === 'nombre') {
                    return <td key={col.key}><span className="product-name-cell"><span className="device-icon">{deviceGlyph(String(row.nombre ?? ''))}</span><span><strong>{pretty(row.nombre)}</strong><small>{pretty(row.sku)}</small></span></span></td>
                  }
                  if (col.format === 'items') {
                    return <td key={col.key}>{renderItems(row)}</td>
                  }
                  return <td key={col.key}>{renderCell(row[col.key], col.format)}</td>
                })}
                {hasActions && <td className="row-actions">
                  {esTransaccion && <button className="row-action edit" onClick={() => setVerDetalle(row)} title="Ver los productos de este documento">Ver productos</button>}
                  {canEdit && <button className="row-action edit" onClick={() => onEdit(row)} title="Editar registro">Editar</button>}
                  {canReceive && row.estado === 'pendiente' && <button className="row-action edit" onClick={() => onRowAction(row, 'recibir')}>Recibir</button>}
                  {canCancel && row.estado !== 'anulada' && <button className="row-action" onClick={() => onRowAction(row, 'anular')}>Anular</button>}
                  {canDeactivate && <button className="row-action" onClick={() => onDeactivate(row)} title="Desactivar registro">Desactivar</button>}
                </td>}
              </tr>) : <tr><td colSpan={columnas} className="empty-state"><span className="empty-icon">⌕</span><strong>No hay registros para mostrar</strong><small>Prueba actualizar o cambia el término de búsqueda.</small></td></tr>}
          </tbody>
        </table>
      </div>
      <div className="table-foot"><span>Mostrando {displayRows.length} de {rows.length} registros</span><span>Fuente: API TechStore</span></div>
    </section>

    {verDetalle && <DetalleDocumento row={verDetalle} resource={resource} onClose={() => setVerDetalle(null)} />}
  </div>
}

/** Columnas "Productos": resumen compacto de las líneas del documento. */
function renderItems(row: Record<string, unknown>) {
  const detalles = detallesDe(row)
  if (!detalles.length) return <span className="muted-cell">Sin productos</span>
  const primera = detalles[0]
  const restantes = detalles.length - 1
  return <span className="items-cell">
    <strong>{String(primera.producto_nombre ?? '—')}</strong>
    <small>
      {restantes > 0 ? `+ ${restantes} producto${restantes === 1 ? '' : 's'} más · ` : ''}
      {unidadesDe(detalles)} unidade{unidadesDe(detalles) === 1 ? '' : 's'}
    </small>
  </span>
}

/** Modal con el detalle completo: cabecera del documento y sus productos. */
function DetalleDocumento({ row, resource, onClose }: { row: Record<string, unknown>; resource: ResourcePageProps['resource']; onClose: () => void }) {
  const detalles = detallesDe(row)
  const esVenta = resource.transaction === 'venta'
  const totalUnidades = unidadesDe(detalles)
  const subtotal = Number(row.subtotal ?? 0)
  const impuesto = Number(row.impuesto ?? 0)
  const descuento = Number(row.descuento_total ?? 0)
  const total = Number(row.total ?? 0)

  return <div className="modal-backdrop" onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}><section className="modal-card documento-detalle">
    <div className="modal-head">
      <div>
        <div className="eyebrow">DETALLE DE {esVenta ? 'LA VENTA' : 'LA COMPRA'}</div>
        <h2>{String(row.numero_factura ?? '—')}</h2>
      </div>
      <button className="icon-button" onClick={onClose}>×</button>
    </div>

    <dl className="detail-grid">
      <div><dt>{esVenta ? 'Cliente' : 'Proveedor'}</dt><dd>{String((esVenta ? row.cliente_nombre : row.proveedor_nombre) ?? '—')}</dd></div>
      <div><dt>Fecha</dt><dd>{dateTime(esVenta ? row.fecha_venta : row.fecha_compra)}</dd></div>
      <div><dt>Registrado por</dt><dd>{String(row.usuario_nombre ?? '—')}</dd></div>
      <div><dt>Estado</dt><dd><span className={`status-tag ${String(row.estado ?? '').toLowerCase()}`}>{pretty(row.estado)}</span></dd></div>
      {esVenta ? <div><dt>Método de pago</dt><dd className="capitalize">{pretty(row.metodo_pago)}</dd></div> : null}
    </dl>

    <div className="documento-productos">
      <div className="documento-productos-head">
        <strong>Productos {esVenta ? 'vendidos' : 'comprados'}</strong>
        <span>{detalles.length} {detalles.length === 1 ? 'producto' : 'productos'} · {totalUnidades} {totalUnidades === 1 ? 'unidad' : 'unidades'}</span>
      </div>
      <div className="table-wrap">
        <table className="documento-tabla">
          <thead><tr><th>Producto</th><th className="center">Cantidad</th><th className="right">Precio unit.</th>{esVenta ? null : <th className="right">Costo unit.</th>}<th className="right">Subtotal</th></tr></thead>
          <tbody>
            {detalles.length ? detalles.map((linea, i) => <tr key={String(linea.id_detalle_compra ?? linea.id_detalle_venta ?? i)}>
              <td><span className="movement-product"><span className="movement-glyph neutral">◫</span><span><strong>{String(linea.producto_nombre ?? '—')}</strong><small>{String(linea.producto_sku ?? '')}</small></span></span></td>
              <td className="center"><span className="cantidad-chip">{Number(linea.cantidad ?? 0)}</span></td>
              <td className="right">{money(linea.precio_unitario)}</td>
              {esVenta ? null : <td className="right muted-cell">{money(linea.costo_unitario)}</td>}
              <td className="right"><strong>{money(linea.subtotal)}</strong></td>
            </tr>) : <tr><td colSpan={esVenta ? 4 : 5} className="empty-state"><strong>Este documento no tiene productos registrados</strong></td></tr>}
          </tbody>
        </table>
      </div>
    </div>

    <dl className="documento-totales">
      <div><dt>Subtotal</dt><dd>{money(subtotal)}</dd></div>
      {descuento > 0 && <div><dt>Descuento</dt><dd>− {money(descuento)}</dd></div>}
      {impuesto > 0 && <div><dt>Impuesto</dt><dd>{money(impuesto)}</dd></div>}
      <div className="documento-total"><dt>Total</dt><dd>{money(total)}</dd></div>
    </dl>

    {row.observaciones ? <p className="movement-explain">{String(row.observaciones)}</p> : null}

    <div className="modal-actions"><button className="button primary" onClick={onClose}>Cerrar</button></div>
  </section></div>
}

function deviceGlyph(name: string) {
  const text = name.toLowerCase()
  if (text.includes('teclado')) return '⌨'
  if (text.includes('mouse') || text.includes('ratón')) return '⌖'
  if (text.includes('monitor') || text.includes('pantalla')) return '▣'
  if (text.includes('audífono') || text.includes('headphone') || text.includes('auricular')) return '◉'
  if (text.includes('celular') || text.includes('teléfono')) return '▯'
  if (text.includes('laptop') || text.includes('portátil')) return '▱'
  return '✦'
}
function renderCell(value: unknown, format?: string) {
  if (format === 'money') return <strong className="money-cell">{money(value)}</strong>
  if (format === 'date') return <span className="date-cell">{dateTime(value)}</span>
  if (format === 'status') return <span className={`status-tag ${String(value).toLowerCase()}`}>{pretty(value)}</span>
  return <span>{pretty(value)}</span>
}
