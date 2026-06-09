USE ims_db;

-- Run on existing databases that still have supplier_id in tbl_supplies_received_logs.
-- The current application schema uses po_id + tbl_po_number for supplier lookup instead.

ALTER TABLE tbl_supplies_received_logs
  DROP COLUMN supplier_id;
