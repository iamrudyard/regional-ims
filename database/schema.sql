CREATE DATABASE IF NOT EXISTS ims_db;
USE ims_db;

CREATE TABLE IF NOT EXISTS tbl_user (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('Admin', 'User') DEFAULT 'User',
    position VARCHAR(100),
    status ENUM('Active', 'Inactive') DEFAULT 'Active',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tbl_office_code (
    id INT AUTO_INCREMENT PRIMARY KEY,
    office_fou VARCHAR(100) NOT NULL,
    description TEXT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tbl_employee (
    employee_id INT AUTO_INCREMENT PRIMARY KEY,
    employee_no VARCHAR(50) UNIQUE,
    full_name VARCHAR(150) NOT NULL,
    office_id INT,
    position VARCHAR(100),
    status ENUM('Active','Inactive') DEFAULT 'Active',
    contact_no VARCHAR(50),
    address TEXT,
    image_path VARCHAR(255),
    emp_status VARCHAR(50),
    FOREIGN KEY (office_id) REFERENCES tbl_office_code(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tbl_category_code (
    cat_id INT AUTO_INCREMENT PRIMARY KEY,
    cat_code VARCHAR(50) NOT NULL,
    cat_name VARCHAR(150) NOT NULL,
    tooltip VARCHAR(255) DEFAULT NULL,
    INDEX idx_category_code (cat_code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tbl_control_stock_no (
    stock_id INT AUTO_INCREMENT PRIMARY KEY,
    stock_no VARCHAR(50) NOT NULL,
    item_name VARCHAR(150) NOT NULL,
    unit VARCHAR(50),
    INDEX idx_stock_no (stock_no)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tbl_supplies (
    supply_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id VARCHAR(50) NOT NULL,
    item_name VARCHAR(150) NOT NULL,
    category_id INT,
    qty INT(6) DEFAULT 0,
    unit VARCHAR(50),
    price DECIMAL(12,2),
    invoice_no VARCHAR(50),
    supplier_id INT,
    date_received DATE,
    created_at DATE NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    FOREIGN KEY (category_id) REFERENCES tbl_category_code(cat_id),
    INDEX idx_supply_item_name (item_name),
    INDEX idx_supply_category (category_id),
    INDEX idx_supply_date_received (date_received)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tbl_supplies_received_logs (
    log_id INT AUTO_INCREMENT PRIMARY KEY,
    supply_id INT(11) DEFAULT NULL,
    property_id INT(11) DEFAULT NULL,
    po_no VARCHAR(50),
    invoice_no VARCHAR(50) DEFAULT NULL,
    qty_received INT(6),
    unit VARCHAR(50),
    price DECIMAL(12,2),
    date_received DATETIME,
    supplier_id INT(11),
    stock_id INT(11),
    received_by INT,
    item_type ENUM('Consumable','Property'),
    CONSTRAINT `fk_tbl_received_logs_supply_id`
    FOREIGN KEY (`supply_id`) REFERENCES `tbl_supplies` (`supply_id`) ON DELETE SET NULL,
    CONSTRAINT `fk_tbl_received_logs_property_id`
    FOREIGN KEY (`property_id`) REFERENCES `tbl_property` (`property_id`) ON DELETE SET NULL,
    CONSTRAINT `fk_tbl_received_logs_received_by`
    FOREIGN KEY (`received_by`) REFERENCES `tbl_user` (`user_id`) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tbl_supplies_delete_logs (
    delete_id INT AUTO_INCREMENT PRIMARY KEY,
    supply_id INT,
    deleted_by INT,
    reason TEXT,
    deleted_date DATETIME,
    FOREIGN KEY (supply_id) REFERENCES tbl_supplies(supply_id) ON DELETE SET NULL,
    FOREIGN KEY (deleted_by) REFERENCES tbl_user(user_id) ON DELETE SET NULL,
    INDEX idx_delete_logs_date (deleted_date)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tbl_property_incoming (
    incoming_id INT AUTO_INCREMENT PRIMARY KEY,
    property_no VARCHAR(50) UNIQUE,
    stock_no VARCHAR(50) NOT NULL,
    item_name VARCHAR(150) NOT NULL,
    category_id INT,
    description TEXT,
    qty iNT(6) DEFAULT 1,
    unit VARCHAR(50),
    purchase_value DECIMAL(12,2),
    serial_no VARCHAR(100),
    invoice_no VARCHAR(50),
    po_no VARCHAR(50),
    supplier_id INT,
    received_by INT,
    received_date DATETIME,
    date_purchased DATE,
    item_status ENUM('New','Pending','Accepted','Rejected') DEFAULT 'New',
    FOREIGN KEY (category_id) REFERENCES tbl_category_code(cat_id),
    FOREIGN KEY (received_by) REFERENCES tbl_user(user_id),
    INDEX idx_property_incoming_no (property_no),
    INDEX idx_property_incoming_date (received_date)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tbl_property (
    property_id INT(11) NOT NULL AUTO_INCREMENT,
    property_no VARCHAR(50) DEFAULT NULL,
    stock_no VARCHAR(50) NOT NULL,
    category_id INT(11) DEFAULT NULL,
    description VARCHAR(255) DEFAULT NULL,
    qty INT(6) DEFAULT 1,
    unit VARCHAR(50) DEFAULT NULL,
    purchase_value DECIMAL(12,2) DEFAULT NULL,
    serial_no VARCHAR(100) DEFAULT NULL,
    employee_id INT(11) DEFAULT NULL,
    office_id INT(11) DEFAULT NULL,
    date_purchased DATE DEFAULT NULL,
    item_condition ENUM('Serviceable','Unserviceable') DEFAULT 'Serviceable',
    item_status ENUM('Available','Assigned','Transferred','Returned','For Repair','Disposed','Lost') NOT NULL DEFAULT 'Available',
    invoice_no VARCHAR(50) DEFAULT NULL,
    po_no VARCHAR(50) DEFAULT NULL,
    item_name VARCHAR(150) DEFAULT NULL,
    parent_property_id INT(11) DEFAULT NULL,
    PRIMARY KEY (property_id),
    UNIQUE KEY property_no (property_no),
    KEY idx_property_no (property_no),
    KEY idx_property_employee (employee_id),
    KEY idx_property_condition (item_condition),
    KEY fk_tbl_property_parent_property_id (parent_property_id),
    KEY fk_tbl_property_category (category_id),
    KEY fk_tbl_property_office (office_id),
    CONSTRAINT fk_bl_property_employee FOREIGN KEY (employee_id) REFERENCES tbl_employee (employee_id) ON DELETE SET NULL,
    CONSTRAINT fk_tbl_property_category FOREIGN KEY (category_id) REFERENCES tbl_category_code (cat_id),
    CONSTRAINT fk_tbl_property_office FOREIGN KEY (office_id) REFERENCES tbl_office_code (id) ON DELETE SET NULL,
    CONSTRAINT fk_tbl_property_parent_property_id FOREIGN KEY (parent_property_id) REFERENCES tbl_property (property_id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tbl_property_logs (
    log_id INT AUTO_INCREMENT PRIMARY KEY,
    property_id INT,
    action_type ENUM('Received','Assigned','Transferred','Returned','Disposed'),
    from_employee_id INT,
    to_employee_id INT,
    date_action DATETIME,
    remarks TEXT,
    FOREIGN KEY (property_id) REFERENCES tbl_property(property_id) ON DELETE CASCADE,
    FOREIGN KEY (from_employee_id) REFERENCES tbl_employee(employee_id) ON DELETE SET NULL,
    FOREIGN KEY (to_employee_id) REFERENCES tbl_employee(employee_id) ON DELETE SET NULL,
    INDEX idx_property_logs_date (date_action)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tbl_ris (
    ris_id INT AUTO_INCREMENT PRIMARY KEY,
    ris_no VARCHAR(50),
    stock_id INT(11),
    item_name VARCHAR(150) NOT NULL,
    description VARCHAR(255),
    cat_id INT(11),
    requested_qty DECIMAL(12,2),
    unit VARCHAR(50),
    amount DECIMAL(12,2),
    employee_id INT,
    office_id INT,
    date_requested DATETIME,
    released_by INT,
    CONSTRAINT fk_tbl_ris_category FOREIGN KEY (cat_id) REFERENCES tbl_category_code(cat_id) ON DELETE SET NULL,
    CONSTRAINT fk_tbl_ris_employeee_id FOREIGN KEY (employee_id) REFERENCES tbl_employee(employee_id) ON DELETE SET NULL,
    CONSTRAINT fk_tbl_ris_office_id FOREIGN KEY (office_id) REFERENCES tbl_office_code(id) ON DELETE SET NULL,
    CONSTRAINT fk_tbl_ris_released_by FOREIGN KEY (released_by) REFERENCES tbl_user(user_id) ON DELETE SET NULL,
    CONSTRAINT fk_tbl_ris_stock FOREIGN KEY (stock_id) REFERENCES tbl_control_stock_no(stock_id),
    INDEX fk_tbl_ris_category (cat_id),
    INDEX fk_tbl_ris_stock (stock_id),
    INDEX employee_id (employee_id),
    INDEX office_id (office_id),
    INDEX released_by (released_by),
    INDEX idx_ris_no (ris_no),
    INDEX idx_ris_date (date_requested)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tbl_ptr (
    ptr_id INT AUTO_INCREMENT PRIMARY KEY,
    property_id INT,
    transfer_type ENUM('Transfer','Donation','Borrow'),
    fund_cluster VARCHAR(50),
    source VARCHAR(100),
    transfer_to VARCHAR(150),
    date_acquired DATE,
    qty INT(6),
    unit VARCHAR(50),
    amount DECIMAL(12,2),
    transfer_reason TEXT,
    released_by INT,
    received_by INT,
    date_transfer DATETIME,
    serial_no VARCHAR(100),
    FOREIGN KEY (property_id) REFERENCES tbl_property(property_id) ON DELETE SET NULL,
    FOREIGN KEY (released_by) REFERENCES tbl_user(user_id) ON DELETE SET NULL,
    FOREIGN KEY (received_by) REFERENCES tbl_employee(employee_id) ON DELETE SET NULL,
    INDEX idx_ptr_date (date_transfer)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS user_activity_log (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    action VARCHAR(100) NOT NULL,
    object_type VARCHAR(100),
    object_id VARCHAR(100),
    details TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES tbl_user(user_id) ON DELETE SET NULL,
    INDEX idx_activity_user (user_id),
    INDEX idx_activity_created_at (created_at)
) ENGINE=InnoDB;

-- View for Purchase Orders excluding specific types
CREATE OR REPLACE VIEW `ims_db`.`views_purchase_order` AS
SELECT
    o.`PO_No` AS `PO_No`,
    o.`Date` AS `Date`,
    i.`Article_and_Services` AS `Description`,
    i.`Quantity` AS `Quantity`,
    i.`Unit` AS `Unit`,
    i.`Price` AS `Price`,
    i.`Amount` AS `Amount`,
    o.`Mode_of_Procurement` AS `Mode_of_Procurement`,
    o.`Bidder_Name` AS `Bidder_Name`,
    o.`Place_Of_Delivery` AS `Place_Of_Delivery`,
    o.`Date_of_Delivery` AS `Date_of_Delivery`,
    o.`Type` AS `Type`
FROM `region39_ptrack`.`purchase_order` o
LEFT JOIN `region39_ptrack`.`purchase_order_item` i
    ON o.`PO_No` = i.`PO_No`
WHERE o.`Type` NOT IN (
    'Lease of Venue',
    'Accomodation',
    'Rental',
    'Services',
    'Meals',
    'Printing'
);
