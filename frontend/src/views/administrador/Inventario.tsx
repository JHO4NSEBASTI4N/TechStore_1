import InventarioPage from '../shared/InventarioPage'
import type { ResourcePageProps } from '../shared/types'

/** Módulo Inventario: historial claro de movimientos y ajustes manuales. */
export const moduleKey = 'inventario' as const
export default function InventarioModule(props: ResourcePageProps) {
  return <InventarioPage
    movimientos={(props.movimientos ?? props.rows) as never}
    resumen={(props.inventarioResumen ?? null) as never}
    loading={props.loading}
    filtros={props.inventarioFiltros ?? { tipo: '', dias: '', producto: '' }}
    setFiltros={props.setInventarioFiltros ?? (() => undefined)}
    productos={props.inventarioProductos ?? []}
    onRegistrarAjuste={props.onRegistrarAjuste ?? (() => undefined)}
    onRefresh={props.onRefresh}
    canAdjust={Boolean(props.canAdjust)}
  />
}
