ALTER TABLE tbl_supplies_received_logs
  DROP COLUMN amount,
  ADD COLUMN po_qty INT(11) NOT NULL DEFAULT 0 AFTER item_name,
  ADD COLUMN po_unit VARCHAR(50) DEFAULT NULL AFTER po_qty,
  ADD COLUMN conversion_factor INT(11) NOT NULL DEFAULT 1 AFTER po_unit,
  ADD COLUMN po_unit_price DECIMAL(12,2) DEFAULT 0.00 AFTER unit_price;
