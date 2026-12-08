-- Destination schema for the gws-wholesale-poc cross-workspace migration test.
-- Mirrors the source public schema exactly (enums, columns, defaults, constraints,
-- indexes, sequences). Run on an EMPTY database as the project owner. Tables stay
-- empty — the migration notebook copies data and syncs sequences. alembic_version
-- is pre-stamped so a later alembic app sees the schema as migrated.
-- Proven equivalent: applied to a scratch DB in the source workspace, all four
-- schema-diff queries (columns/constraints/enums/indexes) matched the source exactly.

CREATE TYPE "public"."order_status" AS ENUM ('Open', 'Shipped', 'Held');
CREATE TYPE "public"."scenario_status" AS ENUM ('Draft', 'Pending', 'Approved', 'Rejected');

CREATE SEQUENCE "public"."historical_orders_order_id_seq" AS bigint START WITH 1 INCREMENT BY 1 MINVALUE 1 MAXVALUE 9223372036854775807 CACHE 1;
CREATE SEQUENCE "public"."deal_scenarios_scenario_id_seq" AS bigint START WITH 1 INCREMENT BY 1 MINVALUE 1 MAXVALUE 9223372036854775807 CACHE 1;
CREATE SEQUENCE "public"."historical_invoices_invoice_id_seq" AS bigint START WITH 1 INCREMENT BY 1 MINVALUE 1 MAXVALUE 9223372036854775807 CACHE 1;
CREATE SEQUENCE "public"."audit_logs_audit_id_seq" AS bigint START WITH 1 INCREMENT BY 1 MINVALUE 1 MAXVALUE 9223372036854775807 CACHE 1;
CREATE SEQUENCE "public"."accounts_account_id_seq" AS integer START WITH 1 INCREMENT BY 1 MINVALUE 1 MAXVALUE 2147483647 CACHE 1;
CREATE SEQUENCE "public"."product_catalog_product_id_seq" AS integer START WITH 1 INCREMENT BY 1 MINVALUE 1 MAXVALUE 2147483647 CACHE 1;

CREATE TABLE "public"."accounts" (
    "account_id" integer DEFAULT nextval('public.accounts_account_id_seq'::regclass) NOT NULL,
    "account_name" character varying(200) NOT NULL,
    "industry_vertical" character varying(60) NOT NULL,
    "region" character varying(50) NOT NULL,
    "average_days_to_pay" integer NOT NULL,
    "created_at" timestamp without time zone NOT NULL,
    CONSTRAINT "pk_accounts" PRIMARY KEY (account_id)
);

CREATE TABLE "public"."alembic_version" (
    "version_num" character varying(32) NOT NULL,
    CONSTRAINT "alembic_version_pkc" PRIMARY KEY (version_num)
);

CREATE TABLE "public"."audit_logs" (
    "audit_id" bigint DEFAULT nextval('public.audit_logs_audit_id_seq'::regclass) NOT NULL,
    "scenario_id" bigint NOT NULL,
    "action_taken" character varying(60) NOT NULL,
    "changed_by" character varying(120) NOT NULL,
    "old_value_json" jsonb,
    "new_value_json" jsonb,
    "timestamp" timestamp without time zone NOT NULL,
    CONSTRAINT "pk_audit_logs" PRIMARY KEY (audit_id)
);

CREATE TABLE "public"."deal_scenarios" (
    "scenario_id" bigint DEFAULT nextval('public.deal_scenarios_scenario_id_seq'::regclass) NOT NULL,
    "account_id" integer NOT NULL,
    "user_email" character varying(120) NOT NULL,
    "proposed_discount_pct" numeric(5,2) NOT NULL,
    "calculated_margin" numeric(5,2) NOT NULL,
    "status" public.scenario_status NOT NULL,
    "created_at" timestamp without time zone NOT NULL,
    CONSTRAINT "pk_deal_scenarios" PRIMARY KEY (scenario_id)
);

