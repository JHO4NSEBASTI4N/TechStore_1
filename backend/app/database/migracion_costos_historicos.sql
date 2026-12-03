-- Migración para bases TechStore creadas antes de agregar costos históricos.
-- Es idempotente: solo agrega las columnas si aún no existen.
USE techstore_db;

SET @existe = (
    SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'detalle_compras'
      AND COLUMN_NAME = 'costo_unitario'
);
SET @sql = IF(
    @existe = 0,
    'ALTER TABLE detalle_compras ADD COLUMN costo_unitario DECIMAL(12,2) NOT NULL DEFAULT 0.00 AFTER precio_unitario, ADD CONSTRAINT chk_detalle_compras_costo CHECK (costo_unitario >= 0)',
    'SELECT "detalle_compras.costo_unitario ya existe"'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @existe = (
    SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'detalle_ventas'
      AND COLUMN_NAME = 'costo_unitario'
);
SET @sql = IF(
    @existe = 0,
    'ALTER TABLE detalle_ventas ADD COLUMN costo_unitario DECIMAL(12,2) NOT NULL DEFAULT 0.00 AFTER precio_unitario, ADD CONSTRAINT chk_detalle_ventas_costo CHECK (costo_unitario >= 0)',
    'SELECT "detalle_ventas.costo_unitario ya existe"'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- Backfill para registros creados antes de esta migración (aproxima el costo
-- histórico con el costo actual; las nuevas operaciones ya lo guardan exacto).
UPDATE detalle_ventas dv
JOIN productos p ON p.id_producto = dv.id_producto
SET dv.costo_unitario = p.precio_compra
WHERE dv.costo_unitario = 0;

UPDATE detalle_compras dc
SET dc.costo_unitario = dc.precio_unitario
WHERE dc.costo_unitario = 0;

-- ============================================================================
-- Proveedor asociado al producto (RF-03 de la guía y modelo documentado).
-- Es idempotente y conserva la relación histórica cuando existe una compra.
-- ============================================================================
SET @existe = (
    SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'productos'
      AND COLUMN_NAME = 'id_proveedor'
);
SET @sql = IF(
    @existe = 0,
    'ALTER TABLE productos ADD COLUMN id_proveedor INT UNSIGNED NULL AFTER id_categoria',
    'SELECT "productos.id_proveedor ya existe"'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- Proveedor de respaldo claramente identificado para productos que no tienen
-- compras de las cuales deducir una relación. Debe reasignarse desde el catálogo.
INSERT INTO proveedores (nit, razon_social, nombre_contacto, email, ciudad, estado)
SELECT 'MIGRACION-SIN-PROVEEDOR', 'PROVEEDOR POR ASIGNAR (MIGRACION)',
       'Revisar y reasignar', NULL, NULL, 'activo'
WHERE NOT EXISTS (
    SELECT 1 FROM proveedores WHERE nit = 'MIGRACION-SIN-PROVEEDOR'
);

-- Primero se usa el proveedor de la compra más reciente del producto.
-- Así, al agregar la columna por primera vez, la evidencia histórica tiene
-- prioridad sobre las asignaciones semilla. Si el administrador ya asignó un
-- proveedor manualmente (la columna ya existía y el valor no es NULL), se
-- conserva esa decisión.
UPDATE productos p
JOIN (
    SELECT dc.id_producto, c.id_proveedor
    FROM detalle_compras dc
    JOIN compras c ON c.id_compra = dc.id_compra
    JOIN (
        SELECT dc2.id_producto, MAX(c2.fecha_compra) AS ultima_fecha
        FROM detalle_compras dc2
        JOIN compras c2 ON c2.id_compra = dc2.id_compra
        GROUP BY dc2.id_producto
    ) ult ON ult.id_producto = dc.id_producto
    JOIN compras c3 ON c3.id_compra = dc.id_compra
        AND c3.fecha_compra = ult.ultima_fecha
    WHERE c.id_compra = c3.id_compra
    GROUP BY dc.id_producto, c.id_proveedor
) relacion ON relacion.id_producto = p.id_producto
SET p.id_proveedor = relacion.id_proveedor
WHERE p.id_proveedor IS NULL;

-- Datos semilla del script original que no tengan compras históricas: se
-- restauran los NIT con los que fueron creados.
UPDATE productos p
JOIN proveedores pr ON pr.nit = CASE p.sku
    WHEN 'POR-LEN-001' THEN '900123456-1'
    WHEN 'PER-MOU-002' THEN '900123456-1'
    WHEN 'PER-TEC-003' THEN '900123456-1'
    WHEN 'MON-SAM-004' THEN '900123456-1'
    WHEN 'ALM-SSD-005' THEN '900987654-2'
    WHEN 'PER-MOU-006' THEN '900123456-1'
    WHEN 'PER-AUD-007' THEN '900987654-2'
    WHEN 'POR-HP-008'  THEN '900987654-2'
    WHEN 'CEL-XIA-009' THEN '901555333-3'
    WHEN 'ALM-USB-010' THEN '900987654-2'
    ELSE NULL
END
SET p.id_proveedor = pr.id_proveedor
WHERE p.id_proveedor IS NULL;

UPDATE productos p
JOIN proveedores pr ON pr.nit = 'MIGRACION-SIN-PROVEEDOR'
SET p.id_proveedor = pr.id_proveedor
WHERE p.id_proveedor IS NULL;

SET @sql = IF(
    (SELECT IS_NULLABLE FROM information_schema.COLUMNS
     WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'productos'
       AND COLUMN_NAME = 'id_proveedor') = 'YES',
    'ALTER TABLE productos MODIFY id_proveedor INT UNSIGNED NOT NULL',
    'SELECT "productos.id_proveedor ya es obligatorio"'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @existe = (
    SELECT COUNT(*) FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'productos'
      AND INDEX_NAME = 'idx_productos_proveedor'
);
SET @sql = IF(
    @existe = 0,
    'ALTER TABLE productos ADD KEY idx_productos_proveedor (id_proveedor)',
    'SELECT "idx_productos_proveedor ya existe"'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @existe = (
    SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'productos'
      AND CONSTRAINT_NAME = 'fk_productos_proveedor'
);
SET @sql = IF(
    @existe = 0,
    'ALTER TABLE productos ADD CONSTRAINT fk_productos_proveedor FOREIGN KEY (id_proveedor) REFERENCES proveedores (id_proveedor) ON UPDATE CASCADE',
    'SELECT "fk_productos_proveedor ya existe"'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
