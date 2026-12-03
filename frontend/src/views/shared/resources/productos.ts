import type { Resource } from '../types'

/**
 * Formulario de productos.
 * - El stock no aparece: lo controla únicamente el módulo Inventario.
 * - El precio de venta no se digita: se calcula en el formulario (y en el
 *   backend) a partir del precio de compra y el porcentaje de ganancia.
 */
const resource: Resource = {
  title: 'Productos',
  endpoint: '/productos/',
  id: 'id_producto',
  search: 'buscar',
  createRole: ['administrador'],
  deactivate: '/productos/{id}/desactivar',
  columns: [
    { key: 'sku', label: 'SKU' },
    { key: 'nombre', label: 'Producto' },
    { key: 'marca', label: 'Marca' },
    { key: 'categoria_nombre', label: 'Categoría' },
    { key: 'proveedor_nombre', label: 'Proveedor' },
    { key: 'precio_compra', label: 'Compra', format: 'money' },
    { key: 'precio_venta', label: 'Venta', format: 'money' },
    { key: 'stock_actual', label: 'Existencias' },
    { key: 'estado', label: 'Estado', format: 'status' },
  ],
  fields: [
    { name: 'id_categoria', label: 'Categoría', type: 'select', required: true },
    { name: 'id_proveedor', label: 'Proveedor', type: 'select', required: true },
    { name: 'sku', label: 'Código SKU', required: true, placeholder: 'Ej: PER-MOU-011' },
    { name: 'nombre', label: 'Nombre del producto', required: true, placeholder: 'Ej: Mouse inalambrico' },
    { name: 'marca', label: 'Marca', required: true, placeholder: 'Ej: Logitech' },
    { name: 'descripcion', label: 'Descripción', wide: true },
    { name: 'precio_compra', label: 'Precio de compra', type: 'number', required: true },
    { name: 'stock_minimo', label: 'Stock mínimo (para alertas)', type: 'number' },
    { name: 'estado', label: 'Estado', type: 'select', options: [{ value: 'activo', label: 'Activo' }, { value: 'inactivo', label: 'Inactivo' }], hideOnEdit: false },
  ],
}

export default resource
