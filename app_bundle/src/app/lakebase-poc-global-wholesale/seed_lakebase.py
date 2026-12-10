"""
seed_lakebase.py - POC schema + synthetic data seeder
"Global Wholesale Supply" - deal profitability app backing store.

Run inside the Databricks App container:
    python seed_lakebase.py

Reads DATABASE_URL from the environment (injected automatically by
Databricks for the app's attached Lakebase Postgres database).

DANGER: drops and recreates all 6 tables. Intended for a fresh POC
database only.
"""

import os
import random
from datetime import datetime, timedelta
from decimal import Decimal

from faker import Faker
from sqlalchemy import (
    BigInteger, Column, Date, DateTime, ForeignKey, Integer, MetaData,
    Numeric, String, create_engine, insert, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import declarative_base
from sqlalchemy import Enum as SAEnum

# ---------------------------------------------------------------------------
# 0. Configuration
# ---------------------------------------------------------------------------
random.seed(42)          # reproducible POC data
fake = Faker()
fake.seed_instance(42)

BATCH_SIZE = 5_000       # rows per multi-row VALUES statement
                         # (5,000 x max 7 cols = 35,000 bind params,
                         #  safely under Postgres' 65,535 param limit)

ROW_COUNTS = {
    "accounts":             1_500,
    "product_catalog":     27_000,
    "historical_orders":  270_000,
    "historical_invoices": 150_000,
    "deal_scenarios":      10_000,
    "audit_logs":          30_000,
}

REGIONS = ["North America", "EMEA", "APAC", "LATAM", "MEA"]
VERTICALS = [
    "Manufacturing", "Retail", "Construction", "Healthcare", "Automotive",
    "Aerospace", "Energy", "Food & Beverage", "Technology", "Education",
    "Government", "Hospitality",
]
CATEGORIES = {
    "FST": "Fasteners", "BRG": "Bearings", "PWT": "Power Tools",
    "HDT": "Hand Tools", "ELC": "Electrical Components", "HYD": "Hydraulics",
    "PNE": "Pneumatics", "SAF": "Safety Equipment", "RAW": "Raw Metals",
    "PKG": "Packaging Supplies", "LUB": "Lubricants", "ABR": "Abrasives",
    "WLD": "Welding Supplies", "PLB": "Plumbing",
}
ORDER_STATUSES = ["Open", "Shipped", "Held"]
ORDER_STATUS_WEIGHTS = [12, 80, 8]          # % shipment mix
SCENARIO_STATUSES = ["Draft", "Pending", "Approved", "Rejected"]
SCENARIO_STATUS_WEIGHTS = [30, 20, 35, 15]  # % pipeline mix
CAT_CODES = list(CATEGORIES.keys())

# ---------------------------------------------------------------------------
# 1. Models - naming convention makes constraint names deterministic,
#    which is exactly what you want when testing migrations in the POC.
# ---------------------------------------------------------------------------
NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
Base = declarative_base(metadata=MetaData(naming_convention=NAMING))


class Account(Base):
    __tablename__ = "accounts"
    account_id = Column(Integer, primary_key=True)
    account_name = Column(String(200), nullable=False)
    industry_vertical = Column(String(60), nullable=False)
    region = Column(String(50), nullable=False)
    average_days_to_pay = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class ProductCatalog(Base):
    __tablename__ = "product_catalog"
    product_id = Column(Integer, primary_key=True)
    sku = Column(String(40), nullable=False, unique=True)
    category = Column(String(60), nullable=False)
    base_cost = Column(Numeric(12, 2), nullable=False)
    standard_price = Column(Numeric(12, 2), nullable=False)
    stock_quantity = Column(Integer, nullable=False)


class HistoricalOrder(Base):
    __tablename__ = "historical_orders"
    order_id = Column(BigInteger, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.account_id"),
                        nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("product_catalog.product_id"),
                        nullable=False, index=True)
    order_date = Column(Date, nullable=False)
    quantity = Column(Integer, nullable=False)
    status = Column(SAEnum(*ORDER_STATUSES, name="order_status"),
                    nullable=False)


class HistoricalInvoice(Base):
    __tablename__ = "historical_invoices"
    invoice_id = Column(BigInteger, primary_key=True)
    order_id = Column(BigInteger, ForeignKey("historical_orders.order_id"),
                      nullable=False, index=True)
    invoice_date = Column(Date, nullable=False)
    net_sales = Column(Numeric(14, 2), nullable=False)
    cogs = Column(Numeric(14, 2), nullable=False)
    freight_cost = Column(Numeric(12, 2), nullable=False)


class DealScenario(Base):
    __tablename__ = "deal_scenarios"
    scenario_id = Column(BigInteger, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.account_id"),
                        nullable=False, index=True)
    user_email = Column(String(120), nullable=False)
    proposed_discount_pct = Column(Numeric(5, 2), nullable=False)
    calculated_margin = Column(Numeric(5, 2), nullable=False)
    status = Column(SAEnum(*SCENARIO_STATUSES, name="scenario_status"),
                   nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    audit_id = Column(BigInteger, primary_key=True)
    scenario_id = Column(BigInteger, ForeignKey("deal_scenarios.scenario_id"),
                         nullable=False, index=True)
    action_taken = Column(String(60), nullable=False)
    changed_by = Column(String(120), nullable=False)
    old_value_json = Column(JSONB)
    new_value_json = Column(JSONB)
    timestamp = Column(DateTime, nullable=False, index=True)


# ---------------------------------------------------------------------------
# 2. Bulk insert helper - Core insert().values() builds ONE multi-row
#    VALUES statement per batch (single round trip, no ORM overhead).
#    BATCH_SIZE is capped so rows x columns stays under the 65,535
#    bind-parameter limit Postgres allows per statement.
# ---------------------------------------------------------------------------
def insert_in_chunks(conn, table, rows, label):
    total = len(rows)
    for start in range(0, total, BATCH_SIZE):
        chunk = rows[start:start + BATCH_SIZE]
        conn.execute(insert(table).values(chunk))
        done = min(start + BATCH_SIZE, total)
        print(f"  {label}: {done:,}/{total:,}")


# ---------------------------------------------------------------------------
# 3. Seed functions - generation is chunked so memory stays bounded
#    even at 270k rows.
# ---------------------------------------------------------------------------
def seed_accounts(conn):
    print("Seeding accounts...")
    rows = []
    for i in range(1, ROW_COUNTS["accounts"] + 1):
        rows.append({
            "account_id": i,
            "account_name": fake.unique.company(),
            "industry_vertical": random.choice(VERTICALS),
            "region": random.choice(REGIONS),
            "average_days_to_pay": random.choice([15, 30, 45, 60, 75, 90]),
            "created_at": fake.date_time_between(start_date="-3y", end_date="-30d"),
        })
    insert_in_chunks(conn, Account, rows, "accounts")
    return [r["account_id"] for r in rows]


def seed_products(conn):
    print("Seeding product_catalog...")
    rows = []
    price_book = {}   # product_id -> (base_cost, standard_price), reused later
    for i in range(1, ROW_COUNTS["product_catalog"] + 1):
        code = CAT_CODES[i % len(CAT_CODES)]
        base_cost = round(random.uniform(2.50, 850.00), 2)
        markup = random.uniform(1.15, 1.65)   # blended wholesale markup
        standard_price = round(base_cost * markup, 2)
        price_book[i] = (base_cost, standard_price)
        rows.append({
            "product_id": i,
            "sku": f"{code}-{i:06d}",
            "category": CATEGORIES[code],
            "base_cost": Decimal(str(base_cost)),
            "standard_price": Decimal(str(standard_price)),
            "stock_quantity": random.randint(0, 5_000),
        })
    insert_in_chunks(conn, ProductCatalog, rows, "product_catalog")
    return price_book


def seed_orders(conn, account_ids, price_book):
    print("Seeding historical_orders...")
    today = datetime.utcnow().date()
    statuses = random.choices(ORDER_STATUSES, weights=ORDER_STATUS_WEIGHTS,
                              k=ROW_COUNTS["historical_orders"])
    order_refs = []   # (order_id, product_id, quantity, order_date) - for invoices
    rows = []
    for order_id in range(1, ROW_COUNTS["historical_orders"] + 1):
        product_id = random.randint(1, ROW_COUNTS["product_catalog"])
        quantity = random.randint(1, 250)
        order_date = today - timedelta(days=random.randint(0, 1_095))
        rows.append({
            "order_id": order_id,
            "account_id": random.choice(account_ids),
            "product_id": product_id,
            "order_date": order_date,
            "quantity": quantity,
            "status": statuses[order_id - 1],
        })
        order_refs.append((order_id, product_id, quantity, order_date))
        if len(rows) == BATCH_SIZE:
            conn.execute(insert(HistoricalOrder).values(rows))
            print(f"  historical_orders: {order_id:,}/{ROW_COUNTS['historical_orders']:,}")
            rows = []
    if rows:
        conn.execute(insert(HistoricalOrder).values(rows))
    print(f"  historical_orders: {ROW_COUNTS['historical_orders']:,} done")
    return order_refs


def seed_invoices(conn, order_refs, price_book):
    print("Seeding historical_invoices...")
    # ~56% of orders have been invoiced (the rest are still Open/Held)
    sampled = random.sample(order_refs, ROW_COUNTS["historical_invoices"])
    rows = []
    for idx, (order_id, product_id, quantity, order_date) in enumerate(sampled, start=1):
        base_cost, standard_price = price_book[product_id]
        net_sales = round(standard_price * quantity, 2)
        cogs = round(base_cost * quantity, 2)
        freight = round(quantity * random.uniform(0.15, 2.50), 2)
        rows.append({
            "invoice_id": idx,
            "order_id": order_id,
            "invoice_date": order_date + timedelta(days=random.randint(3, 45)),
            "net_sales": Decimal(str(net_sales)),
            "cogs": Decimal(str(cogs)),
            "freight_cost": Decimal(str(freight)),
        })
    insert_in_chunks(conn, HistoricalInvoice, rows, "historical_invoices")


def seed_scenarios(conn, account_ids, reps):
    print("Seeding deal_scenarios...")
    statuses = random.choices(SCENARIO_STATUSES, weights=SCENARIO_STATUS_WEIGHTS,
                              k=ROW_COUNTS["deal_scenarios"])
    rows = []
    for scenario_id in range(1, ROW_COUNTS["deal_scenarios"] + 1):
        discount = round(random.uniform(0, 35), 2)      # proposed discount %
        gross_margin = random.uniform(22, 45)            # pre-discount margin
        margin = round(gross_margin - discount, 2)       # can go negative
        rows.append({
            "scenario_id": scenario_id,
            "account_id": random.choice(account_ids),
            "user_email": random.choice(reps),
            "proposed_discount_pct": Decimal(str(discount)),
            "calculated_margin": Decimal(str(margin)),
            "status": statuses[scenario_id - 1],
            "created_at": fake.date_time_between(start_date="-540d", end_date="now"),
        })
    insert_in_chunks(conn, DealScenario, rows, "deal_scenarios")
    return rows   # audit logs need status/created_at per scenario


def seed_audit_logs(conn, scenario_rows, reps):
    print("Seeding audit_logs...")
    target = ROW_COUNTS["audit_logs"]
    rows = []
    audit_id = 1

    def add_log(scenario, action, actor, old_v, new_v, ts):
        nonlocal audit_id
        rows.append({
            "audit_id": audit_id,
            "scenario_id": scenario["scenario_id"],
            "action_taken": action,
            "changed_by": actor,
            "old_value_json": old_v,
            "new_value_json": new_v,
            "timestamp": ts,
        })
        audit_id += 1

    # One realistic event trail per scenario, matching its final status
    for s in scenario_rows:
        owner = s["user_email"]
        manager = random.choice(reps)
        while manager == owner:
            manager = random.choice(reps)
        ts = s["created_at"]

        add_log(s, "SCENARIO_CREATED", owner, None, {"status": "Draft"}, ts)

        if s["status"] != "Draft":
            ts += timedelta(hours=random.randint(1, 72))
            add_log(s, "SUBMITTED_FOR_APPROVAL", owner,
                    {"status": "Draft"}, {"status": "Pending"}, ts)
        if s["status"] == "Approved":
            ts += timedelta(hours=random.randint(1, 96))
            add_log(s, "APPROVED", manager,
                    {"status": "Pending"}, {"status": "Approved"}, ts)
        elif s["status"] == "Rejected":
            ts += timedelta(hours=random.randint(1, 96))
            add_log(s, "REJECTED", manager,
                    {"status": "Pending"}, {"status": "Rejected"}, ts)

    # Top up to the exact target with harmless "viewed" events
    filler_actions = ["VIEWED", "VIEWED", "DISCOUNT_REVISED"]
    i = 0
    while len(rows) < target:
        s = scenario_rows[i % len(scenario_rows)]
        action = random.choice(filler_actions)
        ts = fake.date_time_between(start_date=s["created_at"], end_date="now")
        if action == "DISCOUNT_REVISED":
            old_disc = s["proposed_discount_pct"]
            new_disc = Decimal(str(round(random.uniform(0, 35), 2)))
            add_log(s, action, s["user_email"],
                    {"proposed_discount_pct": str(old_disc)},
                    {"proposed_discount_pct": str(new_disc)}, ts)
        else:
            add_log(s, action, s["user_email"], None, None, ts)
        i += 1

    random.shuffle(rows)   # interleaved audit trails, as a real table would be
    insert_in_chunks(conn, AuditLog, rows, "audit_logs")


# ---------------------------------------------------------------------------
# 4. Post-seed housekeeping
# ---------------------------------------------------------------------------
def resync_sequences(conn):
    """We inserted explicit PKs, so the identity/serial sequences never
    advanced. Fix them so future app-generated inserts don't collide."""
    tables = [
        ("accounts", "account_id"), ("product_catalog", "product_id"),
        ("historical_orders", "order_id"), ("historical_invoices", "invoice_id"),
        ("deal_scenarios", "scenario_id"), ("audit_logs", "audit_id"),
    ]
    for table, col in tables:
        conn.execute(text(
            f"SELECT setval(pg_get_serial_sequence('{table}', '{col}'), "
            f"COALESCE((SELECT MAX({col}) FROM {table}), 0) + 1, false)"
        ))
    print("Identity sequences resynced.")


def verify_counts(conn):
    print("\nVerification - actual row counts:")
    for table in ROW_COUNTS:
        n = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
        print(f"  {table:22s} {n:>9,} (expected {ROW_COUNTS[table]:,})")


# ---------------------------------------------------------------------------
# 5. Main
# ---------------------------------------------------------------------------
def main():
    database_url = os.environ["DATABASE_URL"]   # fail loudly if not injected
    engine = create_engine(database_url, pool_pre_ping=True)

    print("Dropping and recreating schema...")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    # 40 fake sales reps share the pipeline; a subset act as approving managers
    reps = [fake.unique.email(domain="globalwholesale-poc.com") for _ in range(40)]

    with engine.begin() as conn:
        account_ids = seed_accounts(conn)
        price_book = seed_products(conn)
        order_refs = seed_orders(conn, account_ids, price_book)
        seed_invoices(conn, order_refs, price_book)
        scenario_rows = seed_scenarios(conn, account_ids, reps)
        seed_audit_logs(conn, scenario_rows, reps)
        resync_sequences(conn)
        verify_counts(conn)

    print("\nDone. Lakebase seeded for POC.")


if __name__ == "__main__":
    main()
