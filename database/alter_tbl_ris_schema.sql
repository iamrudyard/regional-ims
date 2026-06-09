-- Run on existing databases to align tbl_ris with the stock_id/cat_id schema.

SET @drop_fk_stock_no = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.KEY_COLUMN_USAGE
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND COLUMN_NAME = 'stock_no'
        AND REFERENCED_TABLE_NAME IS NOT NULL
    ),
    (
      SELECT CONCAT('ALTER TABLE tbl_ris DROP FOREIGN KEY ', CONSTRAINT_NAME)
      FROM information_schema.KEY_COLUMN_USAGE
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND COLUMN_NAME = 'stock_no'
        AND REFERENCED_TABLE_NAME IS NOT NULL
      LIMIT 1
    ),
    'SELECT 1'
  )
);

PREPARE stmt_drop_fk_stock_no FROM @drop_fk_stock_no;
EXECUTE stmt_drop_fk_stock_no;
DEALLOCATE PREPARE stmt_drop_fk_stock_no;

SET @drop_unique_ris_no = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.STATISTICS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND INDEX_NAME = 'ris_no'
        AND NON_UNIQUE = 0
    ),
    'ALTER TABLE tbl_ris DROP INDEX ris_no',
    'SELECT 1'
  )
);

PREPARE stmt_drop_unique_ris_no FROM @drop_unique_ris_no;
EXECUTE stmt_drop_unique_ris_no;
DEALLOCATE PREPARE stmt_drop_unique_ris_no;

SET @drop_category_fk = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.TABLE_CONSTRAINTS
      WHERE CONSTRAINT_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND CONSTRAINT_NAME = 'fk_tbl_ris_category'
    ),
    'ALTER TABLE tbl_ris DROP FOREIGN KEY fk_tbl_ris_category',
    'SELECT 1'
  )
);

PREPARE stmt_drop_category_fk FROM @drop_category_fk;
EXECUTE stmt_drop_category_fk;
DEALLOCATE PREPARE stmt_drop_category_fk;

SET @drop_stock_fk = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.TABLE_CONSTRAINTS
      WHERE CONSTRAINT_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND CONSTRAINT_NAME = 'fk_tbl_ris_stock'
    ),
    'ALTER TABLE tbl_ris DROP FOREIGN KEY fk_tbl_ris_stock',
    'SELECT 1'
  )
);

PREPARE stmt_drop_stock_fk FROM @drop_stock_fk;
EXECUTE stmt_drop_stock_fk;
DEALLOCATE PREPARE stmt_drop_stock_fk;

SET @add_stock_id_column = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND COLUMN_NAME = 'stock_id'
    ),
    'SELECT 1',
    'ALTER TABLE tbl_ris ADD COLUMN stock_id INT(11) DEFAULT NULL AFTER ris_no'
  )
);

PREPARE stmt_add_stock_id_column FROM @add_stock_id_column;
EXECUTE stmt_add_stock_id_column;
DEALLOCATE PREPARE stmt_add_stock_id_column;

SET @add_description_column = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND COLUMN_NAME = 'description'
    ),
    'SELECT 1',
    'ALTER TABLE tbl_ris ADD COLUMN description VARCHAR(255) DEFAULT NULL AFTER item_name'
  )
);

PREPARE stmt_add_description_column FROM @add_description_column;
EXECUTE stmt_add_description_column;
DEALLOCATE PREPARE stmt_add_description_column;

SET @add_cat_id_column = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND COLUMN_NAME = 'cat_id'
    ),
    'SELECT 1',
    'ALTER TABLE tbl_ris ADD COLUMN cat_id INT(11) DEFAULT NULL AFTER description'
  )
);

PREPARE stmt_add_cat_id_column FROM @add_cat_id_column;
EXECUTE stmt_add_cat_id_column;
DEALLOCATE PREPARE stmt_add_cat_id_column;

SET @sync_requested_qty = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND COLUMN_NAME = 'requested_qty'
        AND (COLUMN_TYPE <> 'decimal(12,2)' OR NUMERIC_SCALE <> 2)
    ),
    'ALTER TABLE tbl_ris MODIFY COLUMN requested_qty DECIMAL(12,2) DEFAULT NULL',
    'SELECT 1'
  )
);

PREPARE stmt_sync_requested_qty FROM @sync_requested_qty;
EXECUTE stmt_sync_requested_qty;
DEALLOCATE PREPARE stmt_sync_requested_qty;

