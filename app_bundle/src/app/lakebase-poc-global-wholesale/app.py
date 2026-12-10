"""
app.py - Global Wholesale Supply POC app.

A lightweight Streamlit UI proving read + write connectivity to the
app's attached Lakebase (PostgreSQL) database before we migrate it
to a second workspace.

Connection model:
  - When a Lakebase resource is attached, Databricks injects
    PGHOST / PGPORT / PGDATABASE / PGUSER / PGSSLMODE into the app
    runtime, plus LAKEBASE_ENDPOINT (declared in app.yaml via
    valueFrom: postgres).
  - The database password is a short-lived OAuth token minted by the
    app's service principal via the Databricks SDK. No static
    credentials exist anywhere in this code.
  - If DATABASE_URL is already set (e.g. local development), it is
    used as-is.
"""

import json
import os
import time
from datetime import datetime, timezone
from urllib.parse import quote

import pandas as pd
import streamlit as st
from databricks.sdk import WorkspaceClient
from sqlalchemy import create_engine, event, text

# ---------------------------------------------------------------------------
# 1. Database connection
# ---------------------------------------------------------------------------
TOKEN_REFRESH_SECONDS = 45 * 60   # refresh well before the 1-hour expiry
_token = {"value": None, "minted_at": 0.0}


def mint_token():
    """Mint (and cache) a short-lived Lakebase OAuth token. WorkspaceClient()
    picks up the service principal's credentials from the injected
    environment automatically - nothing is hardcoded."""
    now = time.time()
    if _token["value"] is None or now - _token["minted_at"] > TOKEN_REFRESH_SECONDS:
        w = WorkspaceClient()
        _token["value"] = w.postgres.generate_database_credential(
            endpoint=os.environ["LAKEBASE_ENDPOINT"]
        ).token
        _token["minted_at"] = now
    return _token["value"]


def build_database_url():
    """Use DATABASE_URL if provided (local dev); otherwise build the
    connection string from the PG* variables Databricks injects into
    the app runtime, using the freshly minted token as the password."""
    url = os.environ.get("DATABASE_URL")
    if url:
        return url

    host = os.environ["PGHOST"]
    port = os.environ.get("PGPORT", "5432")
    db = os.environ.get("PGDATABASE", "databricks_postgres")
    user = quote(os.environ["PGUSER"], safe="")
    token = quote(mint_token(), safe="")
    return f"postgresql+psycopg2://{user}:{token}@{host}:{port}/{db}?sslmode=require"


@st.cache_resource
def get_engine():
    """Cached SQLAlchemy engine. The do_connect listener injects a fresh
    token on every new physical connection, so pooled connections never
    outlive their token."""
    engine = create_engine(build_database_url(), pool_pre_ping=True, pool_recycle=1800)

    @event.listens_for(engine, "do_connect")
    def inject_fresh_token(dialect, conn_rec, cargs, cparams):
        cparams["password"] = mint_token()

    return engine


