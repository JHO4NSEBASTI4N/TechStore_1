import { useMemo, useState } from 'react'

import type { Row } from './types'

type Movimiento = Row & {
  id_movimiento: number
  fecha_movimiento?: string
  producto_sku?: string
  producto_nombre?: string
  tipo_movimiento?: string
  tipo_legible?: string
  direccion_stock?: 'entrada' | 'salida'
  diferencia?: number
  cantidad?: number
  stock_anterior?: number
  stock_nuevo?: number
  motivo?: string | null
  usuario_nombre?: string | null
  compra_factura?: string | null
  venta_factura?: string | null
}

type Resumen = {
  total_movimientos?: number
  entradas?: number
  salidas?: number
  unidades_ingresadas?: number
  unidades_egresadas?: number
  productos_con_movimiento?: number
  ultimo_movimiento?: string | null
}

type Props = {
  movimientos: Movimiento[]
  resumen: Resumen | null
  loading: boolean
  filtros: { tipo: string; dias: string; producto: string }
  setFiltros: (f: { tipo: string; dias: string; producto: string }) => void
  productos: Row[]
  onRegistrarAjuste: () => void
  onRefresh: () => void
  canAdjust: boolean
}

const TIPOS = [
  { value: '', label: 'Todos los movimientos', icon: '◉' },
  { value: 'entrada_compra', label: 'Compras recibidas', icon: '↙' },
  { value: 'salida_venta', label: 'Ventas', icon: '↗' },
  { value: 'ajuste_positivo', label: 'Entradas manuales', icon: '＋' },
  { value: 'ajuste_negativo', label: 'Salidas manuales', icon: '－' },
  { value: 'devolucion', label: 'Devoluciones', icon: '↩' },
]

const ICONO_TIPO: Record<string, string> = {
  entrada_compra: '↙',
  salida_venta: '↗',
  ajuste_positivo: '＋',
  ajuste_negativo: '－',
  devolucion: '↩',
}

function fecha(value?: string) {
  if (!value) return '—'
  return new Date(value).toLocaleString('es-CO', { dateStyle: 'medium', timeStyle: 'short' })
}

function explicacion(m: Movimiento) {
  const anterior = Number(m.stock_anterior ?? 0)
  const nuevo = Number(m.stock_nuevo ?? 0)
  const diferencia = Math.abs(Number(m.diferencia ?? nuevo - anterior))
  const tipo = m.tipo_movimiento ?? ''
  const producto = m.producto_nombre ?? 'el producto'
  if (tipo === 'entrada_compra') return `Llegaron ${diferencia} unidades de ${producto} en una compra recibida. El stock subió de ${anterior} a ${nuevo}.${m.compra_factura ? ` Factura ${m.compra_factura}.` : ''}`
  if (tipo === 'salida_venta') return `Se vendieron ${diferencia} unidades de ${producto}. El stock bajó de ${anterior} a ${nuevo}.${m.venta_factura ? ` Factura ${m.venta_factura}.` : ''}`
  if (tipo === 'ajuste_positivo') return `Ajuste manual: se agregaron ${diferencia} unidades de ${producto}. El stock pasó de ${anterior} a ${nuevo}.`
  if (tipo === 'ajuste_negativo') return `Ajuste manual: se retiraron ${diferencia} unidades de ${producto}. El stock pasó de ${anterior} a ${nuevo}.`
  if (tipo === 'devolucion') return `Devolución: regresaron ${diferencia} unidades de ${producto}. El stock pasó de ${anterior} a ${nuevo}.`
  return `El stock de ${producto} pasó de ${anterior} a ${nuevo}.`
}

