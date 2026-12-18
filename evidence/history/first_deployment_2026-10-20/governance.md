> **Historical evidence — first deployment (2026-10-20 → 2026-10-21), pasted verbatim from that run.** That workspace deployment was torn down and redeployed from scratch on 2026-10-21, so ids and URLs below no longer resolve; at the time the golden customer was called Sarah and identity was PIN-only. **Current, re-collected evidence of the running build: [`evidence/run_2026-10-22/README.md`](../../run_2026-10-22/README.md).**

# Governance · execution evidence (Unity Catalog)

## PII classification tags (system information_schema)
```
schema_name,table_name,column_name,tag_name,tag_value
bronze,crm_customers_cdc,date_of_birth,viewo_pii,date_of_birth
bronze,crm_customers_cdc,email,pii,EMAIL
bronze,crm_customers_cdc,iban,viewo_pii,bank_account
bronze,crm_customers_cdc,phone_main,pii,PHONE
bronze,crm_customers_cdc,security_pin,viewo_pii,credential
gold,customer_360,phone_main,pii,PHONE
silver,customers,email,pii,EMAIL
silver,customers,phone_main,pii,PHONE
silver,customers,pin_hash,viewo_pii,credential_hash
```

## Table / schema tags
```
schema_name,table_name,tag_name,tag_value
gold,customer_360,serving,lakebase
gold,customer_360,classification,CONFIDENTIAL
gold,revenue_assurance_findings,classification,INTERNAL
gold,revenue_assurance_findings,data_owner,Revenue Assurance
silver,customers,classification,CONFIDENTIAL
silver,customers,data_owner,Customer Care
schema_name,tag_name,tag_value
bronze,classification,CONFIDENTIAL
bronze,contains_raw_pii,true
```

## Column mask on silver.customers.email
```
table_name,column_name,mask_name
customers,email,viewo_care.governance.mask_contact
Comment:       PII mask: clear value only for workspace admins or the viewo-pii-privileged group; everyone else sees the last 4 characters.
"Body:          CASE WHEN is_member('admins') OR is_account_group_member('viewo-pii-privileged') THEN value
```

No raw PIN outside bronze: silver/gold expose only `pin_hash`:
```
customer_id,pin_hash_prefix,iban_last4
CUST-004217,83560e45ceef7e27…,4217
```

## Least-privilege grants for the agent app's service principal (declared in the bundle)
```
-- CATALOG viewo_care
00000000-0000-4000-8000-000000000014,USE CATALOG,CATALOG,viewo_care
-- SCHEMA viewo_care.ai
00000000-0000-4000-8000-000000000014,EXECUTE,SCHEMA,viewo_care.ai
00000000-0000-4000-8000-000000000014,SELECT,SCHEMA,viewo_care.ai
00000000-0000-4000-8000-000000000014,USE SCHEMA,SCHEMA,viewo_care.ai
-- SCHEMA viewo_care.gold
00000000-0000-4000-8000-000000000014,SELECT,SCHEMA,viewo_care.gold
00000000-0000-4000-8000-000000000014,USE SCHEMA,SCHEMA,viewo_care.gold
-- SCHEMA viewo_care.observability
00000000-0000-4000-8000-000000000014,MODIFY,SCHEMA,viewo_care.observability
00000000-0000-4000-8000-000000000014,SELECT,SCHEMA,viewo_care.observability
00000000-0000-4000-8000-000000000014,USE SCHEMA,SCHEMA,viewo_care.observability
-- SCHEMA viewo_care.bronze
-- SCHEMA viewo_care.silver
```
(bronze and silver: no grants — the app never reads raw or cleaned PII tables; it reads Lakebase via MCP and gold/observability via SQL.)
