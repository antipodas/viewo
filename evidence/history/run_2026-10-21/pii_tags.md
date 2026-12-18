# pii tags · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 11 rows returned by the deployed system** (full output [`raw/pii_tags.csv`](raw/pii_tags.csv))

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