CREATE TABLE "public"."historical_invoices" (
    "invoice_id" bigint DEFAULT nextval('public.historical_invoices_invoice_id_seq'::regclass) NOT NULL,
    "order_id" bigint NOT NULL,
    "invoice_date" date NOT NULL,
    "net_sales" numeric(14,2) NOT NULL,
    "cogs" numeric(12,2) NOT NULL,
    "freight_cost" numeric(12,2) NOT NULL,
    CONSTRAINT "pk_historical_invoices" PRIMARY KEY (invoice_id)
);

CREATE TABLE "public"."historical_orders" (
    "order_id" bigint DEFAULT nextval('public.historical_orders_order_id_seq'::regclass) NOT NULL,
    "account_id" integer NOT NULL,
    "product_id" integer NOT NULL,
    "order_date" date NOT NULL,
    "quantity" integer NOT NULL,
    "status" public.order_status NOT NULL,
    CONSTRAINT "pk_historical_orders" PRIMARY KEY (order_id)
);

CREATE TABLE "public"."product_catalog" (
    "product_id" integer DEFAULT nextval('public.product_catalog_product_id_seq'::regclass) NOT NULL,
    "sku" character varying(40) NOT NULL,
    "category" character varying(60) NOT NULL,
    "base_cost" numeric(12,2) NOT NULL,
    "standard_price" numeric(12,2) NOT NULL,
    "stock_quantity" integer NOT NULL,
    CONSTRAINT "pk_product_catalog" PRIMARY KEY (product_id),
    CONSTRAINT "uq_product_catalog_sku" UNIQUE (sku)
);

ALTER TABLE "public"."audit_logs" ADD CONSTRAINT "fk_audit_logs_scenario_id_deal_scenarios" FOREIGN KEY (scenario_id) REFERENCES public.deal_scenarios(scenario_id);
ALTER TABLE "public"."deal_scenarios" ADD CONSTRAINT "fk_deal_scenarios_account_id_accounts" FOREIGN KEY (account_id) REFERENCES public.accounts(account_id);
ALTER TABLE "public"."historical_invoices" ADD CONSTRAINT "fk_historical_invoices_order_id_historical_orders" FOREIGN KEY (order_id) REFERENCES public.historical_orders(order_id);
ALTER TABLE "public"."historical_orders" ADD CONSTRAINT "fk_historical_orders_account_id_accounts" FOREIGN KEY (account_id) REFERENCES public.accounts(account_id);
ALTER TABLE "public"."historical_orders" ADD CONSTRAINT "fk_historical_orders_product_id_product_catalog" FOREIGN KEY (product_id) REFERENCES public.product_catalog(product_id);

CREATE INDEX ix_audit_logs_scenario_id ON public.audit_logs USING btree (scenario_id);
CREATE INDEX ix_audit_logs_timestamp ON public.audit_logs USING btree ("timestamp");
CREATE INDEX ix_deal_scenarios_account_id ON public.deal_scenarios USING btree (account_id);
CREATE INDEX ix_historical_invoices_order_id ON public.historical_invoices USING btree (order_id);
CREATE INDEX ix_historical_orders_account_id ON public.historical_orders USING btree (account_id);
CREATE INDEX ix_historical_orders_product_id ON public.historical_orders USING btree (product_id);
ALTER SEQUENCE "public"."accounts_account_id_seq" OWNED BY "public"."accounts"."account_id";
ALTER SEQUENCE "public"."product_catalog_product_id_seq" OWNED BY "public"."product_catalog"."product_id";
ALTER SEQUENCE "public"."historical_orders_order_id_seq" OWNED BY "public"."historical_orders"."order_id";
ALTER SEQUENCE "public"."deal_scenarios_scenario_id_seq" OWNED BY "public"."deal_scenarios"."scenario_id";
ALTER SEQUENCE "public"."historical_invoices_invoice_id_seq" OWNED BY "public"."historical_invoices"."invoice_id";
ALTER SEQUENCE "public"."audit_logs_audit_id_seq" OWNED BY "public"."audit_logs"."audit_id";

INSERT INTO "public"."alembic_version" VALUES ('a770e8db871e');
