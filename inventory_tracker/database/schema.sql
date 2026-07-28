PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    employee_id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    department TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'supervisor', 'user')),
    password_hash TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    must_change_password INTEGER NOT NULL DEFAULT 1 CHECK (must_change_password IN (0, 1)),
    created_by TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    modified_by TEXT NOT NULL,
    modified_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS locations (
    location_code TEXT PRIMARY KEY,
    location_name TEXT NOT NULL UNIQUE,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_by TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    modified_by TEXT NOT NULL,
    modified_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS items (
    sku TEXT PRIMARY KEY,
    item_name TEXT NOT NULL,
    category TEXT NOT NULL,
    unit_of_measure TEXT NOT NULL,
    unit_cost_cents INTEGER NOT NULL CHECK (unit_cost_cents >= 0),
    minimum_stock INTEGER NOT NULL CHECK (minimum_stock >= 0),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_by TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    modified_by TEXT NOT NULL,
    modified_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS inventory_balances (
    sku TEXT NOT NULL,
    location_code TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity >= 0),
    modified_by TEXT NOT NULL,
    modified_at_utc TEXT NOT NULL,
    PRIMARY KEY (sku, location_code),
    FOREIGN KEY (sku) REFERENCES items(sku),
    FOREIGN KEY (location_code) REFERENCES locations(location_code)
);

CREATE TABLE IF NOT EXISTS inventory_movements (
    movement_id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_no TEXT NOT NULL UNIQUE,
    occurred_at_utc TEXT NOT NULL,
    employee_id TEXT NOT NULL,
    department TEXT NOT NULL,
    movement_type TEXT NOT NULL
        CHECK (movement_type IN ('TAKE', 'RETURN', 'ADD', 'TRANSFER', 'ADJUSTMENT', 'REVERSAL')),
    sku TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    from_location TEXT,
    to_location TEXT,
    balance_before INTEGER NOT NULL CHECK (balance_before >= 0),
    balance_after INTEGER NOT NULL CHECK (balance_after >= 0),
    remarks TEXT,
    reversal_of_movement_id INTEGER UNIQUE,
    created_by TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    CHECK (from_location IS NOT NULL OR to_location IS NOT NULL),
    FOREIGN KEY (employee_id) REFERENCES users(employee_id),
    FOREIGN KEY (sku) REFERENCES items(sku),
    FOREIGN KEY (from_location) REFERENCES locations(location_code),
    FOREIGN KEY (to_location) REFERENCES locations(location_code),
    FOREIGN KEY (reversal_of_movement_id) REFERENCES inventory_movements(movement_id)
);

CREATE TABLE IF NOT EXISTS audit_events (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT,
    employee_id TEXT,
    details_json TEXT NOT NULL DEFAULT '{}',
    occurred_at_utc TEXT NOT NULL,
    FOREIGN KEY (employee_id) REFERENCES users(employee_id)
);

CREATE TABLE IF NOT EXISTS login_history (
    login_id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id TEXT,
    was_successful INTEGER NOT NULL CHECK (was_successful IN (0, 1)),
    ip_address TEXT,
    occurred_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS adjustment_requests (
    request_id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_no TEXT NOT NULL UNIQUE,
    requested_at_utc TEXT NOT NULL,
    requested_by TEXT NOT NULL,
    sku TEXT NOT NULL,
    location_code TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('INCREASE', 'DECREASE')),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED')),
    reviewed_by TEXT,
    reviewed_at_utc TEXT,
    review_remarks TEXT,
    movement_id INTEGER,
    FOREIGN KEY (requested_by) REFERENCES users(employee_id),
    FOREIGN KEY (reviewed_by) REFERENCES users(employee_id),
    FOREIGN KEY (sku) REFERENCES items(sku),
    FOREIGN KEY (location_code) REFERENCES locations(location_code),
    FOREIGN KEY (movement_id) REFERENCES inventory_movements(movement_id)
);

CREATE INDEX IF NOT EXISTS idx_movements_occurred ON inventory_movements(occurred_at_utc);
CREATE INDEX IF NOT EXISTS idx_movements_employee ON inventory_movements(employee_id);
CREATE INDEX IF NOT EXISTS idx_movements_sku ON inventory_movements(sku);
CREATE INDEX IF NOT EXISTS idx_movements_from_location ON inventory_movements(from_location);
CREATE INDEX IF NOT EXISTS idx_movements_to_location ON inventory_movements(to_location);
CREATE INDEX IF NOT EXISTS idx_adjustment_status
    ON adjustment_requests(status, requested_at_utc);

CREATE TRIGGER IF NOT EXISTS prevent_movement_update
BEFORE UPDATE ON inventory_movements
BEGIN
    SELECT RAISE(ABORT, 'Movement history is immutable; create a reversal transaction');
END;

CREATE TRIGGER IF NOT EXISTS prevent_movement_delete
BEFORE DELETE ON inventory_movements
BEGIN
    SELECT RAISE(ABORT, 'Movement history cannot be deleted');
END;
