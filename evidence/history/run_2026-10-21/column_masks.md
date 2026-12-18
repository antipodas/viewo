# column masks · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 1 rows returned by the deployed system** (full output [`raw/column_masks.csv`](raw/column_masks.csv))

| table_schema | table_name | column_name | mask_name |
|---|---|---|---|
| silver | customers | email | viewo_care.governance.mask_contact |

<details><summary>Query that produced this result</summary>

```sql
SELECT table_schema, table_name, column_name, mask_name FROM viewo_care.information_schema.column_masks
```
</details>
