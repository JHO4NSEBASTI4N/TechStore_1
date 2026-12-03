import { useCallback, useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { api, money } from './lib/api'
import type { PageKey, Resource, Row } from './views/shared/types'
import { resources } from './views/shared/resources'
import type { LoginResponse, User } from './lib/api'
import './App.css'
import VistaAdministrador from './views/administrador/Vista'
import VistaVendedor from './views/vendedor/Vista'
import VistaBodeguero from './views/bodeguero/Vista'
import { modulesAdministrador } from './views/administrador/modules'
import { modulesVendedor } from './views/vendedor/modules'
import { modulesBodeguero } from './views/bodeguero/modules'
import ReportesAdministrador from './views/administrador/Reportes'
import { seccionesAdministrador } from './views/administrador/secciones'
import { seccionesVendedor } from './views/vendedor/secciones'
import { seccionesBodeguero } from './views/bodeguero/secciones'


const rolesLabel: Record<string, string> = { administrador: 'Administrador', vendedor: 'Vendedor', bodeguero: 'Bodeguero' }
const navItems: { key: PageKey; label: string; group: string; icon: string; roles: string[] }[] = [
  { key: 'dashboard', label: 'Resumen', group: 'GENERAL', icon: '◫', roles: ['administrador', 'vendedor', 'bodeguero'] },
  { key: 'productos', label: 'Productos', group: 'CATÁLOGO', icon: '▦', roles: ['administrador', 'vendedor', 'bodeguero'] },
  { key: 'categorias', label: 'Categorías', group: 'CATÁLOGO', icon: '◈', roles: ['administrador'] },
  { key: 'clientes', label: 'Clientes', group: 'RELACIONES', icon: '♙', roles: ['administrador', 'vendedor'] },
  { key: 'proveedores', label: 'Proveedores', group: 'RELACIONES', icon: '▤', roles: ['administrador', 'bodeguero'] },
  { key: 'ventas', label: 'Ventas', group: 'OPERACIÓN', icon: '↗', roles: ['administrador', 'vendedor'] },
  { key: 'compras', label: 'Compras', group: 'OPERACIÓN', icon: '↙', roles: ['administrador', 'bodeguero'] },
  { key: 'inventario', label: 'Inventario', group: 'OPERACIÓN', icon: '◉', roles: ['administrador', 'bodeguero'] },
  { key: 'alertas', label: 'Stock bajo', group: 'OPERACIÓN', icon: '!', roles: ['administrador', 'vendedor', 'bodeguero'] },
  { key: 'reportes', label: 'Reportes', group: 'ANÁLISIS', icon: '▥', roles: ['administrador'] },
  { key: 'usuarios', label: 'Usuarios', group: 'ADMINISTRACIÓN', icon: '♧', roles: ['administrador'] },
  { key: 'auditoria', label: 'Auditoría', group: 'ADMINISTRACIÓN', icon: '◷', roles: ['administrador'] },
]

function Login({ onLogin }: { onLogin: (email: string, password: string) => Promise<void> }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try { await onLogin(email.trim(), password) } catch (e) { setError(e instanceof Error ? e.message : 'No se pudo iniciar sesión') } finally { setBusy(false) }
  }
  return <main className="login-shell"><div className="login-card"><div className="brand-mark large">T<span>.</span></div><div className="eyebrow">GESTIÓN INTELIGENTE</div><h1>Bienvenido a <span>TechStore</span></h1><p className="muted">Ingresa con tu cuenta para continuar.</p><form onSubmit={submit} className="login-form"><label>Correo electrónico<input type="email" autoComplete="username" placeholder="usuario@techstore.com" value={email} onChange={e => setEmail(e.target.value)} required /></label><label>Contraseña<input type="password" autoComplete="current-password" placeholder="Tu contraseña" value={password} onChange={e => setPassword(e.target.value)} required /></label>{error && <div className="alert error">{error}</div>}<button className="button primary full" disabled={busy}>{busy ? 'Validando…' : 'Iniciar sesión'} <span>→</span></button></form><div className="login-foot">API TechStore · Conexión segura por token</div></div><div className="login-decoration"><div className="deco-orb orb-one"/><div className="deco-orb orb-two"/><span className="deco-chip chip-a">LAPTOPS · AUDIO · GAMING</span><span className="deco-chip chip-b">TECNOLOGÍA LISTA PARA TI</span><div className="deco-panel"><div className="login-product-label"><span>TECHSTORE SELECTION</span><i>● EN STOCK</i></div><strong>Equipa tus ideas.<br/>Lleva tu mundo más lejos.</strong><small>Computadores, periféricos y tecnología para cada día.</small></div></div></main>
}

