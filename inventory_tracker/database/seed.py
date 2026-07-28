"""Deterministic, realistic seed data for local development."""

from datetime import datetime, timedelta, timezone
import random
import sqlite3

from passlib.hash import bcrypt


SYSTEM_USER = "SYSTEM"
SEED = 20260728

LOCATIONS = (
    ("WH-A", "Main Warehouse"),
    ("WH-B", "Secondary Warehouse"),
    ("RETURNS", "Returns Area"),
    ("PACKING", "Packing Area"),
    ("PRODUCTION", "Production Store"),
)

CATEGORIES = {
    "Safety": ("Safety Helmet", "Nitrile Gloves", "Safety Goggles", "Hi-Vis Vest"),
    "Packaging": ("Carton Box", "Bubble Wrap", "Packing Tape", "Stretch Film"),
    "Tools": ("Cordless Drill", "Screwdriver Set", "Adjustable Wrench", "Utility Knife"),
    "Electrical": ("Extension Cable", "LED Work Light", "Cable Tie", "Circuit Breaker"),
    "Maintenance": ("Lubricant Spray", "Cleaning Cloth", "Industrial Cleaner", "Grease Cartridge"),
}

FIRST_NAMES = (
    "Aiman", "Aisha", "Amir", "Daniel", "Farah", "Hafiz", "Izzah", "Jason",
    "Kavitha", "Mei Ling", "Nadia", "Pravin", "Rizal", "Sarah", "Wei Jian",
)
LAST_NAMES = (
    "Abdullah", "Ahmad", "Chen", "Ismail", "Kumar", "Lee", "Lim", "Ong",
    "Rahman", "Singh", "Tan", "Wong",
)
DEPARTMENTS = ("Warehouse", "Operations", "Maintenance", "Production", "Procurement")


def _utc_text(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def seed_database(connection: sqlite3.Connection, seed_password: str) -> None:
    """Insert a reproducible six-month dataset inside the caller's transaction."""
    rng = random.Random(SEED)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    created_at = _utc_text(now)
    seed_password_hash = bcrypt.hash(seed_password)

    users = []
    for index in range(1, 31):
        role = "admin" if index == 1 else "supervisor" if index <= 4 else "user"
        users.append(
            (
                f"EMP{index:04d}",
                f"{FIRST_NAMES[(index - 1) % len(FIRST_NAMES)]} "
                f"{LAST_NAMES[(index * 3) % len(LAST_NAMES)]}",
                DEPARTMENTS[(index - 1) % len(DEPARTMENTS)],
                role,
                seed_password_hash,
                SYSTEM_USER,
                created_at,
                SYSTEM_USER,
                created_at,
            )
        )
    connection.executemany(
        """
        INSERT INTO users (
            employee_id, full_name, department, role, password_hash,
            created_by, created_at_utc, modified_by, modified_at_utc
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        users,
    )

    connection.executemany(
        """
        INSERT INTO locations (
            location_code, location_name, created_by, created_at_utc,
            modified_by, modified_at_utc
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        [(code, name, SYSTEM_USER, created_at, SYSTEM_USER, created_at) for code, name in LOCATIONS],
    )

    product_names = [
        (category, name)
        for category, names in CATEGORIES.items()
        for name in names
    ]
    items = []
    for index in range(1, 101):
        category, base_name = product_names[(index - 1) % len(product_names)]
        items.append(
            (
                f"SKU-{index:04d}",
                f"{base_name} {((index - 1) // len(product_names)) + 1}",
                category,
                "EA",
                rng.randint(150, 75_000),
                rng.randint(10, 80),
                SYSTEM_USER,
                created_at,
                SYSTEM_USER,
                created_at,
            )
        )
    connection.executemany(
        """
        INSERT INTO items (
            sku, item_name, category, unit_of_measure, unit_cost_cents,
            minimum_stock, created_by, created_at_utc, modified_by, modified_at_utc
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        items,
    )

    location_codes = [row[0] for row in LOCATIONS]
    balances = {
        (f"SKU-{sku_index:04d}", location): rng.randint(150, 900)
        for sku_index in range(1, 101)
        for location in location_codes
    }
    movement_times = sorted(
        now - timedelta(seconds=rng.randint(0, 183 * 24 * 60 * 60))
        for _ in range(2_000)
    )
    user_lookup = {row[0]: row[2] for row in users}
    employee_ids = list(user_lookup)
    movement_rows = []

    for index, occurred_at in enumerate(movement_times, start=1):
        sku = f"SKU-{rng.randint(1, 100):04d}"
        employee_id = rng.choice(employee_ids)
        movement_type = rng.choices(
            ("TAKE", "RETURN", "ADD", "TRANSFER"),
            weights=(58, 14, 18, 10),
            k=1,
        )[0]
        from_location = None
        to_location = None

        if movement_type in ("TAKE", "TRANSFER"):
            stocked_locations = [
                code for code in location_codes if balances[(sku, code)] > 0
            ]
            from_location = rng.choice(stocked_locations)
            available = balances[(sku, from_location)]
            quantity = rng.randint(1, min(25, available))
            balance_before = available
            balances[(sku, from_location)] -= quantity
            balance_after = balances[(sku, from_location)]
            if movement_type == "TRANSFER":
                to_location = rng.choice(
                    [code for code in location_codes if code != from_location]
                )
                balances[(sku, to_location)] += quantity
        else:
            to_location = rng.choice(location_codes)
            quantity = rng.randint(1, 40)
            balance_before = balances[(sku, to_location)]
            balances[(sku, to_location)] += quantity
            balance_after = balances[(sku, to_location)]

        transaction_no = f"MOV-{occurred_at:%Y%m%d}-{index:06d}"
        movement_rows.append(
            (
                transaction_no,
                _utc_text(occurred_at),
                employee_id,
                user_lookup[employee_id],
                movement_type,
                sku,
                quantity,
                from_location,
                to_location,
                balance_before,
                balance_after,
                f"Seeded {movement_type.lower()} transaction",
                employee_id,
                _utc_text(occurred_at),
            )
        )

    connection.executemany(
        """
        INSERT INTO inventory_movements (
            transaction_no, occurred_at_utc, employee_id, department,
            movement_type, sku, quantity, from_location, to_location,
            balance_before, balance_after, remarks, created_by, created_at_utc
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        movement_rows,
    )
    connection.executemany(
        """
        INSERT INTO inventory_balances (
            sku, location_code, quantity, modified_by, modified_at_utc
        ) VALUES (?, ?, ?, ?, ?)
        """,
        [
            (sku, location, quantity, SYSTEM_USER, created_at)
            for (sku, location), quantity in balances.items()
        ],
    )
