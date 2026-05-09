# AnnaDarpan Portal Rules — FSD Sabarmati

## Date Range Limits
- DSR, DSI, DDR reports: maximum 31 days per request
- If user asks for more than 31 days, split into monthly FETCH calls
- Example for April 1 to May 6: two FETCH calls — April (01/04 to 30/04) and May (01/05 to 06/05)
- Then sum the results for the final answer

## Depot vs Shed Level — CRITICAL DISTINCTION

### Depot Level (ALL sheds at FSD Sabarmati combined)
- current_stock_report → DepotWiseCurrentStock URL
- daily_issue_report   → depotDSIReport URL
- daily_receipt_report → depotDSRReport URL
- daily_dispatch_report → depotDDRReport URL
- DO NOT use depot-level reports for Shed 2 / 16 / 17 specific questions

### Shed Level (single shed only)
- shed_wise_stock → shedWiseStockReport (use shed=2, shed=16, or shed=17)
- shed_wise_dsi   → shedWiseDSIReport (single date + shed mandatory)
- shed_wise_dsr   → shedWiseDSRReport (single date + shed mandatory)
- shed_wise_ddr   → shedWiseDDRReport (single date + shed mandatory)
- ALWAYS use shed-level reports when user asks about a specific shed

## Report Filter Rules

### DSR (Daily Statement of Receipts)
- Required filters: From Date, To Date, Commodity, Variety, Crop Year, Shed, Units
- For Wheat: variety = "Not Applicable" (mandatory)
- For Rice: variety = "Common" or "Grade A" (mandatory)
- Fetch each shed separately (shed=2, shed=16, shed=17) then sum for combined total

### DSI (Daily Statement of Issues)
- Required filters: From Date, To Date, Commodity, Shed, Units
- Variety required for Wheat: "Not Applicable"

### DDR (Daily Dispatch Report)
- Required filters: From Date, To Date, Shed

### Current Stock Report
- No date needed — shows current live stock
- shed_wise_stock requires shed number filter

## Units
- Default: Qtls (quintals) — always use Qtls unless user asks for Mtons
- Portal default shows Mtons — always change to Qtls in filter before VIEW REPORT

## Crop Year
- Default: All Crop Years — use this unless user specifies a particular year
- Format example: 2025-26, 2024-25

## Daily Transactions
- Use daily_transactions for: "how many trucks today", "today's operations", "daily count"
- Shows real-time summary of truck/rake/offtake counts
