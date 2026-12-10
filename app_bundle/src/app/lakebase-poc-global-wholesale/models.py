"""
models.py - SQLAlchemy models for the Global Wholesale Supply POC.

Single source of truth for the database schema. Alembic (alembic/env.py)
imports Base from here to autogenerate migrations; the models mirror the
ones in seed_lakebase.py.
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger, Column, Date, DateTime, ForeignKey, Integer, MetaData,
    Numeric, String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import declarative_base
from sqlalchemy import Enum as SAEnum

ORDER_STATUSES = ["Open", "Shipped", "Held"]
SCENARIO_STATUSES = ["Draft", "Pending", "Approved", "Rejected"]

# Naming convention makes constraint names deterministic, which is exactly
# what you want when testing migrations in the POC.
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
