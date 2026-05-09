# Commodity-Variety Mapping — AnnaDarpan Portal (FSD Sabarmati)

## Wheat

- Portal name: Wheat
- Available varieties: Not Applicable (only one option exists)
- Default variety: Not Applicable

### Rules for Wheat
- Wheat received via road (LRT) in non-railway siding godowns (Sheds 2, 16, 17) always has variety "Not Applicable"
- For DSR, DSI, DDR reports: ALWAYS include variety=Not Applicable when commodity is Wheat
- If variety is not set for Wheat, the report returns no data — validation error appears
- The Variety dropdown for Wheat has only ONE option: "Not Applicable" — auto-select it

## Rice

- Portal name: FRK Raw Rice (NOT just "Rice" — must use the full name as shown on portal)
- Available varieties: Common, Grade A (two options)
- Default variety: none — must be specified

### Rules for Rice
- Rice is listed as "FRK Raw Rice" on AnnaDarpan portal
- Must specify variety when querying rice reports: either "Common" or "Grade A"
- NEVER fetch Rice without a variety — the portal returns no data (blank report)
- AUTO-FETCH RULE: If user asks about Rice and does NOT specify variety, automatically fetch BOTH varieties:
  1. First fetch with variety=Common
  2. Then fetch with variety=Grade A
  3. Sum both results for the final answer
- Do NOT ask the user to specify variety — always auto-expand to both varieties

## General Variety Rules

- Variety dropdown options load asynchronously after Commodity is selected (AJAX)
- Always wait for Variety options to appear before selecting — may take 3-10 seconds
- For Wheat: auto-select "Not Applicable" (only option)
- For Rice: if variety specified by user — select it; if not specified — fetch both "Common" then "Grade A" and sum

# Wheat Stock Details by Crop Year

## Wheat — Crop Year 2026-27
- Commodity: Wheat
- Variety: Not Applicable
- Crop Year: 2026-27
- Specification: MP Wheat URS LL UPTO 50

## Wheat — Crop Year 2025-26
- Commodity: Wheat
- Variety: Not Applicable
- Crop Year: 2025-26
- Specification: FAQ Wheat 2025-26

## Wheat — Crop Year 2024-25
- Commodity: Wheat
- Variety: Not Applicable
- Crop Year: 2024-25
- Specification: Wheat RMS 2024-25

# FRK Raw Rice Stock Details by Crop Year

## FRK Raw Rice — Crop Year 2024-25 — Common
- Commodity: FRK Raw Rice
- Variety: Common
- Crop Year: 2024-25
- Specification: FAQ - 216460

## FRK Raw Rice — Crop Year 2024-25 — Grade A
- Commodity: FRK Raw Rice
- Variety: Grade A
- Crop Year: 2024-25
- Specification: FAQ - 216461
