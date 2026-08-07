# InvTracker — Inventory Movement & Approval System

A production-oriented, role-based inventory movement system built with Streamlit,
SQLite, Pandas, Plotly, Passlib, and OpenPyXL.

This version is SQLite-only. It contains no MongoDB code, connection, placeholder,
or stored MongoDB data.

## Public static demo

The always-online GitHub Pages demonstration is available at:

<https://haniyturana.github.io/inventory-movement-tracker/>

It runs entirely in the browser with dummy data. Select **Sign in as Demo User**
to review the workflow without entering or publishing a password. TAKE/ADD
movements and adjustment requests are simulations stored in browser
`localStorage`; they never modify the Python application's SQLite database.

The static site contains no production data, production credentials, or Master
Administrator account. Because GitHub Pages executes client-side code in the
visitor's browser, client-side demo access must never be treated as secure
authentication.

## Access model

| Version | Access | Data and security |
| --- | --- | --- |
| Public GitHub Pages demo | One-click Demo User access | Dummy data only; browser-local simulation; no server or database connection |
| Full Streamlit application | Employee ID and password | Role-based access, hashed passwords, SQLite transactions, audit history, and administrator approvals |

The full application is not hosted by GitHub Pages. Run it from this repository
using the instructions below and provide its password privately through the
`INVENTORY_SEED_PASSWORD` environment variable. Do not publish that password in
documentation, screenshots, GitHub files, or the portfolio site.

## Features

- Employee ID and hashed-password authentication
- Admin, supervisor, and user permissions
- Thirty-minute inactivity timeout and login audit history
- User creation, password reset, activation, and deactivation
- SKU and location master maintenance with soft deactivation
- User TAKE/ADD movements and supervisor/admin RETURN/TRANSFER movements
- Adjustment requests that require administrator approval before stock changes
- Atomic stock and history updates using SQLite transactions
- Negative-stock prevention and unique transaction numbers
- Immutable movement history enforced by database triggers
- Admin-only correction through linked reversal transactions
- Current inventory with unit costs, values, minimum stock, search, and pagination
- Shared read-only inventory dashboard for every role
- Daily/monthly trends and movement breakdowns
- Most active users, most moved SKUs, top issued, and least-used rankings
- Date, employee, SKU, location, and department filters
- Monthly movement reports with formatted Excel downloads
- UTC timestamp storage and created/modified audit metadata
- Light and dark interface modes

## Architecture

```text
app.py                         Streamlit entry point and role navigation
inventory_tracker/
├── config.py                  Environment and database configuration
├── models.py                  Typed domain models
├── validation.py              Shared input validation
├── database/
│   ├── repository.py          Database-independent contract
│   ├── sqlite_repository.py   Parameterized SQLite data access
│   ├── schema.sql             Tables, constraints, indexes, triggers
│   └── seed.py                Deterministic realistic dummy data
├── services/
│   ├── auth_service.py        Authentication and session rules
│   ├── permissions.py         Role-based access policy
│   ├── master_service.py      User/SKU/location business rules
│   ├── movement_service.py    Stock movement and reversal rules
│   ├── dashboard_service.py   Dashboard analytics
│   └── report_service.py      Monthly report and Excel export
└── ui/
    └── pages.py               Reusable Streamlit presentation layer
tests/                         Phase and end-to-end UI tests
data/inventory.db              Local SQLite database (generated)
```

The UI and services never execute SQL. SQLite access is isolated in the repository
implementation so a different database can be integrated later without rewriting
the presentation or business rules.

## Run

Using [uv](https://docs.astral.sh/uv/):

```powershell
$env:INVENTORY_SEED_PASSWORD = "set-a-private-strong-password"
uv run --with-requirements requirements.txt streamlit run app.py
```

Then open <http://localhost:8501>.

Using a conventional environment:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
$env:INVENTORY_SEED_PASSWORD = "set-a-private-strong-password"
streamlit run app.py
```

No login password is stored in this repository. Keep the configured seed password
private and distribute credentials separately.

## Dummy data

The first run creates:

- 30 employees across five departments
- 100 realistic SKUs across five categories
- 5 warehouse locations
- 500 SKU/location balances
- 2,000 consistent movement records across the preceding six months

The generator is deterministic and initialization is idempotent.

## Configuration

- `INVENTORY_DB_PATH`: optional path to another SQLite file
- `INVENTORY_ENV`: environment label shown by configuration
- `INVENTORY_SEED_PASSWORD`: required private password when creating a new database

All timestamps are stored as UTC ISO 8601 values.

## Test

```powershell
uv run --with-requirements requirements.txt python -m unittest discover -s tests -v
```

The suite covers schema integrity, dummy data, authentication, RBAC, session
timeout, master CRUD, input validation, transactional movements, rollback,
negative inventory, reversals, dashboards, filters, reports, Excel output, and
navigation for all three roles.

## Operational notes

- Back up `data/inventory.db` regularly.
- Do not place the SQLite file on a concurrently edited network filesystem for a
  multi-user production deployment.
- Never commit deployment passwords or `.streamlit/secrets.toml`.
- Movement records cannot be updated or deleted; create a reversal instead.
- Database transactions use `BEGIN IMMEDIATE` to serialize stock writes safely.