def run_db_migrations():
    """Apply pending Alembic migrations at startup (see the alembic/
    folder). A brand-new deploy gets the whole schema created; an
    existing database is only moved forward."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import inspect

    # env.py reads DATABASE_URL; set it from the injected PG* variables.
    os.environ["DATABASE_URL"] = build_database_url()

    inspector = inspect(get_engine())
    tables = inspector.get_table_names()
    if "alembic_version" not in tables and "accounts" in tables:
        # Database seeded before Alembic existed: mark it as already at
        # head, so upgrade only applies future changes.
        command.stamp(Config("alembic.ini"), "head")
    command.upgrade(Config("alembic.ini"), "head")


# ---------------------------------------------------------------------------
# 2. Page layout + connection check
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Global Wholesale Supply POC", page_icon="📦")
st.title("Global Wholesale Supply - Deal Profitability POC")

try:
    with get_engine().connect() as conn:
        conn.execute(text("SELECT 1"))
    st.sidebar.success("Lakebase: connected")
except Exception as exc:
    st.sidebar.error("Lakebase: connection failed")
    st.error(f"Could not connect to the Lakebase database:\n\n{exc}")
    st.stop()

# Schema is always in sync on startup: fresh deploy -> created, existing
# deploy -> migrated forward.
try:
    run_db_migrations()
    st.sidebar.success("Schema: up to date")
except Exception as exc:
    st.sidebar.error("Schema migration failed")
    st.error(f"Alembic migration failed:\n\n{exc}")
    st.stop()

tab_erp, tab_deals = st.tabs(["ERP Dashboard", "Deal Scenarios"])

# ---------------------------------------------------------------------------
# 3. Tab 1 - ERP Data Read (the baseline)
# ---------------------------------------------------------------------------
with tab_erp:
    st.header("ERP Data (read test)")

    try:
        with get_engine().connect() as conn:
            total_orders = conn.execute(
                text("SELECT COUNT(*) FROM historical_orders")
            ).scalar_one()

            top_invoices = conn.execute(text("""
                SELECT i.invoice_id,
                       a.account_name,
                       i.invoice_date,
                       i.net_sales,
                       i.freight_cost,
                       o.status
                FROM historical_invoices i
                JOIN historical_orders o ON o.order_id = i.order_id
                JOIN accounts a         ON a.account_id = o.account_id
                ORDER BY i.invoice_date DESC, i.invoice_id DESC
                LIMIT 10
            """)).mappings().all()

        st.metric("Total orders", f"{total_orders:,}")
        st.subheader("10 most recent invoices")
        st.dataframe(pd.DataFrame([dict(r) for r in top_invoices]),
                     use_container_width=True)

    except Exception as exc:
        st.error(f"Failed to read ERP data:\n\n{exc}")

# ---------------------------------------------------------------------------
# 4. Tab 2 - Deal Scenarios (the write-back test)
# ---------------------------------------------------------------------------
with tab_deals:
    st.header("New deal scenario (write test)")

    with st.form("new_scenario"):
        account_id = st.number_input("Account ID", min_value=1, step=1)
        user_email = st.text_input("Your email")
        discount_pct = st.number_input("Proposed discount (%)",
                                        min_value=0.0, max_value=35.0,
                                        step=0.5)
        submitted = st.form_submit_button("Save")

    if submitted:
        try:
            engine = get_engine()

            # Validate the account before opening the write transaction
            with engine.connect() as conn:
                exists = conn.execute(
                    text("SELECT COUNT(*) FROM accounts WHERE account_id = :id"),
                    {"id": int(account_id)},
                ).scalar_one()

            if exists == 0:
                st.error(f"Account ID {int(account_id)} does not exist.")
            else:
                # One transaction: scenario insert + audit insert together
                with engine.begin() as conn:
                    # Blended gross margin for this account from its invoices
                    gross_margin = conn.execute(text("""
                        SELECT AVG((i.net_sales - i.cogs - i.freight_cost)
                                   / NULLIF(i.net_sales, 0)) * 100
                        FROM historical_invoices i
                        JOIN historical_orders o ON o.order_id = i.order_id
                        WHERE o.account_id = :id
                    """), {"id": int(account_id)}).scalar_one()
                    if gross_margin is None:
                        gross_margin = 33.0   # company-wide fallback
                    # AVG() over Numeric columns returns decimal.Decimal,
                    # so convert to float before the arithmetic
                    margin = round(float(gross_margin) - discount_pct, 2)

                    now = datetime.now(timezone.utc)

                    # Insert the draft scenario
                    scenario_id = conn.execute(text("""
                        INSERT INTO deal_scenarios
                            (account_id, user_email, proposed_discount_pct,
                             calculated_margin, status, created_at)
                        VALUES (:account_id, :email, :discount,
                                :margin, 'Draft', :created_at)
                        RETURNING scenario_id
                    """), {
                        "account_id": int(account_id),
                        "email": user_email,
                        "discount": discount_pct,
                        "margin": margin,
                        "created_at": now,
                    }).scalar_one()

                    # Record the creation event in the audit trail (JSONB)
                    conn.execute(text("""
                        INSERT INTO audit_logs
                            (scenario_id, action_taken, changed_by,
                             old_value_json, new_value_json, timestamp)
                        VALUES (:scenario_id, 'SCENARIO_CREATED', :email,
                                NULL, CAST(:new_value AS JSONB), :ts)
                    """), {
                        "scenario_id": scenario_id,
                        "email": user_email,
                        "new_value": json.dumps({"status": "Draft"}),
                        "ts": now,
                    })

                st.success(
                    f"Saved draft scenario {scenario_id} "
                    f"(calculated margin: {margin}%)."
                )

        except Exception as exc:
            st.error(f"Failed to save scenario:\n\n{exc}")
