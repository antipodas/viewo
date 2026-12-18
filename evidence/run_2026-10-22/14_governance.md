# Governance: least-privilege grants, PII tags, column masks

_Collected 2026-10-22 09:11 CEST from the deployed build by `tools/collect_evidence.py`. Everything below is output returned by the system; the query or command that produced each result follows it._

Unity Catalog grants of the agent app's service principal, the governed PII tags and the column masks, as returned by the information schema. Lakebase-side privileges of the MCP role are in [06_row_level_security.md](06_row_level_security.md).

## Unity Catalog grants of the agent app's service principal (no bronze / silver)

**Result: 10 rows** (full output [`raw/grants_agent_app.csv`](raw/grants_agent_app.csv))

| grantee | privilege_type | on_type | object |
|---|---|---|---|
| 00000000-0000-4000-8000-000000000008 | USE_CATALOG | CATALOG | viewo_care |
| 00000000-0000-4000-8000-000000000008 | EXECUTE | SCHEMA | viewo_care.ai |
| 00000000-0000-4000-8000-000000000008 | SELECT | SCHEMA | viewo_care.ai |
| 00000000-0000-4000-8000-000000000008 | USE_SCHEMA | SCHEMA | viewo_care.ai |
| 00000000-0000-4000-8000-000000000008 | SELECT | SCHEMA | viewo_care.gold |
| 00000000-0000-4000-8000-000000000008 | USE_SCHEMA | SCHEMA | viewo_care.gold |
| 00000000-0000-4000-8000-000000000008 | MODIFY | SCHEMA | viewo_care.observability |
| 00000000-0000-4000-8000-000000000008 | SELECT | SCHEMA | viewo_care.observability |
| 00000000-0000-4000-8000-000000000008 | USE_SCHEMA | SCHEMA | viewo_care.observability |
| 00000000-0000-4000-8000-000000000008 | USE_SCHEMA | SCHEMA | viewo_care.raw |

<details><summary>Query that produced this result</summary>

```sql
SELECT grantee, privilege_type, 'CATALOG' AS on_type, catalog_name AS object FROM system.information_schema.catalog_privileges
  WHERE grantee = '00000000-0000-4000-8000-000000000008' AND catalog_name = 'viewo_care'
UNION ALL SELECT grantee, privilege_type, 'SCHEMA', catalog_name || '.' || schema_name FROM system.information_schema.schema_privileges
  WHERE grantee = '00000000-0000-4000-8000-000000000008' AND catalog_name = 'viewo_care' ORDER BY on_type, object, privilege_type
```
</details>


## Governed PII tags on columns

**Result: 11 rows** (full output [`raw/pii_tags.csv`](raw/pii_tags.csv))

| schema_name | table_name | column_name | tag_name | tag_value |
|---|---|---|---|---|
| bronze | crm_customers_cdc | date_of_birth | viewo_pii | date_of_birth |
| bronze | crm_customers_cdc | email | pii | EMAIL |
| bronze | crm_customers_cdc | iban | viewo_pii | bank_account |
| bronze | crm_customers_cdc | national_id | viewo_pii | national_id |
| bronze | crm_customers_cdc | phone_main | pii | PHONE |
| bronze | crm_customers_cdc | security_pin | viewo_pii | credential |
| gold | customer_360 | phone_main | pii | PHONE |
| silver | customers | email | pii | EMAIL |
| silver | customers | national_id_hash | viewo_pii | national_id_hash |
| silver | customers | phone_main | pii | PHONE |
| silver | customers | pin_hash | viewo_pii | credential_hash |

<details><summary>Query that produced this result</summary>

```sql
SELECT schema_name, table_name, column_name, tag_name, tag_value FROM viewo_care.information_schema.column_tags ORDER BY 1, 2, 3
```
</details>


## Column masks

**Result: 1 row** (full output [`raw/column_masks.csv`](raw/column_masks.csv))

| table_schema | table_name | column_name | mask_name |
|---|---|---|---|
| silver | customers | email | viewo_care.governance.mask_contact |

<details><summary>Query that produced this result</summary>

```sql
SELECT table_schema, table_name, column_name, mask_name FROM viewo_care.information_schema.column_masks
```
</details>

