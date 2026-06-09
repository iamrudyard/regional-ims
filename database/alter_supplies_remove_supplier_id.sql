USE ims_db;

-- Run on existing databases where tbl_supplies still has supplier_id
-- or when the application has been updated to no longer store suppliers on supplies rows.

SET @drop_supply_fk = (
  SELECT IF(
    EXISTS(
      SELECT 1
      FROM information_schema.TABLE_CONSTRAINTS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_supplies'
        AND CONSTRAINT_NAME = 'fk_tbl_supplies_cat_id'
        AND CONSTRAINT_TYPE = 'FOREIGN KEY'
    ),
    'ALTER TABLE tbl_supplies DROP FOREIGN KEY fk_tbl_supplies_cat_id',
    'SELECT 1'
  )
);
PREPARE stmt_drop_supply_fk FROM @drop_supply_fk;
EXECUTE stmt_drop_supply_fk;
DEALLOCATE PREPARE stmt_drop_supply_fk;

SET @drop_supplier_id = (
  SELECT IF(
    EXISTS(
      SELECT 1
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'tbl_supplies'
        AND COLUMN_NAME = 'supplier_id'
    ),
    'ALTER TABLE tbl_supplies DROP COLUMN supplier_id',
    'SELECT 1'
  )
);
PREPARE stmt_drop_supplier_id FROM @drop_supplier_id;
EXECUTE stmt_drop_supplier_id;
DEALLOCATE PREPARE stmt_drop_supplier_id;
