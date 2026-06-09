USE ims_db;

-- Run once on an existing database to align property sets/components
-- and incoming receive-log ownership with the updated application code.

ALTER TABLE tbl_supplies_received_logs
  ADD COLUMN user_id INT(11) DEFAULT NULL AFTER po_id,
  ADD KEY idx_receive_user_id (user_id),
  ADD CONSTRAINT fk_receive_logs_user_id
    FOREIGN KEY (user_id) REFERENCES tbl_user (user_id)
    ON DELETE SET NULL
    ON UPDATE CASCADE;

ALTER TABLE tbl_property
  ADD COLUMN parent_property_id INT(11) DEFAULT NULL AFTER property_no,
  ADD KEY idx_property_parent (parent_property_id),
  ADD CONSTRAINT fk_tbl_property_parent_property_id
    FOREIGN KEY (parent_property_id) REFERENCES tbl_property (property_id)
    ON DELETE SET NULL
    ON UPDATE CASCADE;

ALTER TABLE tbl_property_movements
  ADD COLUMN parent_property_id INT(11) DEFAULT NULL AFTER property_id,
  ADD KEY idx_property_movement_parent_property_id (parent_property_id),
  ADD CONSTRAINT fk_property_movements_parent_property_id
    FOREIGN KEY (parent_property_id) REFERENCES tbl_property (property_id)
    ON DELETE SET NULL
    ON UPDATE CASCADE;

-- Optional backfill rule:
-- Leave parent_property_id as NULL for standalone property items.
-- For set components, update tbl_property.parent_property_id to the set's
-- parent property_id, then mirror that relationship in tbl_property_movements.
