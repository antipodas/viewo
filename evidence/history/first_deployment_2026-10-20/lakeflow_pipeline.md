> **Historical evidence — first deployment (2026-10-20 → 2026-10-21), pasted verbatim from that run.** That workspace deployment was torn down and redeployed from scratch on 2026-10-21, so ids and URLs below no longer resolve; at the time the golden customer was called Sarah and identity was PIN-only. **Current, re-collected evidence of the running build: [`evidence/run_2026-10-22/README.md`](../../run_2026-10-22/README.md).**

# Lakeflow pipeline `viewo-care-lakehouse` · execution evidence

Pipeline id `00000000-0000-4000-8000-000000000016` (serverless, triggered). Queried from the pipeline event log with `event_log('00000000-0000-4000-8000-000000000016')`.

## Updates
```
update_id,started,ended,state,full_refresh
00000000-0000-4000-8000-000000000017,2026-10-20T13:26:02.658Z,2026-10-20T13:28:27.586Z,COMPLETED,
00000000-0000-4000-8000-000000000018,2026-10-20T13:31:34.749Z,2026-10-20T13:34:39.876Z,COMPLETED,
00000000-0000-4000-8000-000000000019,2026-10-20T13:59:57.869Z,2026-10-20T14:01:47.199Z,COMPLETED,
00000000-0000-4000-8000-000000000020,2026-10-20T15:33:51.401Z,2026-10-20T15:36:03.967Z,COMPLETED,
00000000-0000-4000-8000-000000000021,2026-10-20T15:49:01.282Z,2026-10-20T15:49:42.739Z,,
```

## Data-quality expectations per update (rows passed / failed)

The first update dropped 45,758 telemetry rows on `valid_serial`: the generator wrote 6-digit router serials while the rule expected 7 — the expectation surfaced the defect, the rule/generator were aligned and the pipeline was fully refreshed. Since then only the 25 deliberately corrupted CDRs (negative duration) are dropped per load.
```
update_id,flow,expectation,passed,failed
00000000-0000-4000-8000-000000000020,viewo_care.gold.customer_360,valid_phone,9995,0
00000000-0000-4000-8000-000000000020,viewo_care.gold.customer_360,has_plan,9995,0
00000000-0000-4000-8000-000000000018,viewo_care.silver.cdrs,positive_duration,127476,25
00000000-0000-4000-8000-000000000017,viewo_care.silver.cdrs,positive_duration,127476,25
00000000-0000-4000-8000-000000000017,viewo_care.silver.router_events,valid_serial,11,45758
```

## Row counts per layer (now)
```
t,n
"silver.customers (AUTO CDC SCD1, 5 deletes applied)",9995
bronze.crm_customers_cdc,10123
silver.customer_rejects (no key),3
bronze.billing_cdrs,127501
silver.cdrs,127476
silver.invoices,59970
silver.invoice_documents (ai_parse_document + ai_extract),8
silver.router_events,45769
silver.care_contacts,19000
gold.customer_360,9995
gold.billing_invoices,59970
gold.billing_cdrs,127476
gold.router_status,6507
gold.revenue_assurance_findings,177
gold.kb_chunks (section-aware),11
```

## Document AI on the golden bill (silver.invoice_documents)
```
invoice_id,total,usage,holder,confidence,first_call
INV-202607-004217,104.99,0,"""Sarah Byrne-Kelly""",0.98,
INV-202608-004217,104.99,0,"""Sarah Byrne-Kelly""",0.95,
INV-202609-004217,107.52,0.55,"""Sarah Byrne-Kelly""",0.95,"{""amount_ex_vat_eur"":{""citation_ids"":[4],""confidence_score"":0.95,""value"":0.45},""date"":{""citation_ids"":[4],""confidence_score"":0.95,""value"":""2026-09-14""},""duration"":{""citation_ids"":[4],""confidence_score"":0.95,""value"":""5:00""},""from_line"":{""citation_ids"":[4],""confidence_score"":0.95,""value"":""0871234217""},""number_called"":{""citation_ids"":[4],""confidence_score"":0.95,""value"":""014785523""},""time"":{""citation_ids"":[4],""confidence_score"":0.95,""value"":""18:42""}}"
```

## Knowledge chunks (gold.kb_chunks → AI Search hybrid index)
```
chunk_id,source_type,page,section
KB-WIFI-117,kb_article,,Smart Hub 6: WiFi off after auto-update 3.4.2 (KI-2026-117)
KB-WIFI-003,kb_article,,Reading the Smart Hub lights
KB-CARE-009,kb_article,,Communicating during WiFi incidents
viewo_smart_hub_6_user_and_support_manual-S00,manual,1,Introduction
viewo_smart_hub_6_user_and_support_manual-S01,manual,2,1. About your Viewo Smart Hub 6
viewo_smart_hub_6_user_and_support_manual-S02,manual,2,2. Reading the lights
viewo_smart_hub_6_user_and_support_manual-S03,manual,2,3. WiFi is not working
viewo_smart_hub_6_user_and_support_manual-S04,manual,2,4. Automatic firmware updates
viewo_smart_hub_6_user_and_support_manual-S05,manual,3,5. Restarting and resetting
viewo_smart_hub_6_user_and_support_manual-S06,manual,3,6. Slow or unstable connection
viewo_smart_hub_6_user_and_support_manual-S07,manual,3,7. Contact support
```
