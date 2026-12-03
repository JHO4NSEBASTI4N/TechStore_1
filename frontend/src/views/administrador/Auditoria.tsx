import { useEffect, useMemo, useState } from 'react'
import { api, dateTime, money, pretty } from '../../lib/api'
import type { ResourcePageProps, Row } from '../shared/types'

/** Formatos abreviados de una fecha para el submenú de rangos. */
const DIAS = [1, 7, 30, 90]

const ACCIONES: { clave: string; etiqueta: string; glifo: string; clase: string }[] = [
  { clave: 'INSERT', etiqueta: 'Creación', glifo: '＋', clase: 'insert' },
  { clave: 'UPDATE', etiqueta: 'Actualización', glifo: '✎', clase: 'update' },
  { clave: 'DELETE', etiqueta: 'Eliminación', glifo: '－', clase: 'delete' },
  { clave: 'LOGIN', etiqueta: 'Ingreso', glifo: '→', clase: 'login' },
  { clave: 'LOGOUT', etiqueta: 'Salida', glifo: '←', clase: 'logout' },
]

const MODULOS: Record<string, string> = {
  productos: 'Productos',
  ventas: 'Ventas',
  compras: 'Compras',
  inventario: 'Inventario',
  autenticacion: 'Acceso al sistema',
  usuarios: 'Usuarios',
  clientes: 'Clientes',
  proveedores: 'Proveedores',
  categorias: 'Categorías',
  reportes: 'Reportes',
}

/** Nombre legible de la tabla afectada. */
const TABLAS: Record<string, string> = {
  productos: 'Productos',
  ventas: 'Ventas',
  compras: 'Compras',
  usuarios: 'Usuarios',
  movimientos_inventario: 'Movimientos de inventario',
  detalle_venta: 'Líneas de venta',
  detalle_compra: 'Líneas de compra',
  clientes: 'Clientes',
  proveedores: 'Proveedores',
  categorias: 'Categorías',
}

/** Etiquetas en español de los campos que aparecen dentro de `datos_anteriores` y `datos_nuevos`. */
const CAMPOS: Record<string, string> = {
  id_producto: 'ID del producto',
  id_venta: 'ID de la venta',
  id_compra: 'ID de la compra',
  id_usuario: 'ID del usuario',
  id_cliente: 'ID del cliente',
  id_proveedor: 'ID del proveedor',
  id_categoria: 'ID de la categoría',
  sku: 'SKU',
  nombre: 'Nombre',
  marca: 'Marca',
  descripcion: 'Descripción',
  precio_compra: 'Precio de compra',
  precio_venta: 'Precio de venta',
  porcentaje_ganancia: 'Porcentaje de ganancia',
  stock_actual: 'Stock actual',
  stock_minimo: 'Stock mínimo',
  stock_nuevo: 'Stock nuevo',
  estado: 'Estado',
  email: 'Correo',
  rol: 'Rol',
  numero_factura: 'Número de factura',
  metodo_pago: 'Método de pago',
  subtotal: 'Subtotal',
  descuento_total: 'Descuento',
  impuesto: 'Impuesto',
  total: 'Total',
  items: 'Cantidad de productos',
  cantidad: 'Cantidad',
  tipo_movimiento: 'Tipo de movimiento',
  motivo: 'Motivo',
  fecha_venta: 'Fecha de la venta',
  fecha_compra: 'Fecha de la compra',
  fecha_evento: 'Fecha del evento',
  id_auditoria: 'ID del evento',
}

/** Campos que se muestran como moneda. */
const ES_DINERO = new Set(['precio_compra', 'precio_venta', 'subtotal', 'descuento_total', 'impuesto', 'total'])

type Detalle = Record<string, unknown>