function App() {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem('techstore_token'))
  const [user, setUser] = useState<User | null>(() => { try { return JSON.parse(localStorage.getItem('techstore_user') || 'null') as User | null } catch { return null } })
  const [page, setPage] = useState<PageKey>('dashboard')
  const [rows, setRows] = useState<Row[]>([])
  const [dashboard, setDashboard] = useState<Row | null>(null)
  const [loading, setLoading] = useState(false)
  const [search, setSearch] = useState('')
  const [notice, setNotice] = useState<{ text: string; kind: 'success' | 'error' } | null>(null)
  const [dialog, setDialog] = useState<'create' | null>(null)
  const [editingRow, setEditingRow] = useState<Row | null>(null)
  const [reportType, setReportType] = useState('ventas')
  const [report, setReport] = useState<unknown>(null)
  const [categoryOptions, setCategoryOptions] = useState<{ value: number; label: string }[]>([])
  const [clientOptions, setClientOptions] = useState<{ value: number; label: string }[]>([])
  const [providerOptions, setProviderOptions] = useState<{ value: number; label: string }[]>([])
  const [productOptions, setProductOptions] = useState<Row[]>([])
  const [inventarioResumen, setInventarioResumen] = useState<Row | null>(null)
  const [inventarioFiltros, setInventarioFiltros] = useState({ tipo: '', dias: '', producto: '' })

  const allowedNav = useMemo(() => {
    const sections = user?.rol === 'administrador' ? seccionesAdministrador : user?.rol === 'vendedor' ? seccionesVendedor : seccionesBodeguero
    const allowedSections = new Set<string>(sections)
    return navItems.filter(item => allowedSections.has(item.key))
  }, [user])
  const resource = resources[page]
  const canCreate = Boolean(user && (resource?.createRole?.includes(user.rol) || (page === 'ventas' && ['administrador', 'vendedor'].includes(user.rol)) || (page === 'compras' && ['administrador', 'bodeguero'].includes(user.rol)) || (page === 'inventario' && ['administrador', 'bodeguero'].includes(user.rol))))

  const logout = useCallback(() => {
    const tokenActual = token
    localStorage.removeItem('techstore_token')
    localStorage.removeItem('techstore_user')
    setToken(null)
    setUser(null)
    setRows([]); setDashboard(null); setReport(null); setCategoryOptions([]); setClientOptions([]); setProviderOptions([]); setProductOptions([])
    setSearch(''); setNotice(null); setDialog(null); setEditingRow(null)
    setPage('dashboard')
    if (tokenActual) void api('/auth/logout', { method: 'POST', token: tokenActual }).catch(() => undefined)
  }, [token])
  const loadPage = useCallback(async () => {
    if (!token) return
    setLoading(true)
    try {
      if (page === 'dashboard') {
        const data = await api<Row>('/reportes/dashboard', { token }); setDashboard(data)
      } else if (page === 'reportes') {
        const paths: Record<string, string> = { ventas: '/reportes/ventas', compras: '/reportes/compras', top: '/reportes/productos-mas-vendidos', finanzas: '/reportes/resumen-financiero' }
        setReport(await api(paths[reportType], { token }))
      } else if (page === 'inventario') {
        const [movimientos, resumen] = await Promise.all([
          api<Row[]>('/inventario/movimientos', { token, query: {
            tipo_movimiento: inventarioFiltros.tipo || undefined,
            id_producto: inventarioFiltros.producto || undefined,
            fecha_desde: inventarioFiltros.dias ? new Date(Date.now() - Number(inventarioFiltros.dias) * 86400000).toISOString() : undefined,
            limite: 500,
          } }),
          api<Row>('/inventario/resumen', { token }),
        ])
        setRows(movimientos)
        setInventarioResumen(resumen)
      } else if (resource) {
        const data = await api<unknown>(resource.endpoint, { token, query: resource.search ? { [resource.search]: search || undefined } : undefined })
        setRows(Array.isArray(data) ? data as Row[] : [])
      }
      setNotice(null)
    } catch (e) {
      if ('status' in (e as object) && ((e as { status?: number }).status === 401)) logout()
      else setNotice({ text: e instanceof Error ? e.message : 'No fue posible cargar la información', kind: 'error' })
    } finally { setLoading(false) }
  }, [page, resource, token, search, reportType, logout, inventarioFiltros])

  useEffect(() => { const timer = window.setTimeout(() => { void loadPage() }, search ? 250 : 0); return () => window.clearTimeout(timer) }, [loadPage, search])
  const loadCatalogOptions = useCallback(async () => {
    if (!token) return
    const cargar = async <T,>(path: string): Promise<T | null> => {
      try { return await api<T>(path, { token }) } catch { return null }
    }
    const needsProducts = page !== 'usuarios' && page !== 'auditoria' && page !== 'clientes' && page !== 'categorias' && page !== 'proveedores'
    const needsCategories = user?.rol === 'administrador' && (page === 'productos' || page === 'categorias' || dialog === 'create' || page === 'dashboard')
    const needsClients = user?.rol !== 'bodeguero' && (page === 'ventas' || page === 'clientes' || (dialog === 'create' && resource?.transaction === 'venta') || page === 'dashboard')
    const needsProviders = (user?.rol === 'administrador' || user?.rol === 'bodeguero') && (page === 'compras' || page === 'dashboard' || (user?.rol === 'administrador' && (page === 'productos' || (dialog === 'create' && resource?.transaction !== 'venta'))))
    const [categorias, clientes, proveedores, productos] = await Promise.all([
      needsCategories ? cargar<Row[]>('/categorias/') : Promise.resolve(null),
      needsClients ? cargar<Row[]>('/clientes/') : Promise.resolve(null),
      needsProviders ? cargar<Row[]>('/proveedores/') : Promise.resolve(null),
      needsProducts ? cargar<Row[]>('/productos/') : Promise.resolve(null),
    ])
    setCategoryOptions(categorias ? categorias.map(x => ({ value: Number(x.id_categoria), label: String(x.nombre) })) : [])
    setClientOptions(clientes ? clientes.map(x => ({ value: Number(x.id_cliente), label: `${String(x.nombre)} ${String(x.apellido)}` })) : [])
    setProviderOptions(proveedores ? proveedores.map(x => ({ value: Number(x.id_proveedor), label: String(x.razon_social) })) : [])
    setProductOptions(productos ?? [])
  }, [token, page, dialog, user?.rol, resource?.transaction])

  useEffect(() => { void loadCatalogOptions() }, [loadCatalogOptions])

  async function login(email: string, password: string) {
    const result = await api<LoginResponse>('/auth/login', { method: 'POST', body: { email, password } })
    localStorage.setItem('techstore_token', result.access_token); localStorage.setItem('techstore_user', JSON.stringify(result.usuario)); setToken(result.access_token); setUser(result.usuario); setPage('dashboard')
  }
  async function createRecord(payload: Row) {
    if (!resource || !token) return
    await api(resource.endpoint, { method: 'POST', body: payload, token })
    setDialog(null); setEditingRow(null); await Promise.all([loadPage(), loadCatalogOptions()]); setNotice({ text: `${resource.title.slice(0, -1) || resource.title} creado correctamente.`, kind: 'success' })
  }
  async function updateRecord(payload: Row) {
    if (!resource || !token || !editingRow) return
    const id = editingRow[resource.id]
    const endpoint = `${resource.endpoint.replace(/\/$/, '')}/${String(id)}`
    await api(endpoint, { method: 'PUT', body: payload, token })
    setDialog(null); setEditingRow(null); await Promise.all([loadPage(), loadCatalogOptions()]); setNotice({ text: `${resource.title.slice(0, -1) || resource.title} actualizado correctamente.`, kind: 'success' })
  }
  async function deactivate(row: Row) {
    if (!resource?.deactivate || !token) return
    const id = row[resource.id]
    if (!window.confirm(`¿Desactivar este registro?`)) return
    try { await api(resource.deactivate.replace('{id}', String(id)), { method: 'PATCH', token }); await Promise.all([loadPage(), loadCatalogOptions()]); setNotice({ text: 'Registro desactivado correctamente.', kind: 'success' }) }
    catch (e) { setNotice({ text: e instanceof Error ? e.message : 'No se pudo desactivar', kind: 'error' }) }
  }
  async function processRowAction(row: Row, action: 'recibir' | 'anular') {
    if (!resource || !token) return
    const id = row[resource.id]
    const noun = resource.transaction === 'venta' ? 'venta' : 'compra'
    if (!window.confirm(action === 'recibir' ? '¿Marcar esta compra como recibida y actualizar existencias?' : `¿Anular esta ${noun}?`)) return
    try { await api(`/${resource.transaction === 'venta' ? 'ventas' : 'compras'}/${String(id)}/${action}`, { method: 'PATCH', token }); await Promise.all([loadPage(), loadCatalogOptions()]); setNotice({ text: action === 'recibir' ? 'Compra recibida y existencias actualizadas.' : `${noun[0].toUpperCase()}${noun.slice(1)} anulada correctamente.`, kind: 'success' }) }
    catch (e) { setNotice({ text: e instanceof Error ? e.message : 'No se pudo completar la operación', kind: 'error' }) }
  }
  function goTo(key: PageKey) { setPage(key); setSearch(''); setNotice(null); setDialog(null); if (key === 'reportes' && user?.rol === 'bodeguero') setReportType('compras'); else if (key === 'reportes' && user?.rol === 'vendedor') setReportType('ventas') }

  if (!token || !user) return <Login onLogin={login} />
  const groupedNav = [...new Set(allowedNav.map(item => item.group))]
  const modulesByRole = { administrador: modulesAdministrador, vendedor: modulesVendedor, bodeguero: modulesBodeguero }
  const ModuleView = modulesByRole[user.rol][page]
  return <div className="app-shell">
    <aside className="sidebar"><div className="brand"><div className="brand-mark">T<span>.</span></div><div><strong>techstore</strong><small>GESTIÓN COMERCIAL</small></div></div><div className="store-pill"><span className="online-dot"/> SISTEMA OPERATIVO</div><nav>{groupedNav.map(group => <div className="nav-group" key={group}><div className="nav-caption">{group}</div>{allowedNav.filter(item => item.group === group).map(item => <button className={`nav-link ${page === item.key ? 'active' : ''}`} key={item.key} onClick={() => goTo(item.key)}><span className="nav-icon">{item.icon}</span>{item.label}{item.key === 'inventario' && <span className="nav-arrow">›</span>}</button>)}</div>)}</nav><div className="sidebar-bottom"><div className="help-card"><div className="help-icon">?</div><strong>¿Necesitas ayuda?</strong><span>Consulta la documentación</span><a href="http://127.0.0.1:8000/docs" target="_blank" rel="noreferrer">Abrir Swagger ↗</a></div><div className="profile"><div className="avatar">{user.nombre?.slice(0, 1)}{user.apellido?.slice(0, 1)}</div><div className="profile-info"><strong>{user.nombre} {user.apellido}</strong><small>{rolesLabel[user.rol] ?? user.rol}</small></div><button className="icon-button logout" title="Cerrar sesión" onClick={logout}>↪</button></div></div></aside>
    <main className="main-area"><header className="topbar"><div className="breadcrumb"><span>TechStore</span><b>/</b><strong>{navItems.find(x => x.key === page)?.label ?? 'Resumen'}</strong></div><div className="top-actions"><div className="api-health"><span className="online-dot"/> API conectada</div><div className="top-date">{new Date().toLocaleDateString('es-CO', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })}</div><button className="icon-button bell" title="Alertas de stock" onClick={() => goTo('alertas')}>♧</button></div></header>
      <section className="content-area">
        {notice && <div className={`alert ${notice.kind}`}><span>{notice.kind === 'success' ? '✓' : '!'}</span>{notice.text}<button onClick={() => setNotice(null)}>×</button></div>}
        {page === 'dashboard' ? user.rol === 'administrador' ? <VistaAdministrador data={dashboard} loading={loading} onNavigate={goTo} /> : user.rol === 'vendedor' ? <VistaVendedor data={dashboard} loading={loading} onNavigate={goTo} /> : <VistaBodeguero data={dashboard} loading={loading} onNavigate={goTo} /> : page === 'reportes' ? <ReportesAdministrador report={report} reportType={reportType} setReportType={setReportType} loading={loading} token={token} onUnauthorized={logout} /> : resource && ModuleView ? <ModuleView resource={resource} rows={rows} loading={loading} search={search} setSearch={setSearch} movimientos={rows} inventarioResumen={inventarioResumen} inventarioFiltros={inventarioFiltros} setInventarioFiltros={setInventarioFiltros} inventarioProductos={productOptions} onRegistrarAjuste={() => { setEditingRow(null); setDialog('create') }} canAdjust={user.rol === 'administrador' || user.rol === 'bodeguero'} onCreate={() => { setEditingRow(null); setDialog('create') }} onEdit={row => { setEditingRow(row); setDialog('create') }} canEdit={Boolean(resource.fields && resource.createRole?.includes(user.rol))} canCreate={canCreate} user={user} token={token} onDeactivate={deactivate} onRowAction={processRowAction} onRefresh={() => void loadPage()} /> : null}
      </section>
    </main>
    {dialog && resource && <CreateDialog resource={resource} token={token} categories={categoryOptions} providers={providerOptions} clients={clientOptions} products={productOptions} editRow={editingRow} onClose={() => setDialog(null)} onCreate={createRecord} onUpdate={updateRecord} onNotice={setNotice} onReload={async () => { await Promise.all([loadPage(), loadCatalogOptions()]) }} />}
  </div>
}



