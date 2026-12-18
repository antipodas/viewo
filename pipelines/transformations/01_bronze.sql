-- =====================================================================================
-- BRONZE · raw landing zone → streaming tables (Auto Loader, incremental, exactly-once)
-- One streaming table per source feed. Files keep their lineage (_metadata.file_path).
-- Raw PII (security PIN, national ID (DNI), full IBAN, DOB) exists ONLY here; bronze is not granted to any consumer.
-- =====================================================================================

CREATE OR REFRESH STREAMING TABLE bronze.crm_customers_cdc
COMMENT 'CRM customer change extracts (UPSERT/DELETE) as delivered by the CRM. Restricted: contains raw PII.'
TBLPROPERTIES ('quality' = 'bronze')
AS SELECT *, _metadata.file_path AS source_file, current_timestamp() AS ingested_at
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/crm/customers/', format => 'csv', header => true,
  schemaHints => 'customer_id STRING, national_id STRING, phone_main STRING, security_pin STRING, date_of_birth STRING, tenure_months INT, nps_last INT, churn_risk_score DOUBLE, updated_at TIMESTAMP, op STRING');

CREATE OR REFRESH STREAMING TABLE bronze.crm_lines
COMMENT 'CRM subscriber lines (JSON lines).'
AS SELECT *, _metadata.file_path AS source_file, current_timestamp() AS ingested_at
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/crm/lines/', format => 'json', schemaHints => 'msisdn STRING');

CREATE OR REFRESH STREAMING TABLE bronze.crm_products
COMMENT 'CRM product holdings per customer.'
AS SELECT *, _metadata.file_path AS source_file, current_timestamp() AS ingested_at
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/crm/products/', format => 'csv', header => true, schemaHints => 'monthly_fee_eur DOUBLE');

CREATE OR REFRESH STREAMING TABLE bronze.crm_switch_requests
COMMENT 'CRM retention extract: requests to switch operator (port-out / cancellation) — the churn event the propensity model learns.'
AS SELECT *, _metadata.file_path AS source_file, current_timestamp() AS ingested_at
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/crm/switching/', format => 'csv', header => true, schemaHints => 'requested_at TIMESTAMP');

CREATE OR REFRESH STREAMING TABLE bronze.billing_cdrs
COMMENT 'Mediation call detail records, one JSON-lines file per day.'
AS SELECT *, _metadata.file_path AS source_file, current_timestamp() AS ingested_at
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/billing/cdrs/', format => 'json',
  schemaHints => 'call_start TIMESTAMP, duration_s INT, charge_eur_ex_vat DOUBLE, msisdn STRING, called_number STRING');

CREATE OR REFRESH STREAMING TABLE bronze.billing_invoices
COMMENT 'Billing-system invoice headers (Parquet, one file per billing month).'
AS SELECT *, _metadata.file_path AS source_file, current_timestamp() AS ingested_at
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/billing/invoices/headers/', format => 'parquet');

CREATE OR REFRESH STREAMING TABLE bronze.billing_invoice_lines
COMMENT 'Billing-system invoice lines (Parquet).'
AS SELECT *, _metadata.file_path AS source_file, current_timestamp() AS ingested_at
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/billing/invoices/lines/', format => 'parquet');

CREATE OR REFRESH STREAMING TABLE bronze.billing_invoice_pdfs
COMMENT 'Customer bills as PDF (document-AI path).'
AS SELECT path, length, modificationTime, content, current_timestamp() AS ingested_at
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/billing/invoice_pdfs/', format => 'binaryFile', pathGlobFilter => '*.pdf');

CREATE OR REFRESH STREAMING TABLE bronze.network_telemetry
COMMENT 'Router telemetry / event stream from OSS (JSON lines, one file per day; new files arrive continuously).'
AS SELECT *, _metadata.file_path AS source_file, current_timestamp() AS ingested_at
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/network/telemetry/', format => 'json',
  schemaHints => 'event_ts TIMESTAMP, wifi_clients INT, detail STRING');

CREATE OR REFRESH STREAMING TABLE bronze.care_contacts
COMMENT 'Contact-centre history: 12 months of human-handled contacts (baseline for the business case).'
AS SELECT *, _metadata.file_path AS source_file, current_timestamp() AS ingested_at
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/care/contacts/', format => 'parquet');

CREATE OR REFRESH STREAMING TABLE bronze.ai_pilot_interactions
COMMENT 'AI care pilot: one row per AI-handled conversation (45-day pilot, synthetic).'
AS SELECT *, _metadata.file_path AS source_file, current_timestamp() AS ingested_at
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/ai_ops/interactions/', format => 'parquet');

CREATE OR REFRESH STREAMING TABLE bronze.ai_pilot_steps
COMMENT 'AI care pilot: one row per agent step (LLM call) with model, tokens, latency and cost.'
AS SELECT *, _metadata.file_path AS source_file, current_timestamp() AS ingested_at
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/ai_ops/steps/', format => 'parquet');

CREATE OR REFRESH STREAMING TABLE bronze.knowledge_documents
COMMENT 'Support manuals (PDF) for RAG.'
AS SELECT path, length, modificationTime, content, current_timestamp() AS ingested_at
FROM STREAM read_files('/Volumes/${catalog}/raw/landing/knowledge/manuals/', format => 'binaryFile', pathGlobFilter => '*.pdf');
