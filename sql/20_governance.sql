-- =====================================================================================
-- DATA GOVERNANCE · classification tags, PII column masks and least-privilege grants
-- Raw PII (PIN, national ID/DNI, full IBAN, DOB) exists only in bronze, which is not granted to anyone. Silver keeps PIN and DNI hashes.
-- Tag policies are workspace-specific. This workspace accepts classification in {public, internal, confidential, restricted} (lowercase). Check yours with the tag-policies API and change the values here if they differ.
-- =====================================================================================
CREATE OR REPLACE FUNCTION viewo_care.governance.mask_contact(value STRING)
RETURNS STRING
COMMENT 'PII mask: clear value only for workspace admins or the viewo-pii-privileged group; everyone else sees the last 4 characters.'
RETURN CASE WHEN is_member('admins') OR is_account_group_member('viewo-pii-privileged') THEN value
            ELSE concat('****', right(value, 4)) END;

ALTER SCHEMA viewo_care.bronze SET TAGS ('classification' = 'confidential', 'contains_raw_pii' = 'true');
ALTER TABLE viewo_care.bronze.crm_customers_cdc ALTER COLUMN security_pin SET TAGS ('viewo_pii' = 'credential');
ALTER TABLE viewo_care.bronze.crm_customers_cdc ALTER COLUMN national_id SET TAGS ('viewo_pii' = 'national_id');
ALTER TABLE viewo_care.bronze.crm_customers_cdc ALTER COLUMN iban SET TAGS ('viewo_pii' = 'bank_account');
ALTER TABLE viewo_care.bronze.crm_customers_cdc ALTER COLUMN date_of_birth SET TAGS ('viewo_pii' = 'date_of_birth');
ALTER TABLE viewo_care.bronze.crm_customers_cdc ALTER COLUMN email SET TAGS ('pii' = 'EMAIL');
ALTER TABLE viewo_care.bronze.crm_customers_cdc ALTER COLUMN phone_main SET TAGS ('pii' = 'PHONE');

ALTER TABLE viewo_care.silver.customers ALTER COLUMN email SET TAGS ('pii' = 'EMAIL');
ALTER TABLE viewo_care.silver.customers ALTER COLUMN phone_main SET TAGS ('pii' = 'PHONE');
ALTER TABLE viewo_care.silver.customers ALTER COLUMN pin_hash SET TAGS ('viewo_pii' = 'credential_hash');
ALTER TABLE viewo_care.silver.customers ALTER COLUMN national_id_hash SET TAGS ('viewo_pii' = 'national_id_hash');
ALTER TABLE viewo_care.silver.customers SET TAGS ('classification' = 'confidential', 'data_owner' = 'Customer Care');
ALTER TABLE viewo_care.silver.customers ALTER COLUMN email SET MASK viewo_care.governance.mask_contact;
ALTER TABLE viewo_care.gold.customer_360 ALTER COLUMN phone_main SET TAGS ('pii' = 'PHONE');
ALTER TABLE viewo_care.gold.customer_360 SET TAGS ('classification' = 'confidential', 'serving' = 'lakebase');
ALTER TABLE viewo_care.gold.revenue_assurance_findings SET TAGS ('classification' = 'internal', 'data_owner' = 'Revenue Assurance');