function CreateDialog({ resource, token, categories, providers, clients, products, editRow, onClose, onCreate, onUpdate, onNotice, onReload }: { resource: Resource; token: string; categories: { value: number; label: string }[]; providers: { value: number; label: string }[]; clients: { value: number; label: string }[]; products: Row[]; editRow: Row | null; onClose: () => void; onCreate: (payload: Row) => Promise<void>; onUpdate: (payload: Row) => Promise<void>; onNotice: (n: { text: string; kind: 'success' | 'error' } | null) => void; onReload: () => Promise<void> }) {
  if (resource.transaction) {
    return <TransactionDialog kind={resource.transaction} token={token} clients={clients} providers={providers} products={products} onClose={onClose} onDone={async () => { await onReload(); onNotice({ text: resource.transaction === 'venta' ? 'Venta registrada correctamente.' : resource.transaction === 'compra' ? 'Compra registrada correctamente.' : 'Ajuste registrado correctamente.', kind: 'success' }) }} />
  }
  return <ResourceFormDialog resource={resource} categories={categories} providers={providers} editRow={editRow} onClose={onClose} onCreate={onCreate} onUpdate={onUpdate} token={token} />
}

type EstadoCampo = 'idle' | 'verificando' | 'ok' | 'error'

type Verificacion = { disponible: boolean; mensaje: string }