const accionDe = (clave: string) => ACCIONES.find(a => a.clave === clave) ?? { clave, etiqueta: pretty(clave), glifo: '·', clase: 'neutral' }
const nombreModulo = (m?: unknown) => (m ? MODULOS[String(m)] ?? pretty(m) : '—')
const nombreTabla = (t?: unknown) => (t ? TABLAS[String(t)] ?? pretty(t) : '—')
/** En los eventos de acceso la tabla «usuarios» representa la sesión del usuario. */
const entidadEvento = (row: Row, accion: string) => (accion === 'LOGIN' || accion === 'LOGOUT' ? 'Sesión' : nombreTabla(row.tabla_afectada))
const etiquetaCampo = (campo: string) => CAMPOS[campo] ?? campo.replace(/_/g, ' ')

/** Convierte el JSON guardado en la bitácora (`datos_anteriores` / `datos_nuevos`) en un objeto. */
function leerJson(texto: unknown): Detalle | null {
  if (texto === null || texto === undefined || texto === '') return null
  if (typeof texto === 'object') return texto as Detalle
  try {
    const valor = JSON.parse(String(texto))
    return valor && typeof valor === 'object' && !Array.isArray(valor) ? (valor as Detalle) : null
  } catch {
    return null
  }
}

/** Valor de un campo listo para mostrar. */
function valorCampo(campo: string, valor: unknown): string {
  if (valor === null || valor === undefined || valor === '') return '—'
  if (ES_DINERO.has(campo)) return money(valor)
  return pretty(valor)
}

/** Algunos campos llegan dentro del propio objeto del evento. */
const datosDe = (row: Row, clave: string) => row[clave]

/**
 * Traduce el evento a una frase que se entienda sin abrir nada:
 * «Registró la venta FV-313177 por $ 650.000», «Eliminó el producto …», etc.
 */
function resumenEvento(row: Row): { titulo: string; detalle: string } {
  const accion = String(row.accion ?? '')
  const modulo = String(row.modulo ?? row.tabla_afectada ?? '')
  const anterior = leerJson(row.datos_anteriores ?? datosDe(row, 'datos_anteriores'))
  const nuevo = leerJson(row.datos_nuevos ?? datosDe(row, 'datos_nuevos'))
  const datos = nuevo ?? anterior ?? {}
  const nombre = (campo: string) => (datos[campo] ? String(datos[campo]) : '')

  if (accion === 'LOGIN' || accion === 'LOGOUT') {
    const verbo = accion === 'LOGIN' ? 'Ingresó' : 'Salió'
    const aporte = nombre('rol') ? ` como ${pretty(nombre('rol')).toLowerCase()}` : ''
    return {
      titulo: `${verbo} al sistema${aporte}`,
      detalle: nombre('email') ? `Sesión de ${nombre('email')}` : 'Evento de acceso',
    }
  }

  if (modulo === 'productos') {
    const producto = nombre('nombre') || `#${row.registro_id ?? '—'}`
    if (accion === 'DELETE') return { titulo: `Eliminó el producto «${producto}»`, detalle: nombre('sku') ? `SKU ${nombre('sku')}` : 'Producto retirado del catálogo' }
    if (accion === 'UPDATE') return { titulo: `Actualizó el producto «${producto}»`, detalle: nombre('sku') ? `SKU ${nombre('sku')}` : 'Cambios en el catálogo' }
    return { titulo: `Registró el producto «${producto}»`, detalle: nombre('sku') ? `SKU ${nombre('sku')} · stock inicial ${pretty(nombre('stock_actual') || 0)}` : 'Nuevo producto en el catálogo' }
  }

  if (modulo === 'ventas') {
    const factura = nombre('numero_factura') || `#${row.registro_id ?? '—'}`
    if (accion === 'UPDATE') return { titulo: `Actualizó la venta «${factura}»`, detalle: nombre('estado') ? `Estado: ${pretty(nombre('estado'))}` : 'Cambios en la venta' }
    return {
      titulo: `Registró la venta «${factura}»`,
      detalle: `${nombre('total') ? money(nombre('total')) : 'Sin total'}${nombre('items') ? ` · ${nombre('items')} producto(s)` : ''}`,
    }
  }

  if (modulo === 'compras') {
    const factura = nombre('numero_factura') || `#${row.registro_id ?? '—'}`
    if (accion === 'UPDATE') return { titulo: `Actualizó la compra «${factura}»`, detalle: nombre('estado') ? `Estado: ${pretty(nombre('estado'))}` : 'Cambios en la compra' }
    return {
      titulo: `Registró la compra «${factura}»`,
      detalle: `${nombre('total') ? money(nombre('total')) : 'Sin total'}${nombre('items') ? ` · ${nombre('items')} producto(s)` : ''}`,
    }
  }

  if (modulo === 'inventario') {
    const tipo = nombre('tipo_movimiento').toLowerCase()
    const cantidad = nombre('cantidad')
    const plural = cantidad === '1' ? 'unidad' : 'unidades'
    const titulo =
      tipo.includes('entrada') || tipo.includes('positivo') ? `Registró una entrada de ${cantidad || '—'} ${plural} al inventario`
      : tipo.includes('salida') || tipo.includes('negativo') ? `Registró una salida de ${cantidad || '—'} ${plural} del inventario`
      : `Registró un movimiento de ${cantidad || '—'} ${plural} en el inventario`
    const stockAnterior = anterior?.stock_actual !== undefined ? String(anterior.stock_actual) : ''
    const stockNuevo = nombre('stock_nuevo')
    return {
      titulo,
      detalle: stockAnterior || stockNuevo
        ? `Stock ${stockAnterior || '?'} → ${stockNuevo || '?'}${nombre('motivo') ? ` · ${nombre('motivo')}` : ''}`
        : 'Movimiento de inventario',
    }
  }

  const verbo = accion === 'DELETE' ? 'Eliminó' : accion === 'UPDATE' ? 'Actualizó' : accion === 'INSERT' ? 'Registró' : pretty(accion).toLowerCase()
  return {
    titulo: `${verbo} un registro de ${nombreModulo(modulo).toLowerCase()}`,
    detalle: `Registro #${pretty(row.registro_id ?? '—')}${datos && Object.keys(datos).length ? ` · ${Object.keys(datos).slice(0, 3).map(etiquetaCampo).join(', ')}` : ''}`,
  }
}

