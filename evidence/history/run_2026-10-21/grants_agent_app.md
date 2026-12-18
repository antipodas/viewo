# grants agent app · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 10 rows returned by the deployed system** (full output [`raw/grants_agent_app.csv`](raw/grants_agent_app.csv))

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