function ResourceFormDialog({ resource, categories, providers, editRow, onClose, onCreate, onUpdate, token }: {
  resource: Resource
  categories: { value: number; label: string }[]
  providers: { value: number; label: string }[]
  editRow: Row | null
  onClose: () => void
  onCreate: (payload: Row) => Promise<void>
  onUpdate: (payload: Row) => Promise<void>
  token: string
}) {
  const esProducto = resource.fields?.some(field => field.name === 'precio_compra') ?? false
  const fields = (resource.fields ?? []).filter(field => !(editRow && field.hideOnEdit)).map(field => ({ ...field, ...(field.name === 'id_categoria' ? { options: categories } : {}), ...(field.name === 'id_proveedor' ? { options: providers } : {}), ...(field.name === 'password' && editRow ? { required: false } : {}) }))
  const initial = Object.fromEntries(fields.map(field => [field.name, editRow?.[field.name] !== undefined && editRow[field.name] !== null ? (field.type === 'number' ? String(Number(editRow[field.name])) : String(editRow[field.name])) : field.name === 'tipo_documento' ? 'CC' : field.name === 'estado' ? (resource.title === 'Categorías' ? 'activa' : 'activo') : field.type === 'number' ? '0' : '']))
  const [values, setValues] = useState<Record<string, string>>(initial)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [estadoSku, setEstadoSku] = useState<EstadoCampo>('idle')
  const [mensajeSku, setMensajeSku] = useState('')
  const [estadoNombre, setEstadoNombre] = useState<EstadoCampo>('idle')
  const [mensajeNombre, setMensajeNombre] = useState('')
  const [margenDefecto, setMargenDefecto] = useState(30)
  const [sugeridos, setSugeridos] = useState<number[]>([20, 25, 30, 35, 40])
  const [porcentaje, setPorcentaje] = useState(() => {
    const valor = Number(editRow?.porcentaje_ganancia)
    return Number.isFinite(valor) && valor > 0 ? String(Number(valor.toFixed(1))) : '30'
  })
  const [formula, setFormula] = useState('precio_venta = precio_compra x (1 + porcentaje / 100)')

  const actualizar = (nombre: string, valor: string) => setValues(prev => ({ ...prev, [nombre]: valor }))

  useEffect(() => {
    if (!esProducto || editRow) return
    void api<{ margen_ganancia_defecto: number; porcentajes_sugeridos: number[]; formula: string }>('/productos/configuracion-precios', { token })
      .then(config => {
        setMargenDefecto(Number(config.margen_ganancia_defecto))
        setSugeridos(Array.isArray(config.porcentajes_sugeridos) ? config.porcentajes_sugeridos : [20, 25, 30, 35, 40])
        setFormula(config.formula)
        setPorcentaje(prev => (String(prev) === '30' ? String(config.margen_ganancia_defecto) : prev))
      })
      .catch(() => undefined)
  }, [esProducto, editRow, token])

  // Validación en tiempo real del código SKU (espera 500 ms para no saturar la API).
  useEffect(() => {
    if (!esProducto) return
    const sku = (values.sku ?? '').trim()
    if (sku.length < 2) { setEstadoSku('idle'); setMensajeSku(''); return }
    setEstadoSku('verificando')
    const temporizador = window.setTimeout(() => {
      const query: Record<string, string | number> = { sku }
      if (editRow?.id_producto) query.excluir_id = Number(editRow.id_producto)
      api<Verificacion>('/productos/verificar-sku', { token, query })
        .then(resultado => { setEstadoSku(resultado.disponible ? 'ok' : 'error'); setMensajeSku(resultado.mensaje) })
        .catch(() => { setEstadoSku('idle'); setMensajeSku('') })
    }, 500)
    return () => window.clearTimeout(temporizador)
  }, [values.sku, esProducto, token, editRow])

  // Validación en tiempo real de nombre + marca + categoría (producto repetido).
  useEffect(() => {
    if (!esProducto) return
    const nombre = (values.nombre ?? '').trim()
    const marca = (values.marca ?? '').trim()
    const categoria = values.id_categoria
    if (nombre.length < 2 || !marca || !categoria) { setEstadoNombre('idle'); setMensajeNombre(''); return }
    setEstadoNombre('verificando')
    const temporizador = window.setTimeout(() => {
      const query: Record<string, string | number> = { nombre, marca, id_categoria: Number(categoria) }
      if (values.id_proveedor) query.id_proveedor = Number(values.id_proveedor)
      if (editRow?.id_producto) query.excluir_id = Number(editRow.id_producto)
      api<Verificacion>('/productos/verificar-nombre', { token, query })
        .then(resultado => { setEstadoNombre(resultado.disponible ? 'ok' : 'error'); setMensajeNombre(resultado.mensaje) })
        .catch(() => { setEstadoNombre('idle'); setMensajeNombre('') })
    }, 500)
    return () => window.clearTimeout(temporizador)
  }, [values.nombre, values.marca, values.id_categoria, values.id_proveedor, esProducto, token, editRow])

  const bloqueado = estadoSku === 'error' || estadoNombre === 'error'

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (bloqueado) { setError('Corrige los campos marcados en rojo antes de guardar.'); return }
    setBusy(true)
    setError('')
    try {
      const payload: Row = {}
      for (const field of fields) {
        const value = values[field.name]
        if (value === undefined || value === '') continue
        if (field.type === 'number' || field.name === 'id_categoria' || field.name === 'id_proveedor') {
          const numberValue = Number(value)
          if (!Number.isFinite(numberValue)) throw new Error(`El campo "${field.label}" debe ser numérico.`)
          payload[field.name] = numberValue
        } else {
          payload[field.name] = value
        }
      }
      if (esProducto) {
        // El precio de venta lo calcula el backend con el porcentaje elegido.
        delete payload.precio_venta
        const porcentajeNumero = Number(porcentaje)
        if (porcentaje !== '' && Number.isFinite(porcentajeNumero)) payload.porcentaje_ganancia = porcentajeNumero
      }
      if (editRow && Object.keys(payload).length === 0) throw new Error('No hay cambios para guardar.')
      if (editRow) await onUpdate(payload)
      else await onCreate(payload)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo guardar')
    } finally {
      setBusy(false)
    }
  }

  const precioCompra = Number(values.precio_compra ?? 0)
  const porcentajeNumero = Number(porcentaje)
  const precioSugerido = Number.isFinite(porcentajeNumero) && Number.isFinite(precioCompra)
    ? Math.ceil((precioCompra * (1 + porcentajeNumero / 100)) / 100) * 100
    : 0
  const precioVentaActual = Number(values.precio_venta ?? 0)
  const tienePrecioActual = Number.isFinite(precioVentaActual) && precioVentaActual > 0

  return <div className="modal-backdrop" onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}><section className={`modal-card ${esProducto ? 'product-modal' : ''}`}><div className="modal-head"><div><div className="eyebrow">{editRow ? 'ACTUALIZAR INFORMACIÓN' : 'NUEVO REGISTRO'}</div><h2>{editRow ? 'Editar' : 'Agregar'} {resource.title.toLowerCase().replace(/s$/, '')}</h2></div><button className="icon-button" onClick={onClose}>×</button></div>
    <form onSubmit={submit}>
      {esProducto && !editRow && <div className="form-note">Las existencias se controlan únicamente desde <strong>Inventario</strong> (compras, ventas y ajustes). Al registrar el producto el stock inicia en 0.</div>}
      <div className="form-grid">
        {fields.map(field => {
          const esSku = esProducto && field.name === 'sku'
          const esNombre = esProducto && field.name === 'nombre'
          const estado = esSku ? estadoSku : esNombre ? estadoNombre : 'idle'
          const mensaje = esSku ? mensajeSku : esNombre ? mensajeNombre : ''
          return <label className={`${field.wide ? 'wide-field' : ''} ${estado !== 'idle' ? `field-${estado}` : ''}`} key={field.name}>
            {field.label}
            {field.type === 'select'
              ? <select value={values[field.name]} required={field.required} onChange={e => actualizar(field.name, e.target.value)}><option value="">Selecciona…</option>{field.options?.map(option => <option value={option.value} key={option.value}>{option.label}</option>)}</select>
              : field.wide
                ? <textarea rows={3} placeholder={field.placeholder ?? field.label} value={values[field.name]} required={field.required} onChange={e => actualizar(field.name, e.target.value)} />
                : <input type={field.type ?? 'text'} min={field.type === 'number' ? 0 : undefined} step={field.type === 'number' ? 'any' : undefined} placeholder={field.placeholder ?? field.label} value={values[field.name]} required={field.required} onChange={e => actualizar(field.name, e.target.value)} />}
            {estado === 'verificando' && <small className="field-hint checking"><span className="mini-spinner"/> Verificando…</small>}
            {estado === 'ok' && mensaje && (field.required || esSku) && <small className="field-hint ok">✓ {mensaje}</small>}
            {estado === 'error' && mensaje && <small className="field-hint bad">✕ {mensaje}</small>}
          </label>
        })}
      </div>

      {esProducto && <div className="price-calculator">
        <div className="price-calculator-head"><strong>Precio de venta automático</strong><small>Elige el porcentaje de ganancia sobre el costo</small></div>
        <div className="percentage-options">
          {sugeridos.map(opcion => <button type="button" key={opcion} className={`percentage-chip ${String(porcentajeNumero) === String(opcion) ? 'active' : ''}`} onClick={() => setPorcentaje(String(opcion))}>{opcion}%</button>)}
          <label className="percentage-custom">Otro <input type="number" min="0" max="500" step="1" value={porcentaje} onChange={e => setPorcentaje(e.target.value)} /> %</label>
        </div>
        <div className="price-result">
          <div><small>Precio de compra</small><strong>{money(precioCompra)}</strong></div>
          <div className="price-arrow">+ {porcentajeNumero || 0}% →</div>
          <div className="price-final"><small>Precio de venta sugerido</small><strong>{money(precioSugerido)}</strong></div>
          <div><small>Ganancia</small><strong className={precioSugerido - precioCompra >= 0 ? 'ganancia' : 'perdida'}>{money(precioSugerido - precioCompra)}</strong></div>
        </div>
        {editRow && tienePrecioActual && precioVentaActual !== precioSugerido && <div className="price-warning">Este producto se vende hoy a {money(precioVentaActual)}. Si guardas, el precio pasará a {money(precioSugerido)}.</div>}
        <small className="formula-note">Fórmula: {formula}. Porcentaje por defecto del sistema: {margenDefecto}%. Los precios se redondean a múltiplos de 100.</small>
      </div>}

      {error && <div className="alert error">{error}</div>}
      <div className="modal-actions"><button className="button secondary" type="button" onClick={onClose}>Cancelar</button><button className="button primary" disabled={busy || bloqueado}>{busy ? 'Guardando…' : bloqueado ? 'Corrige los datos' : editRow ? 'Guardar cambios' : 'Guardar registro'}</button></div>
    </form></section></div>
}

