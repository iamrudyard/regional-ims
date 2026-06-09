-- Run on existing databases to add tbl_supplies.stock_id and its foreign key.

SET @add_stock_id_column = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_supplies'
        AND COLUMN_NAME = 'stock_id'
    ),
    'SELECT 1',
    'ALTER TABLE tbl_supplies ADD COLUMN stock_id INT(11) DEFAULT NULL AFTER category_id'
  )
);

PREPARE stmt_add_stock_id_column FROM @add_stock_id_column;
EXECUTE stmt_add_stock_id_column;
DEALLOCATE PREPARE stmt_add_stock_id_column;

SET @add_stock_id_index = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.STATISTICS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_supplies'
        AND INDEX_NAME = 'stock_id'
    ),
    'SELECT 1',
    'ALTER TABLE tbl_supplies ADD KEY stock_id (stock_id)'
  )
);

PREPARE stmt_add_stock_id_index FROM @add_stock_id_index;
EXECUTE stmt_add_stock_id_index;
DEALLOCATE PREPARE stmt_add_stock_id_index;

SET @add_stock_id_fk = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.TABLE_CONSTRAINTS
      WHERE CONSTRAINT_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_supplies'
        AND CONSTRAINT_NAME = 'fk_tbl_supplies_stock_id'
    ),
    'SELECT 1',
    'ALTER TABLE tbl_supplies ADD CONSTRAINT fk_tbl_supplies_stock_id FOREIGN KEY (stock_id) REFERENCES tbl_control_stock_no (stock_id) ON UPDATE SET NULL'
  )
);

PREPARE stmt_add_stock_id_fk FROM @add_stock_id_fk;
EXECUTE stmt_add_stock_id_fk;
DEALLOCATE PREPARE stmt_add_stock_id_fk;
