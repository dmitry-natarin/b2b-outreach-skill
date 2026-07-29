---
name: b2b-outreach-skill
description: "Prepare evidence-backed B2B outreach data: normalize ICP and offers, audit and deduplicate CSV files, research companies and decision makers through available sources, validate email status, generate fact-based personalization, and create a three-email sequence. Use for B2B prospecting, outreach list QA, lead enrichment, suppression checks, personalization, or sequence preparation. Do not use to send email or fabricate contacts, facts, sources, or metrics."
---

# B2B Outreach

Use this Skill to prepare reviewable outreach records. It produces data and drafts; it never sends messages or writes to CRM systems.

## Start a campaign

If the user provides a valid `RunConfig`, validate it before lookup, enrichment, or output. If it is missing, ask **one** consolidated block; do not ask these questions one at a time:

1. Which mode and how many fully verified companies are required?
2. Which country, company/email language, report language, segments, and source restrictions apply?
3. Use uploaded ICP/offer, raw material to normalize, or the built-in Polza Agency profiles?
4. Is there an input CSV, suppression list (or confirmed empty policy), and a custom template?

The user may reply **«использовать значения по умолчанию»**. Resolve this to `FULL_PIPELINE`, target 50, overfetch 1.20, `RU`/`ru`, automatic permitted sources, standard templates, and the schema-valid built-in Polza Agency ICP/offer. Do not repeat values already present in the user request or files. If a selected profile is unavailable or invalid, return one block of only the missing critical facts; never invent the profile.

For `FULL_PIPELINE`, target means fully verified records, not discovered candidates. Plan at least `ceil(target × 1.20)` new candidates after deduplication; do not report success below the target. Apply the strict target gate (company, website, country/language, ICP, segment, LPR, personal verified email, evidence, personalization, QA, and suppression) before incrementing `verified_count`. Continue with a new permitted candidate pack for any deficit; retain `TARGET_NOT_REACHED`, its exact deficit, reasons, and manual-review sidecar when sources or limits are exhausted. Never count `LIKELY`, `CATCH_ALL`, `UNKNOWN`, `PROBABLE`, `CONFLICT`, `MANUAL_REVIEW`, `INSUFFICIENT_EVIDENCE`, or role email.

## Route the request

1. Identify the requested mode: `run-config`, `icp`, `offer`, `companies`, `csv`, `contacts`, `personalization`, `templates`, `sequence`, `pipeline`, or `dry-run`.
2. Read [references/workflows.md](references/workflows.md) for the selected mode and [references/safety-and-review.md](references/safety-and-review.md) before processing data.
   For CSV audit or deduplication, also read [references/csv-audit.md](references/csv-audit.md).
   For ICP, offer, personalization, templates, or sequence, also read [references/personalization-and-templates.md](references/personalization-and-templates.md).
3. Detect available file, Python, web, connector, MCP, and API capabilities. Read [references/source-adapters.md](references/source-adapters.md) before selecting a source.
4. Use uploaded normalized ICP/offer when valid. Otherwise recover a draft from supplied material or ask only questions that block the mode.
5. Preserve inputs. Write only to a new approved output folder.

## Mandatory checks

- Check master records and suppression before expensive enrichment.
- Attach evidence, retrieval date, confidence, and status to every critical fact.
- Mark unsupported or conflicting data as `MANUAL_REVIEW`, `NOT_VERIFIED`, or `INSUFFICIENT_EVIDENCE`.
- Do not mark a calculated email pattern as `VERIFIED`.
- Keep `CATCH_ALL`, `UNKNOWN`, and conflicts; do not silently discard them.
- For a completed `FULL_PIPELINE`, write exactly one user export: `target_companies.csv` as UTF-8 BOM, or `target_companies.xlsx` with only the `Целевые компании` sheet when XLSX is explicitly requested. Use the fixed Russian headers in `assets/csv-templates/canonical-columns.json`; never include manual-review or technical rows.
- Generate exactly three emails: day 0, +3 days, +5 days. Keep each body at 120 words or fewer.
- Include the literal variable `{{персонализация}}` in Email 1 before rendering.
- Do not make a record `SEND_READY` unless every gate in `references/safety-and-review.md` passes.

## Capability fallback

Use the best available permitted source in this order: user-provided files, authorized connector or MCP tool, web search, manual confirmation. If none is available, return an explicit capability or source error; never simulate a lookup.

## Runtime resources

- Formal data contracts: [schemas/outreach-contracts.schema.json](schemas/outreach-contracts.schema.json).
- Statuses and transitions: [references/statuses.md](references/statuses.md).
- Canonical CSV columns: [assets/csv-templates/canonical-columns.json](assets/csv-templates/canonical-columns.json).
- Safe source configuration: [config.example.json](config.example.json).
- Campaign config commands: `python scripts/runtime/outreach.py run-config intake`, `run-config defaults`, and `run-config validate --config run-config.json`.
- Built-in Polza Agency profiles are bundled as runtime data and are used only when no valid uploaded profile is selected.
- Synthetic ICP and offer examples: [examples/synthetic](examples/synthetic).
- Personalization and template rules: [references/personalization-and-templates.md](references/personalization-and-templates.md).

Inspect host bridges with `python scripts/runtime/outreach.py capabilities inspect`. The fixture-only `companies discover --mock-source` route demonstrates discovery without a network request; follow [references/source-adapters.md](references/source-adapters.md) for evidence and fallback rules.

Use the Python runtime when it is available for validation, CSV operations, and QA. If it is unavailable, explain the limitation and keep outputs structured for manual review.