/** Lista de cambios campo a campo entre el estado anterior y el nuevo. */
function diferencias(anterior: Detalle | null, nuevo: Detalle | null): { campo: string; antes: unknown; despues: unknown }[] {
  if (!anterior || !nuevo) return []
  // En los movimientos de inventario el stock previo vive en `datos_anteriores.stock_actual`
  // y el resultado en `datos_nuevos.stock_nuevo`: se unen en una sola fila «Stock 0 → 15».
  const traeStockNuevo = 'stock_nuevo' in nuevo
  const claves = [...new Set([...Object.keys(anterior), ...Object.keys(nuevo)])]
  return claves
    .filter(clave => {
      if (clave === 'stock_actual' && traeStockNuevo && !('stock_actual' in nuevo)) return false
      return JSON.stringify(anterior[clave]) !== JSON.stringify(nuevo[clave])
    })
    .map(campo => ({
      campo,
      antes: campo === 'stock_nuevo' && traeStockNuevo && !('stock_nuevo' in anterior) ? anterior.stock_actual : anterior[campo],
      despues: nuevo[campo],
    }))
}

export default function AuditoriaModule({ rows, loading, onRefresh, token }: ResourcePageProps) {
  const [busqueda, setBusqueda] = useState('')
  const [accion, setAccion] = useState('')
  const [modulo, setModulo] = useState('')
  const [usuario, setUsuario] = useState('')
  const [dias, setDias] = useState(0)
  const [seleccion, setSeleccion] = useState<Row | null>(null)
  const [eventos, setEventos] = useState<Row[]>(rows)

  // La bitácora se consulta con sus propios filtros del servidor (módulo, acción,
  // usuario y rango de fechas); al cambiar uno se vuelve a pedir la lista.
  useEffect(() => {
    if (!token) return
    let vigente = true
    const consultar = async () => {
      try {
        const datos = await api<Row[]>('/auditoria/', {
          token,
          query: {
            modulo: modulo || undefined,
            accion: accion || undefined,
            id_usuario: usuario || undefined,
            fecha_desde: dias ? new Date(Date.now() - dias * 86400000).toISOString() : undefined,
            limite: 500,
          },
        })
        if (vigente) setEventos(datos)
      } catch {
        if (vigente) setEventos(rows)
      }
    }
    void consultar()
    return () => { vigente = false }
  }, [accion, modulo, usuario, dias, rows, token])

  // La búsqueda libre se resuelve en el navegador, incluyendo el contenido de los datos.
  const visibles = useMemo(() => {
    const termino = busqueda.trim().toLowerCase()
    if (!termino) return eventos
    return eventos.filter(row => {
      const resumen = resumenEvento(row)
      const texto = [...Object.values(row).map(v => String(v ?? '')), resumen.titulo, resumen.detalle].join(' ').toLowerCase()
      return texto.includes(termino)
    })
  }, [eventos, busqueda])

  const conteo = useMemo(() => {
    const base: Record<string, number> = { total: eventos.length, INSERT: 0, UPDATE: 0, DELETE: 0, LOGIN: 0, LOGOUT: 0 }
    for (const row of eventos) {
      const clave = String(row.accion ?? '')
      base[clave] = (base[clave] ?? 0) + 1
    }
    return base
  }, [eventos])

  const usuariosEvento = useMemo(() => {
    const mapa = new Map<string, string>()
    for (const row of eventos) {
      if (row.id_usuario !== null && row.id_usuario !== undefined) {
        mapa.set(String(row.id_usuario), String(row.usuario_nombre ?? `Usuario ${row.id_usuario}`))
      }
    }
    return [...mapa.entries()].sort((a, b) => a[1].localeCompare(b[1]))
  }, [eventos])

  const modulosEvento = useMemo(
    () => [...new Set(eventos.map(row => String(row.modulo ?? '')).filter(Boolean))].sort(),
    [eventos],
  )

  const hayFiltros = Boolean(accion || modulo || usuario || dias)
  const limpiar = () => { setAccion(''); setModulo(''); setUsuario(''); setDias(0); setBusqueda('') }

  return <div className="auditoria-page">
    <div className="page-heading">
      <div>
        <div className="eyebrow">GESTIÓN TECHSTORE</div>
        <h1>Auditoría</h1>
        <p className="muted">Historial de todo lo que ocurre en el sistema: quién hizo qué, cuándo y desde dónde.</p>
      </div>
      <div className="heading-actions">
        <button className="button secondary" onClick={onRefresh} title="Actualizar">↻ <span className="desktop-only">Actualizar</span></button>
      </div>
    </div>

    <div className="audit-metrics">
      <article className="audit-metric audit-metric-total">
        <div className="metric-top"><span>Eventos registrados</span><span className="metric-icon">◷</span></div>
        <strong>{conteo.total}</strong>
        <small>{dias ? `Últimos ${dias} día${dias === 1 ? '' : 's'}` : 'Historial completo'}</small>
      </article>
      <article className="audit-metric audit-metric-insert">
        <div className="metric-top"><span>Creaciones</span><span className="metric-icon">＋</span></div>
        <strong>{conteo.INSERT}</strong>
        <small>Productos, ventas y compras</small>
      </article>
      <article className="audit-metric audit-metric-delete">
        <div className="metric-top"><span>Eliminaciones</span><span className="metric-icon">－</span></div>
        <strong>{conteo.DELETE}</strong>
        <small>Registros retirados</small>
      </article>
      <article className="audit-metric audit-metric-login">
        <div className="metric-top"><span>Accesos</span><span className="metric-icon">→</span></div>
        <strong>{conteo.LOGIN + conteo.LOGOUT}</strong>
        <small>Ingresos y salidas</small>
      </article>
    </div>

    <div className="audit-filters">
      <label className="search-box audit-search"><span>⌕</span><input value={busqueda} onChange={e => setBusqueda(e.target.value)} placeholder="Buscar en la bitácora (usuario, factura, producto, IP)…" /></label>
      <select value={accion} onChange={e => setAccion(e.target.value)} aria-label="Filtrar por acción">
        <option value="">Todas las acciones</option>
        {ACCIONES.map(a => <option key={a.clave} value={a.clave}>{a.etiqueta}</option>)}
      </select>
      <select value={modulo} onChange={e => setModulo(e.target.value)} aria-label="Filtrar por módulo">
        <option value="">Todos los módulos</option>
        {modulosEvento.map(m => <option key={m} value={m}>{nombreModulo(m)}</option>)}
      </select>
      <select value={usuario} onChange={e => setUsuario(e.target.value)} aria-label="Filtrar por usuario">
        <option value="">Todos los usuarios</option>
        {usuariosEvento.map(([id, nombre]) => <option key={id} value={id}>{nombre}</option>)}
      </select>
      <div className="audit-range" role="group" aria-label="Rango de fechas">
        <button className={dias === 0 ? 'active' : ''} onClick={() => setDias(0)}>Todo</button>
        {DIAS.map(d => <button key={d} className={dias === d ? 'active' : ''} onClick={() => setDias(d)}>{d} d</button>)}
      </div>
      {hayFiltros && <button className="audit-clear" onClick={limpiar}>Limpiar filtros ×</button>}
    </div>

    <section className="panel audit-panel">
      <div className="table-toolbar">
        <div><strong>{visibles.length}</strong> eventos {hayFiltros ? 'con los filtros aplicados' : 'en total'} <span className="muted">· ordenados del más reciente al más antiguo</span></div>
      </div>
      <div className="audit-list">
        {loading ? <div className="audit-empty"><span className="spinner" /> Cargando la bitácora…</div>
          : visibles.length ? visibles.map(row => {
            const accionRow = accionDe(String(row.accion ?? ''))
            const resumen = resumenEvento(row)
            const tieneDatos = Boolean(row.datos_anteriores || row.datos_nuevos)
            return <button className="audit-row" key={String(row.id_auditoria)} onClick={() => setSeleccion(row)} title="Ver el detalle del evento">
              <span className={`audit-glyph ${accionRow.clase}`}>{accionRow.glifo}</span>
              <span className="audit-when">
                <strong>{fechaCorta(row.fecha_evento)}</strong>
                <small>{horaCorta(row.fecha_evento)}</small>
              </span>
              <span className="audit-what">
                <strong>{resumen.titulo}</strong>
                <small>{resumen.detalle}{tieneDatos ? ' · ver detalle' : ''}</small>
              </span>
              <span className="audit-who">
                <strong>{String(row.usuario_nombre ?? 'Sistema')}</strong>
                <small>{String(row.usuario_email ?? nombreModulo(row.modulo))}</small>
              </span>
              <span className="audit-where">
                <span className={`audit-tag ${accionRow.clase}`}>{accionRow.etiqueta}</span>
                <small>{entidadEvento(row, String(row.accion ?? ''))}</small>
              </span>
              <span className="audit-ip">{String(row.direccion_ip ?? '—')}</span>
              <span className="audit-more">›</span>
            </button>
          }) : <div className="audit-empty"><span className="empty-icon">⌕</span><strong>No hay eventos para mostrar</strong><small>Prueba con otros filtros o amplía el rango de fechas.</small>{hayFiltros && <button className="button secondary" onClick={limpiar}>Limpiar filtros</button>}</div>}
      </div>
      <div className="table-foot"><span>Mostrando {visibles.length} de {eventos.length} eventos</span><span>Fuente: API TechStore</span></div>
    </section>

    {seleccion && <DetalleEvento row={seleccion} onClose={() => setSeleccion(null)} />}
  </div>
}