function TransactionDialog({ kind, token, clients, providers, products, onClose, onDone }: { kind: 'venta' | 'compra' | 'ajuste'; token: string; clients: { value: number; label: string }[]; providers: { value: number; label: string }[]; products: Row[]; onClose: () => void; onDone: () => Promise<void> }) {
  const [party, setParty] = useState('')
  const [productId, setProductId] = useState('')
  const [qty, setQty] = useState('1')
  const [adjustmentType, setAdjustmentType] = useState('ajuste_positivo')
  const [reason, setReason] = useState('')
  const [method, setMethod] = useState('efectivo')
  const [purchaseStatus, setPurchaseStatus] = useState<'recibida' | 'pendiente'>('recibida')
  const [items, setItems] = useState<{ product: Row; qty: number; price: number }[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const isAdjustment = kind === 'ajuste'
  const title = kind === 'venta' ? 'Registrar nueva venta' : kind === 'compra' ? 'Registrar nueva compra' : 'Ajuste de inventario'
  const options = kind === 'venta' ? clients : providers
  const product = products.find(item => String(item.id_producto) === productId)
  const unitPrice = Number(product?.[kind === 'compra' ? 'precio_compra' : 'precio_venta'] ?? 0)
  const subtotal = items.reduce((sum, item) => sum + Number(item.qty) * Number(kind === 'compra' ? item.price : item.product.precio_venta ?? 0), 0)
  function addItem() { if (!product || Number(qty) < 1) return; const existing = items.findIndex(item => item.product.id_producto === product.id_producto); setItems(existing < 0 ? [...items, { product, qty: Number(qty), price: unitPrice }] : items.map((item, index) => index === existing ? { ...item, qty: item.qty + Number(qty) } : item)); setProductId(''); setQty('1') }
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try {
      if (isAdjustment) {
        await api('/inventario/ajustes', { method: 'POST', token, body: { id_producto: Number(productId), tipo_movimiento: adjustmentType, cantidad: Number(qty), motivo: reason } })
      } else {
        if (!items.length) throw new Error('Agrega al menos un producto a la operación.')
        const body = kind === 'venta'
          ? { id_cliente: Number(party), metodo_pago: method, impuesto_porcentaje: 0, detalles: items.map(item => ({ id_producto: Number(item.product.id_producto), cantidad: item.qty, descuento: 0 })) }
          : { id_proveedor: Number(party), numero_factura: `FC-${Date.now()}`, impuesto_porcentaje: 0, estado: purchaseStatus, detalles: items.map(item => ({ id_producto: Number(item.product.id_producto), cantidad: item.qty, precio_unitario: Number(item.price ?? item.product.precio_compra ?? 0) })) }
        await api(kind === 'venta' ? '/ventas/' : '/compras/', { method: 'POST', token, body })
      }
      await onDone(); onClose()
    } catch (e) { setError(e instanceof Error ? e.message : 'No se pudo completar la operación') }
    finally { setBusy(false) }
  }
  return <div className="modal-backdrop" onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}><section className="modal-card transaction-modal"><div className="modal-head"><div><div className="eyebrow">OPERACIÓN DE INVENTARIO</div><h2>{title}</h2></div><button className="icon-button" onClick={onClose}>×</button></div><form onSubmit={submit}><div className="form-grid">{!isAdjustment && <label className="wide-field">{kind === 'venta' ? 'Cliente' : 'Proveedor'}<select value={party} required onChange={e => setParty(e.target.value)}><option value="">Selecciona…</option>{options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label>}{isAdjustment && <label>Tipo de ajuste<select value={adjustmentType} onChange={e => setAdjustmentType(e.target.value)}><option value="ajuste_positivo">Entrada positiva</option><option value="ajuste_negativo">Salida negativa</option><option value="devolucion">Devolución</option></select></label>}{kind === 'venta' && <label>Método de pago<select value={method} onChange={e => setMethod(e.target.value)}><option value="efectivo">Efectivo</option><option value="tarjeta">Tarjeta</option><option value="transferencia">Transferencia</option><option value="pse">PSE</option></select></label>}{kind === 'compra' && <label>Estado de la compra<select value={purchaseStatus} onChange={e => setPurchaseStatus(e.target.value === 'pendiente' ? 'pendiente' : 'recibida')}><option value="recibida">Recibida · suma existencias</option><option value="pendiente">Pendiente · no suma existencias</option></select></label>}<label className="wide-field">Producto<select value={productId} onChange={e => setProductId(e.target.value)} required={isAdjustment}><option value="">Selecciona un producto…</option>{products.filter(p => p.estado === 'activo').map(p => <option value={String(p.id_producto)} key={String(p.id_producto)}>{String(p.sku)} · {String(p.nombre)} (stock {String(p.stock_actual)})</option>)}</select></label><label>Cantidad<input type="number" min="1" step="1" value={qty} onChange={e => setQty(e.target.value)} required /></label>{isAdjustment && <label className="wide-field">Motivo<textarea rows={2} value={reason} onChange={e => setReason(e.target.value)} required minLength={3} placeholder="Describe el motivo del ajuste"/></label>}{!isAdjustment && <div className="add-line"><button type="button" className="button secondary" onClick={addItem} disabled={!product || Number(qty) < 1}>＋ Agregar producto</button>{product && <span>{money(unitPrice)} / unidad</span>}</div>}</div>{!isAdjustment && <div className="line-items">{items.length ? items.map((item, index) => <div className="line-item" key={`${item.product.id_producto}-${index}`}><div><strong>{String(item.product.nombre)}</strong><small>{item.qty} × {money(kind === 'compra' ? item.price : item.product.precio_venta)}</small></div>{kind === 'compra' && <label className="line-price">Costo unitario<input type="number" min="0" step="any" value={item.price} onChange={e => setItems(items.map((line, i) => i === index ? { ...line, price: Math.max(0, Number(e.target.value)) } : line))}/></label>}<b>{money(item.qty * Number(kind === 'compra' ? item.price : item.product.precio_venta))}</b><button type="button" onClick={() => setItems(items.filter((_, i) => i !== index))}>×</button></div>) : <div className="line-empty">Agrega productos para calcular el total.</div>}<div className="transaction-total"><span>Total estimado · IVA 0%</span><strong>{money(subtotal)}</strong></div></div>}{error && <div className="alert error">{error}</div>}<div className="modal-actions"><button className="button secondary" type="button" onClick={onClose}>Cancelar</button><button className="button primary" disabled={busy}>{busy ? 'Procesando…' : isAdjustment ? 'Guardar ajuste' : kind === 'venta' ? 'Confirmar venta' : 'Registrar compra'}</button></div></form></section></div>
}


export default App