export default function InventarioPage({ movimientos, resumen, loading, filtros, setFiltros, productos, onRegistrarAjuste, onRefresh, canAdjust }: Props) {
  const [verDetalle, setVerDetalle] = useState<Row | null>(null)
  const [busqueda, setBusqueda] = useState('')

  const visibles = useMemo(() => {
    const termino = busqueda.trim().toLowerCase()
    if (!termino) return movimientos
    return movimientos.filter(m => [m.producto_nombre, m.producto_sku, m.motivo, m.usuario_nombre, m.tipo_legible].some(valor => String(valor ?? '').toLowerCase().includes(termino)))
  }, [movimientos, busqueda])

  return <div className="inventory-page">
    <div className="page-heading">
      <div>
        <div className="eyebrow">CONTROL DE EXISTENCIAS</div>
        <h1>Historial de inventario</h1>
        <p className="muted">Cada compra, venta o ajuste queda registrado aquí. Es la única fuente de las existencias.</p>
      </div>
      <div className="heading-actions">
        <button className="button secondary" onClick={onRefresh} title="Actualizar">↻ <span className="desktop-only">Actualizar</span></button>
        {canAdjust && <button className="button primary" onClick={onRegistrarAjuste}><span>＋</span> Registrar ajuste</button>}
      </div>
    </div>

    <section className="inventory-metrics">
      <div className="inventory-metric"><span className="inventory-icon in">↙</span><div><small>Movimientos registrados</small><strong>{resumen?.total_movimientos ?? 0}</strong><em>{resumen?.entradas ?? 0} entradas · {resumen?.salidas ?? 0} salidas</em></div></div>
      <div className="inventory-metric"><span className="inventory-icon in">＋</span><div><small>Unidades ingresadas</small><strong>{resumen?.unidades_ingresadas ?? 0}</strong><em>compras, devoluciones y entradas manuales</em></div></div>
      <div className="inventory-metric"><span className="inventory-icon out">↗</span><div><small>Unidades egresadas</small><strong>{resumen?.unidades_egresadas ?? 0}</strong><em>ventas y salidas manuales</em></div></div>
      <div className="inventory-metric"><span className="inventory-icon neutral">◫</span><div><small>Productos con movimiento</small><strong>{resumen?.productos_con_movimiento ?? 0}</strong><em>{resumen?.ultimo_movimiento ? `último: ${fecha(resumen.ultimo_movimiento as string)}` : 'sin movimientos aún'}</em></div></div>
    </section>

    <section className="panel inventory-panel">
      <div className="inventory-toolbar">
        <div className="filter-group">
          <label className="filter-chip">Tipo
            <select value={filtros.tipo} onChange={e => setFiltros({ ...filtros, tipo: e.target.value })}>
              {TIPOS.map(tipo => <option value={tipo.value} key={tipo.value}>{tipo.label}</option>)}
            </select>
          </label>
          <label className="filter-chip">Periodo
            <select value={filtros.dias} onChange={e => setFiltros({ ...filtros, dias: e.target.value })}>
              <option value="">Todo el historial</option>
              <option value="1">Hoy</option>
              <option value="7">Últimos 7 días</option>
              <option value="30">Últimos 30 días</option>
            </select>
          </label>
          <label className="filter-chip">Producto
            <select value={filtros.producto} onChange={e => setFiltros({ ...filtros, producto: e.target.value })}>
              <option value="">Todos los productos</option>
              {productos.map(p => <option key={String(p.id_producto)} value={String(p.id_producto)}>{String(p.sku)} · {String(p.nombre)}</option>)}
            </select>
          </label>
        </div>
        <label className="search-box"><span>⌕</span><input value={busqueda} onChange={e => setBusqueda(e.target.value)} placeholder="Buscar en el historial…" /></label>
      </div>

      <div className="table-wrap">
        <table className="movement-table">
          <thead><tr><th>Fecha</th><th>Producto</th><th>Qué pasó</th><th>Cambio</th><th className="center">Stock</th><th>Responsable</th><th></th></tr></thead>
          <tbody>
            {loading ? <tr><td colSpan={7} className="empty-state"><span className="spinner"/> Cargando historial…</td></tr>
              : visibles.length ? visibles.map(m => {
                const tipo = String(m.tipo_movimiento ?? '')
                const entrada = m.direccion_stock ? m.direccion_stock === 'entrada' : Number(m.stock_nuevo ?? 0) >= Number(m.stock_anterior ?? 0)
                const diferencia = Number(m.diferencia ?? Number(m.stock_nuevo ?? 0) - Number(m.stock_anterior ?? 0))
                return <tr key={String(m.id_movimiento)}>
                  <td className="date-cell">{fecha(m.fecha_movimiento)}</td>
                  <td><span className="movement-product"><span className={`movement-glyph ${entrada ? 'entrada' : 'salida'}`}>{ICONO_TIPO[tipo] ?? '◉'}</span><span><strong>{String(m.producto_nombre ?? '—')}</strong><small>{String(m.producto_sku ?? '')}</small></span></span></td>
                  <td><span className={`movement-badge ${entrada ? 'entrada' : 'salida'}`}>{String(m.tipo_legible ?? m.tipo_movimiento ?? '—')}</span>{m.motivo ? <small className="movement-reason">{String(m.motivo)}</small> : null}</td>
                  <td className={`movement-delta ${entrada ? 'up' : 'down'}`}>{entrada ? '+' : '−'}{Math.abs(diferencia)}</td>
                  <td className="center movement-flow"><span className="stock-before">{Number(m.stock_anterior ?? 0)}</span><span className="flow-arrow">→</span><span className="stock-after">{Number(m.stock_nuevo ?? 0)}</span></td>
                  <td className="muted-cell">{String(m.usuario_nombre ?? '—')}</td>
                  <td><button className="row-action edit" onClick={() => setVerDetalle(m)}>Ver detalle</button></td>
                </tr>
              }) : <tr><td colSpan={7} className="empty-state"><span className="empty-icon">◉</span><strong>No hay movimientos con estos filtros</strong><small>Registra una compra, una venta o un ajuste para ver el historial.</small></td></tr>}
          </tbody>
        </table>
      </div>
      <div className="table-foot"><span>{visibles.length} movimientos visibles</span><span>El stock solo cambia con movimientos registrados aquí</span></div>
    </section>

    {verDetalle && <div className="modal-backdrop" onMouseDown={e => { if (e.target === e.currentTarget) setVerDetalle(null) }}><section className="modal-card movement-detail">
      <div className="modal-head"><div><div className="eyebrow">DETALLE DEL MOVIMIENTO</div><h2>{String(verDetalle.tipo_legible ?? verDetalle.tipo_movimiento ?? 'Movimiento')}</h2></div><button className="icon-button" onClick={() => setVerDetalle(null)}>×</button></div>
      <p className="movement-explain">{explicacion(verDetalle as Movimiento)}</p>
      <dl className="detail-grid">
        <div><dt>Producto</dt><dd>{String(verDetalle.producto_nombre ?? '—')}</dd></div>
        <div><dt>Código</dt><dd>{String(verDetalle.producto_sku ?? '—')}</dd></div>
        <div><dt>Fecha</dt><dd>{fecha(verDetalle.fecha_movimiento as string)}</dd></div>
        <div><dt>Responsable</dt><dd>{String(verDetalle.usuario_nombre ?? '—')}</dd></div>
        <div><dt>Stock antes</dt><dd>{Number(verDetalle.stock_anterior ?? 0)}</dd></div>
        <div><dt>Stock después</dt><dd>{Number(verDetalle.stock_nuevo ?? 0)}</dd></div>
        {verDetalle.compra_factura ? <div><dt>Compra</dt><dd>{String(verDetalle.compra_factura)}</dd></div> : null}
        {verDetalle.venta_factura ? <div><dt>Venta</dt><dd>{String(verDetalle.venta_factura)}</dd></div> : null}
        <div className="wide"><dt>Motivo u observación</dt><dd>{String(verDetalle.motivo ?? 'Sin observación')}</dd></div>
      </dl>
      <div className="modal-actions"><button className="button primary" onClick={() => setVerDetalle(null)}>Entendido</button></div>
    </section></div>}
  </div>
}