/** Fecha corta: «3 dic 2026». */
function fechaCorta(valor: unknown): string {
  if (!valor) return '—'
  return new Date(String(valor)).toLocaleDateString('es-CO', { day: 'numeric', month: 'short', year: 'numeric' })
}

/** Hora con segundos: «17:30:02». */
function horaCorta(valor: unknown): string {
  if (!valor) return '—'
  return new Date(String(valor)).toLocaleTimeString('es-CO', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

/** Modal con la ficha completa del evento: contexto, datos y cambios. */
function DetalleEvento({ row, onClose }: { row: Row; onClose: () => void }) {
  const accion = accionDe(String(row.accion ?? ''))
  const resumen = resumenEvento(row)
  const anterior = leerJson(row.datos_anteriores)
  const nuevo = leerJson(row.datos_nuevos)
  const cambios = diferencias(anterior, nuevo)

  return <div className="modal-backdrop" onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}><section className="modal-card audit-modal">
    <div className="modal-head">
      <div>
        <div className="eyebrow">EVENTO #{String(row.id_auditoria ?? '—')} · {(row.modulo ? nombreModulo(row.modulo) : 'Sistema').toUpperCase()}</div>
        <h2>{resumen.titulo}</h2>
        <p className="audit-modal-sub">{resumen.detalle}</p>
      </div>
      <button className="icon-button" onClick={onClose}>×</button>
    </div>

    <dl className="detail-grid audit-context">
      <div><dt>Fecha y hora</dt><dd>{dateTime(row.fecha_evento)}</dd></div>
      <div><dt>Usuario</dt><dd>{String(row.usuario_nombre ?? 'Sistema')}</dd></div>
      <div><dt>Correo</dt><dd>{String(row.usuario_email ?? '—')}</dd></div>
      <div><dt>Dirección IP</dt><dd><code className="audit-code">{String(row.direccion_ip ?? '—')}</code></dd></div>
      <div><dt>Acción</dt><dd><span className={`audit-tag ${accion.clase}`}>{accion.etiqueta} ({String(row.accion ?? '—')})</span></dd></div>
      <div><dt>Tabla afectada</dt><dd>{entidadEvento(row, String(row.accion ?? ''))} <span className="audit-muted">({String(row.tabla_afectada ?? '—')})</span></dd></div>
      <div><dt>Registro</dt><dd>#{String(row.registro_id ?? '—')}</dd></div>
      <div><dt>Módulo</dt><dd>{nombreModulo(row.modulo)}</dd></div>
    </dl>

    {cambios.length ? <div className="audit-section">
      <div className="audit-section-head"><strong>Cambios realizados</strong><span>{cambios.length} campo{cambios.length === 1 ? '' : 's'}</span></div>
      <table className="audit-diff">
        <thead><tr><th>Campo</th><th>Antes</th><th>Después</th></tr></thead>
        <tbody>{cambios.map(({ campo, antes, despues }) => <tr key={campo}>
          <td>{etiquetaCampo(campo)}<small>{campo}</small></td>
          <td className="audit-old">{valorCampo(campo, antes)}</td>
          <td className="audit-new">{valorCampo(campo, despues)}</td>
        </tr>)}</tbody>
      </table>
    </div> : null}

    <div className={`audit-columns ${anterior && nuevo ? '' : 'one'}`}>
      {anterior ? <div className="audit-section">
        <div className="audit-section-head"><strong>Datos anteriores</strong><span>Estado previo</span></div>
        <div className="audit-data">{Object.entries(anterior).map(([campo, valor]) => <div key={campo}><span>{etiquetaCampo(campo)}</span><strong>{valorCampo(campo, valor)}</strong></div>)}</div>
      </div> : null}
      {nuevo ? <div className="audit-section">
        <div className="audit-section-head"><strong>Datos registrados</strong><span>Estado posterior</span></div>
        <div className="audit-data">{Object.entries(nuevo).map(([campo, valor]) => <div key={campo}><span>{etiquetaCampo(campo)}</span><strong>{valorCampo(campo, valor)}</strong></div>)}</div>
      </div> : null}
    </div>

    {!anterior && !nuevo ? <p className="audit-empty-note">Este evento no guarda datos adicionales: solo registra cuándo, quién y qué acción se ejecutó.</p> : null}

    <div className="modal-actions"><button className="button primary" onClick={onClose}>Cerrar</button></div>
  </section></div>
}
