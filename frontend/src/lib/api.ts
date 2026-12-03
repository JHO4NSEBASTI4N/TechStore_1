const API_ROOT = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
const API_PREFIX = `${API_ROOT}/api/v1`

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

function errorDetail(payload: unknown, status: number): string {
  if (typeof payload === 'string' && payload.trim()) return payload
  if (typeof payload === 'object' && payload !== null && 'detail' in payload) {
    const detail = (payload as { detail: unknown }).detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      const messages = detail.map(item => {
        if (typeof item === 'string') return item
        if (typeof item === 'object' && item !== null && 'msg' in item) {
          return String((item as { msg: unknown }).msg)
        }
        return JSON.stringify(item)
      })
      return messages.join(' | ')
    }
    return JSON.stringify(detail)
  }
  return `Error HTTP ${status}`
}

function networkError(error: unknown): never {
  if (error instanceof ApiError) throw error
  throw new ApiError('No se pudo conectar con la API. Verifica que el backend esté encendido y que VITE_API_URL sea correcta.', 0)
}

export type RequestOptions = {
  method?: string
  body?: unknown
  token?: string | null
  query?: Record<string, string | number | boolean | undefined | null>
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const url = new URL(`${API_PREFIX}${path.startsWith('/') ? path : `/${path}`}`)
  for (const [key, value] of Object.entries(options.query ?? {})) {
    if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, String(value))
  }
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  if (options.token) headers.Authorization = `Bearer ${options.token}`
  let response: Response
  try {
    response = await fetch(url, {
      method: options.method ?? 'GET',
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    })
  } catch (error) {
    networkError(error)
  }
  if (response.status === 204) return undefined as T
  const text = await response.text()
  let payload: unknown = null
  try { payload = text ? JSON.parse(text) : null } catch { payload = text }
  if (!response.ok) {
    throw new ApiError(errorDetail(payload, response.status), response.status)
  }
  return payload as T
}

export async function apiDownload(
  path: string,
  options: RequestOptions = {},
  fallbackFilename = 'reporte',
): Promise<string> {
  const url = new URL(`${API_PREFIX}${path.startsWith('/') ? path : `/${path}`}`)
  for (const [key, value] of Object.entries(options.query ?? {})) {
    if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, String(value))
  }
  const headers: Record<string, string> = {}
  if (options.token) headers.Authorization = `Bearer ${options.token}`
  let response: Response
  try {
    response = await fetch(url, {
      method: options.method ?? 'GET',
      headers,
    })
  } catch (error) {
    networkError(error)
  }
  if (!response.ok) {
    const text = await response.text()
    let detail = `Error HTTP ${response.status}`
    try {
      const parsed = text ? (JSON.parse(text) as { detail?: unknown }) : null
      if (parsed && typeof parsed === 'object' && 'detail' in parsed) detail = String(parsed.detail)
      else if (text) detail = text
    } catch {
      if (text) detail = text
    }
    throw new ApiError(detail, response.status)
  }
  const disposition = response.headers.get('content-disposition') ?? ''
  const match = disposition.match(/filename="?([^"]+)"?/i)
  const filename = match?.[1] || fallbackFilename
  const blob = await response.blob()
  const objectUrl = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
  return filename
}

export type User = {
  id_usuario: number
  nombre: string
  apellido: string
  email: string
  rol: 'administrador' | 'vendedor' | 'bodeguero'
  estado: string
}

export type LoginResponse = { access_token: string; token_type: string; usuario: User }
export const money = (value: unknown) => new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 }).format(Number(value ?? 0))
export const dateTime = (value: unknown) => value ? new Date(String(value)).toLocaleString('es-CO', { dateStyle: 'medium', timeStyle: 'short' }) : '—'
export const pretty = (value: unknown) => {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'boolean') return value ? 'Sí' : 'No'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}