SET @backfill_stock_id = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND COLUMN_NAME = 'stock_no'
    ),
    'UPDATE tbl_ris r LEFT JOIN tbl_control_stock_no s ON s.stock_no = r.stock_no SET r.stock_id = COALESCE(r.stock_id, s.stock_id) WHERE r.stock_id IS NULL AND r.stock_no IS NOT NULL',
    'SELECT 1'
  )
);

PREPARE stmt_backfill_stock_id FROM @backfill_stock_id;
EXECUTE stmt_backfill_stock_id;
DEALLOCATE PREPARE stmt_backfill_stock_id;

SET @backfill_description = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND COLUMN_NAME = 'description'
    ),
    'UPDATE tbl_ris r LEFT JOIN tbl_supplies s ON s.stock_id = r.stock_id SET r.description = COALESCE(r.description, s.description) WHERE r.description IS NULL',
    'SELECT 1'
  )
);

PREPARE stmt_backfill_description FROM @backfill_description;
EXECUTE stmt_backfill_description;
DEALLOCATE PREPARE stmt_backfill_description;

SET @backfill_cat_id = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND COLUMN_NAME = 'cat_id'
    ),
    'UPDATE tbl_ris r LEFT JOIN tbl_supplies s ON s.stock_id = r.stock_id SET r.cat_id = COALESCE(r.cat_id, s.category_id) WHERE r.cat_id IS NULL',
    'SELECT 1'
  )
);

PREPARE stmt_backfill_cat_id FROM @backfill_cat_id;
EXECUTE stmt_backfill_cat_id;
DEALLOCATE PREPARE stmt_backfill_cat_id;

SET @drop_stock_no_column = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND COLUMN_NAME = 'stock_no'
    ),
    'ALTER TABLE tbl_ris DROP COLUMN stock_no',
    'SELECT 1'
  )
);

PREPARE stmt_drop_stock_no_column FROM @drop_stock_no_column;
EXECUTE stmt_drop_stock_no_column;
DEALLOCATE PREPARE stmt_drop_stock_no_column;

SET @drop_category_column = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND COLUMN_NAME = 'category'
    ),
    'ALTER TABLE tbl_ris DROP COLUMN category',
    'SELECT 1'
  )
);

PREPARE stmt_drop_category_column FROM @drop_category_column;
EXECUTE stmt_drop_category_column;
DEALLOCATE PREPARE stmt_drop_category_column;

SET @add_category_index = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.STATISTICS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND INDEX_NAME = 'fk_tbl_ris_category'
    ),
    'SELECT 1',
    'ALTER TABLE tbl_ris ADD KEY fk_tbl_ris_category (cat_id)'
  )
);

PREPARE stmt_add_category_index FROM @add_category_index;
EXECUTE stmt_add_category_index;
DEALLOCATE PREPARE stmt_add_category_index;

SET @add_stock_index = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.STATISTICS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND INDEX_NAME = 'fk_tbl_ris_stock'
    ),
    'SELECT 1',
    'ALTER TABLE tbl_ris ADD KEY fk_tbl_ris_stock (stock_id)'
  )
);

PREPARE stmt_add_stock_index FROM @add_stock_index;
EXECUTE stmt_add_stock_index;
DEALLOCATE PREPARE stmt_add_stock_index;

SET @add_category_fk = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.TABLE_CONSTRAINTS
      WHERE CONSTRAINT_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND CONSTRAINT_NAME = 'fk_tbl_ris_category'
    ),
    'SELECT 1',
    'ALTER TABLE tbl_ris ADD CONSTRAINT fk_tbl_ris_category FOREIGN KEY (cat_id) REFERENCES tbl_category_code (cat_id) ON DELETE SET NULL'
  )
);

PREPARE stmt_add_category_fk FROM @add_category_fk;
EXECUTE stmt_add_category_fk;
DEALLOCATE PREPARE stmt_add_category_fk;

SET @add_stock_fk = (
  SELECT IF(
    EXISTS (
      SELECT 1
      FROM information_schema.TABLE_CONSTRAINTS
      WHERE CONSTRAINT_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_ris'
        AND CONSTRAINT_NAME = 'fk_tbl_ris_stock'
    ),
    'SELECT 1',
    'ALTER TABLE tbl_ris ADD CONSTRAINT fk_tbl_ris_stock FOREIGN KEY (stock_id) REFERENCES tbl_control_stock_no (stock_id)'
  )
);

PREPARE stmt_add_stock_fk FROM @add_stock_fk;
EXECUTE stmt_add_stock_fk;
DEALLOCATE PREPARE stmt_add_stock_fk;
