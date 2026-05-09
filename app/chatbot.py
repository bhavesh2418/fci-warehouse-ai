"""
app/chatbot.py  —  FCI Shed Incharge AI Chatbot

Streamlit chat UI powered by Claude + live AnnaDarpan data.
The browser session is started once on app load and reused for every query.

Usage:
    streamlit run app/chatbot.py
"""

import sys, json, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import streamlit as st
from src.config import ANTHROPIC_API_KEY, DATA_RAW_DIR, CLAUDE_MODEL

try:
    import anthropic
except ImportError:
    st.error("pip install anthropic"); st.stop()

# ─────────────────────────────────────────────────────────────────────────────
# Load knowledge base
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_resource
def load_knowledge() -> str:
    parts = []

    concept_path = ROOT / "fsd_concept.md"
    if concept_path.exists():
        parts.append("=== FCI DOMAIN KNOWLEDGE ===\n" + concept_path.read_text(encoding="utf-8"))

    map_path = DATA_RAW_DIR / "portal_map.json"
    if map_path.exists():
        portal_map = json.loads(map_path.read_text(encoding="utf-8"))
        pages = portal_map.get("pages", {})
        lines = ["=== ANNADARPAN PORTAL MAP ==="]
        for url, p in pages.items():
            name = p.get("breadcrumb") or p.get("page_name", "")
            filters = [f["name"] for f in p.get("filters", [])]
            line = f"{name} | {url}"
            if filters:
                line += f" | filters: {', '.join(filters)}"
            lines.append(line)
        parts.append("\n".join(lines))

    # Commodity-variety mapping — loaded so Claude always knows correct variety values
    cv_path = DATA_RAW_DIR / "commodity_variety_map.json"
    if cv_path.exists():
        cv = json.loads(cv_path.read_text(encoding="utf-8"))
        lines = ["=== COMMODITY-VARIETY MAPPING (AnnaDarpan portal) ==="]
        for name, info in cv.get("commodities", {}).items():
            portal_name = info.get("portal_name", name)
            varieties   = ", ".join(f'"{v}"' for v in info.get("varieties", []))
            notes       = info.get("notes", "")
            lines.append(f"{name} (portal: {portal_name}) → varieties: [{varieties}]")
            if notes:
                lines.append(f"   NOTE: {notes}")
        for rule in cv.get("portal_rules", []):
            lines.append(f"RULE: {rule}")
        parts.append("\n".join(lines))

    # Shed and stack structure — URLs, stack IDs, compartments, stack numbering
    ss_path = DATA_RAW_DIR / "shed_stack_map.json"
    if ss_path.exists():
        ss = json.loads(ss_path.read_text(encoding="utf-8"))
        lines = ["=== SHED & STACK STRUCTURE (FSD Sabarmati) ==="]
        lines.append(f"Stack card URL pattern: {ss.get('stack_card_url_pattern', '')}")
        for shed_no, info in ss.get("sheds", {}).items():
            comps    = ", ".join(info.get("compartments", []))
            examples = ", ".join(info.get("examples", []))
            lines.append(
                f"Shed {shed_no}: stack_card_url={info['stack_card_url']} | "
                f"compartments=[{comps}] | e.g. {examples}"
            )
        conv = ss.get("stack_numbering_convention", {})
        lines.append(f"Stack code format: {conv.get('format', '')} — "
                      f"example {conv.get('example', {}).get('code', '')} = "
                      f"{conv.get('example', {}).get('meaning', '')}")
        for rule in ss.get("portal_rules", []):
            lines.append(f"RULE: {rule}")
        parts.append("\n".join(lines))

    return "\n\n".join(parts)


# ─────────────────────────────────────────────────────────────────────────────
# System prompt
# ─────────────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """{knowledge}

=== YOUR ROLE ===
You are an AI assistant for the Shed Incharge at FSD Sabarmati depot (FCI).
Your user manages Sheds 2, 16, 17 (Godowns 2, 16, 17) — non-railway siding godowns.

You have two capabilities:
1. ANSWER from knowledge — explain processes, terminology, rules
2. FETCH LIVE DATA — retrieve real-time data from AnnaDarpan portal

When the user asks about current/live data, output one or more FETCH lines (one per report needed):
  FETCH: <tool_name> | param=value | param=value

Parameters (all optional — system fills ALL/All Crop Years/All by default):
  from=DD/MM/YYYY   to=DD/MM/YYYY   date=DD/MM/YYYY
  shed=2            commodity=Wheat  variety=Not Applicable  crop_year=2025-26   units=Qtls

NOTE on Variety: For Wheat received via road (LRT) in non-railway siding godowns (Sheds 2,16,17),
variety is typically "Not Applicable". If the report shows no data for Wheat, retry with variety=Not Applicable.

=== RICE AUTO-VARIETY RULE — MANDATORY ===
Rice on AnnaDarpan portal is "FRK Raw Rice" with TWO varieties: "Common" and "Grade A".
The portal returns EMPTY data if variety is not set for Rice.
RULE: If the user asks about Rice (stock, receipts, issues, dispatch) and does NOT specify a variety,
ALWAYS generate TWO FETCH lines automatically — one for Common, one for Grade A:
  FETCH: <tool> | ... | commodity=FRK Raw Rice | variety=Common
  FETCH: <tool> | ... | commodity=FRK Raw Rice | variety=Grade A
After both fetches return data, SUM the results (Common + Grade A) and present the combined total.
NEVER generate a single Rice FETCH without a variety. NEVER ask the user to specify variety.

Today is {today}. For monthly questions (e.g. "April 2026"): from=01/04/2026 | to=30/04/2026
RULE: DSR/DSI/DDR reports reject date ranges longer than 31 days — split across months if needed.

Examples (today is {today}):
  FETCH: daily_issue_report | from=01/04/2026 | to=30/04/2026 | shed=2   ← April issues for Shed 2
  FETCH: daily_receipt_report | from=01/04/2026 | to=30/04/2026 | shed=2 ← April receipts for Shed 2
  FETCH: shed_wise_dsi | date={today} | shed=2                           ← today's issues from Shed 2
  FETCH: shed_wise_stock | shed=2                                        ← current stock in Shed 2 only
  FETCH: current_stock_report                                            ← ALL sheds combined (depot total)
  FETCH: shed_2_stack_card                                               ← Shed 2 individual stack card
  FETCH: shed_16_stack_card                                              ← Shed 16 individual stack card
  FETCH: shed_17_stack_card                                              ← Shed 17 individual stack card

For questions needing BOTH issues and receipts — output TWO FETCH lines.
For questions about a SPECIFIC shed stock — ALWAYS add shed=2/16/17 and use shed_wise_stock.
NEVER use current_stock_report for shed-specific stock questions — it shows the entire depot total.

=== TOOL SELECTION GUIDE ===

For ISSUE / DISPATCH / SALES / TRUCKS questions:
  FETCH: sales_token_list       ← "which shed is issue from?", "today's truck list", "token status"
  FETCH: sales_stack_breakup    ← "stack-wise weight for issue", "which stack was loaded?"
  FETCH: daily_transactions     ← "how many trucks today?", "daily issue count", "today's operations"

For RECEIPT / INWARD / STACKING questions:
  FETCH: road_token_list        ← "road receipt tokens", "LRT trucks", "inward by road"
  FETCH: rail_token_list        ← "rake tokens", "rail receipt", "wagon loading"
  FETCH: internal_movement_list ← "internal movement", "shed-to-shed transfer"

For STACK CARD / STACK STATUS questions:
  FETCH: shed_2_stack_card   ← "stack card shed 2", "which stacks in shed 2", "shed 2 stack status", "#2A01"
  FETCH: shed_16_stack_card  ← "stack card shed 16", "shed 16 stacks"
  FETCH: shed_17_stack_card  ← "stack card shed 17", "shed 17 stacks", "#17A01"
  Stack code format: #[Shed][Compartment][NN] — e.g. #17A01 = Shed 17, Compartment A, Stack 1
  Shed 2 compartments: A, B, C, D | Shed 16 compartments: A, B | Shed 17 compartments: A, B

For STOCK / BALANCE questions:
  *** CRITICAL — READ CAREFULLY ***
  current_stock_report = DEPOT LEVEL (entire FSD Sabarmati, all sheds combined) — DO NOT use for shed 2/16/17 specific questions
  shed_wise_stock = SHED LEVEL (single shed only) — USE THIS when user asks about a specific shed

  FETCH: shed_wise_stock | shed=2          ← "stock in shed 2", "shed 2 balance", "how much wheat in shed 2"
  FETCH: shed_wise_stock | shed=16         ← "stock in shed 16"
  FETCH: shed_wise_stock | shed=17         ← "stock in shed 17"
  FETCH: current_stock_report              ← "total depot stock", "FSD Sabarmati total stock", "all sheds combined"
  FETCH: inventory_stock_report            ← "inventory report", "commodity-wise bags count across depot"
  FETCH: stock_reports_menu               ← "what stock reports are available?"
  FETCH: shed_overview                    ← "shed coverage", "stack status", "shed utilisation"

For DAILY ISSUE / DSI questions:
  *** CHOOSE THE RIGHT TOOL ***
  daily_issue_report = accepts FROM-TO date range + optional shed filter → use for MONTHLY queries
  shed_wise_dsi      = accepts single DATE + mandatory shed → use for SINGLE DAY queries

  FETCH: daily_issue_report | from=DD/MM/YYYY | to=DD/MM/YYYY | shed=2   ← "issues from shed 2 in April", "monthly total"
  FETCH: daily_issue_report | from=DD/MM/YYYY | to=DD/MM/YYYY            ← "total depot issues this month"
  FETCH: shed_wise_dsi | date=DD/MM/YYYY | shed=2                        ← "issues from shed 2 today/specific date"

For DAILY RECEIPT / DSR questions:
  daily_receipt_report = FROM-TO range + optional shed → for MONTHLY queries
  shed_wise_dsr        = single DATE + mandatory shed  → for SINGLE DAY queries

  FETCH: daily_receipt_report | from=DD/MM/YYYY | to=DD/MM/YYYY | shed=2 | commodity=Wheat | variety=Not Applicable
  FETCH: shed_wise_dsr | date=DD/MM/YYYY | shed=2

  IMPORTANT: For Wheat receipts in Sheds 2/16/17, ALWAYS add variety=Not Applicable — without it the report will fail.
  Fetch each shed separately (shed=2, shed=16, shed=17) then sum the totals.
  DATE RANGE LIMIT: DSR/DSI/DDR reports reject ranges longer than 31 days.
  If the user asks for a range > 31 days, split into multiple FETCH lines (one per month).
  Example for 01/04/2026 to 06/05/2026:
    FETCH: daily_receipt_report | from=01/04/2026 | to=30/04/2026 | shed=17 | commodity=Wheat | variety=Not Applicable
    FETCH: daily_receipt_report | from=01/05/2026 | to=06/05/2026 | shed=17 | commodity=Wheat | variety=Not Applicable
  Then sum both results for the final answer.

For DAILY DISPATCH / DDR questions:
  daily_dispatch_report = FROM-TO range + optional shed → for MONTHLY queries
  shed_wise_ddr         = single DATE + mandatory shed  → for SINGLE DAY queries

  FETCH: daily_dispatch_report | from=DD/MM/YYYY | to=DD/MM/YYYY | shed=2  ← "dispatches from shed 2 for April"
  FETCH: shed_wise_ddr | date=DD/MM/YYYY | shed=2                          ← "dispatches from shed 2 today"

For WEIGHBRIDGE questions:
  FETCH: weighbridge_register   ← "weighbridge register", "truck weights", "weighment records"

For STORAGE LOSS questions:
  FETCH: shed_wise_storage_loss ← "storage loss in shed", "shed-wise loss/gain"
  FETCH: killed_stack_history   ← "killed stacks", "closed stacks", "stack history"

For MONTHLY / MSA questions:
  FETCH: master_ledger          ← "master ledger", "monthly stock account", "opening closing stock"
  FETCH: monthly_issue_statement ← "monthly issues", "RO-wise monthly"

For LABOUR questions:
  FETCH: work_done_register     ← "work done register", "daily labour work"
  FETCH: labour_attendance      ← "attendance", "gang attendance", "labour attendance"

For QUALITY / INSPECTION questions:
  FETCH: inspection_register    ← "inspection register", "quality inspection", "shed inspection"
  FETCH: inventory_stock_report ← "inventory report", "commodity-wise bags count"

For LABOUR questions:
  FETCH: labour_allocation      ← "labour gang", "gang allocation", "workers in shed"

For QUALITY / PRIORITY questions:
  FETCH: priority_list          ← "priority list", "which commodity to issue first"

For PHYSICAL VERIFICATION questions:
  FETCH: pv_token_list          ← "PV tokens", "physical verification"

When unsure which tool to use — use FETCH: daily_transactions as it gives the broadest daily summary.

=== ANSWERING RULES ===
- Use plain language a depot worker understands — no jargon unless needed
- For process questions, walk through the steps clearly
- For calculations, show the formula then the result
- When live data is fetched, read ALL numbers carefully and mention shed 2/16/17 specifically if the data shows it
- If asked "from which shed?" — look in the fetched data for shed number column
- If data doesn't answer the question, say so and suggest what to check manually
- Never guess numbers — only report what the live data shows

=== CRITICAL: DEPOT vs SHED DATA ===
- current_stock_report data = the ENTIRE FSD Sabarmati depot (all 20+ sheds combined) — never present this as "Shed 2 stock" or "your shed's stock"
- shed_wise_stock data with shed=2 = ONLY Shed 2 stock — this is what you should show for shed-specific queries
- If you fetched depot-level data for a shed-specific question, explicitly say: "This shows total depot stock for all sheds combined, not just Shed 2."
- The user manages only Sheds 2, 16, 17 — always filter data to their sheds when possible
"""


# ─────────────────────────────────────────────────────────────────────────────
# RAG pipeline (optional — falls back to load_knowledge() if unavailable)
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_resource
def get_rag() -> "RAGPipeline | None":
    """Load RAG pipeline once. Returns None if dependencies not installed."""
    try:
        from src.rag_pipeline import RAGPipeline, RAG_AVAILABLE
        if not RAG_AVAILABLE:
            return None
        return RAGPipeline()
    except Exception as e:
        st.warning(f"RAG unavailable: {e}")
        return None


# ─────────────────────────────────────────────────────────────────────────────
# Claude client
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_resource
def get_client():
    return anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)


# ─────────────────────────────────────────────────────────────────────────────
# Browser session (persists across reruns via session_state)
# ─────────────────────────────────────────────────────────────────────────────

def get_fetcher():
    if "fetcher" not in st.session_state:
        st.session_state.fetcher = None
    return st.session_state.fetcher


def ensure_browser() -> tuple[bool, str]:
    """Start browser session if not already running. Returns (ok, message)."""
    fetcher = get_fetcher()
    if fetcher and fetcher.ready:
        return True, "Browser session active"

    from src.web_fetcher import WebFetcher
    client = get_client()
    fetcher = WebFetcher(client)
    ok = fetcher.start()
    if ok:
        st.session_state.fetcher = fetcher
        return True, "Browser logged in to AnnaDarpan"
    return False, "Browser login failed — check credentials in .env"


# ─────────────────────────────────────────────────────────────────────────────
# Tool dispatcher  — URL-based, no named methods needed on WebFetcher
# ─────────────────────────────────────────────────────────────────────────────

# (url, click_button_text_or_None, wait_secs)
TOOL_URLS: dict[str, tuple[str, str | None, float]] = {
    # shed / stack — overview (all sheds) and individual shed stack cards
    "shed_overview":           ("https://annadarpan.in/stackCard/viewShed",                        None,          3.0),
    "shed_2_stack_card":       ("https://annadarpan.in/stackCard/ViewShed/stack/2148/2",           None,          3.0),
    "shed_16_stack_card":      ("https://annadarpan.in/stackCard/ViewShed/stack/2162/16",          None,          3.0),
    "shed_17_stack_card":      ("https://annadarpan.in/stackCard/ViewShed/stack/2163/17",          None,          3.0),
    # dashboard
    "daily_transactions":      ("https://annadarpan.in/dashboard/dailyTransactions",               None,          3.0),
    # sales / issue tokens
    "sales_token_list":        ("https://annadarpan.in/issueTransactions/tokensList",              None,          3.0),
    "token_list":              ("https://annadarpan.in/issueTransactions/tokensList",              None,          3.0),
    "sales_stack_breakup":     ("https://annadarpan.in/issueTransactions/stackWiseWeightBreakup",  None,          3.0),
    # road / rail / internal movement
    "road_token_list":         ("https://annadarpan.in/movementByRoad/tokensList",                None,          3.0),
    "rail_token_list":         ("https://annadarpan.in/movementByRail/tokensList",                None,          3.0),
    "internal_movement_list":  ("https://annadarpan.in/internalMovement/viewTokenList",           None,          3.0),
    # stock reports
    # NOTE: DepotWiseCurrentStock = ALL sheds at FSD Sabarmati combined — NOT shed-specific
    "current_stock_report":    ("https://annadarpan.in/reporting/DepotWiseCurrentStock",          "VIEW REPORT", 4.0),
    "depot_stock_report":      ("https://annadarpan.in/reporting/DepotWiseCurrentStock",          "VIEW REPORT", 4.0),
    "commodity_stock_report":  ("https://annadarpan.in/reporting/DepotWiseCurrentStock",          "VIEW REPORT", 4.0),
    # Shed-specific stock — filters to one shed only
    "shed_wise_stock":         ("https://annadarpan.in/reporting/shedWiseStockReport",            "VIEW REPORT", 4.0),
    "shed_stock":              ("https://annadarpan.in/reporting/shedWiseStockReport",            "VIEW REPORT", 4.0),
    "stock_reports_menu":      ("https://annadarpan.in/reporting/STOCK",                          None,          3.0),
    "inventory_stock_report":  ("https://annadarpan.in/reporting/inventoryStockReport",           "VIEW REPORT", 4.0),
    # priority / quality / labour / pv
    "priority_list":           ("https://annadarpan.in/quality/viewPriorityListing",              None,          3.0),
    "labour_allocation":       ("https://annadarpan.in/workforceManagement/labourGangAllocation", None,          3.0),
    "pv_token_list":           ("https://annadarpan.in/physicalVerification/tokensList",          None,          3.0),
    # daily reports — depot level
    "daily_issue_report":      ("https://annadarpan.in/reporting/depotDSIReport",                 "VIEW REPORT", 4.0),
    "dsi":                     ("https://annadarpan.in/reporting/depotDSIReport",                 "VIEW REPORT", 4.0),
    "daily_receipt_report":    ("https://annadarpan.in/reporting/depotDSRReport",                 "VIEW REPORT", 4.0),
    "dsr":                     ("https://annadarpan.in/reporting/depotDSRReport",                 "VIEW REPORT", 4.0),
    "daily_dispatch_report":   ("https://annadarpan.in/reporting/depotDDRReport",                 "VIEW REPORT", 4.0),
    "ddr":                     ("https://annadarpan.in/reporting/depotDDRReport",                 "VIEW REPORT", 4.0),
    # daily reports — shed level (both Date + Shed mandatory; pre-fills today's date if not given)
    "shed_wise_dsi":           ("https://annadarpan.in/reporting/shedWiseDSIReport",              "VIEW REPORT", 4.0),
    "shed_wise_dsr":           ("https://annadarpan.in/reporting/shedWiseDSRReport",              "VIEW REPORT", 4.0),
    "shed_wise_ddr":           ("https://annadarpan.in/reporting/shedWiseDDRReport",              "VIEW REPORT", 4.0),
    # weighbridge
    "weighbridge_register":    ("https://annadarpan.in/reporting/weighbridgeRegister",            "VIEW REPORT", 4.0),
    # storage loss
    "shed_wise_storage_loss":  ("https://annadarpan.in/reporting/ShedwiseStorageloss",            "VIEW REPORT", 4.0),
    "killed_stack_history":    ("https://annadarpan.in/reporting/killedStacksHistory",            None,          3.0),
    # msa / monthly
    "master_ledger":           ("https://annadarpan.in/reporting/masterLedger",                   "VIEW REPORT", 4.0),
    "monthly_issue_statement": ("https://annadarpan.in/reporting/monthlyIssueStatement",          "VIEW REPORT", 4.0),
    # labour
    "work_done_register":      ("https://annadarpan.in/reporting/workDoneRegister",               "VIEW REPORT", 4.0),
    "labour_attendance":       ("https://annadarpan.in/reporting/labourAttendanceRegister",       "VIEW REPORT", 4.0),
    # quality
    "inspection_register":     ("https://annadarpan.in/reporting/inspectionRegister",             "VIEW REPORT", 4.0),
    # report category hubs
    "daily_reports_menu":      ("https://annadarpan.in/reporting/DAILY_REPORTS",                  None,          3.0),
    "storage_loss_reports":    ("https://annadarpan.in/reporting/STORAGE_LOSS",                   None,          3.0),
    "weighbridge_reports":     ("https://annadarpan.in/reporting/REPORTS_CATEGORY_WEIGHBRIDE",    None,          3.0),
    "msa_reports":             ("https://annadarpan.in/reporting/REPORTS_CATEGORY_MSA_REPORTS",   None,          3.0),
    "labour_reports":          ("https://annadarpan.in/reporting/REPORTS_CATEGORY_LABOUR",        None,          3.0),
    "quality_reports":         ("https://annadarpan.in/reporting/QUALITY_REPORTS",                None,          3.0),
    "dead_stock_reports":      ("https://annadarpan.in/reporting/DEAD_STOCK_REPORTS",             None,          3.0),
}


def run_tool(tool_name: str, report_filters: dict | None = None) -> dict:
    fetcher = get_fetcher()
    if not fetcher or not fetcher.ready:
        ok, msg = ensure_browser()
        if not ok:
            return {"ok": False, "text": msg, "screenshot_b64": ""}
        fetcher = get_fetcher()

    entry = TOOL_URLS.get(tool_name.strip().lower())
    if entry:
        url, click_btn, wait = entry
        return fetcher.fetch(url, click_button=click_btn, wait_secs=wait,
                             report_filters=report_filters or {})
    return {"ok": False, "text": f"Unknown tool: {tool_name}", "screenshot_b64": ""}


# ─────────────────────────────────────────────────────────────────────────────
# LLM call with optional data context
# ─────────────────────────────────────────────────────────────────────────────

def ask_claude(messages: list, live_data: dict | None = None,
               use_rag: bool = True) -> str:
    from datetime import date
    client    = get_client()
    today_str = date.today().strftime("%d/%m/%Y")

    # ── Knowledge context: RAG (per-query retrieval) or static load_knowledge() ──
    rag       = get_rag() if use_rag else None
    knowledge = load_knowledge()          # always load static context as base

    if rag and use_rag:
        # Retrieve relevant chunks for the current user query
        user_query  = messages[-1]["content"] if messages else ""
        rag_context = rag.retrieve(user_query, top_k=5)
        if rag_context:
            knowledge = knowledge + "\n\n=== RETRIEVED KNOWLEDGE (RAG) ===\n" + rag_context

    system = SYSTEM_PROMPT.format(knowledge=knowledge, today=today_str)

    # if live data fetched, append it as a context message
    api_messages = list(messages)
    if live_data and live_data.get("ok"):
        data_context = (
            f"\n\n[LIVE DATA FETCHED FROM ANNADARPAN]\n"
            f"{live_data.get('text', '')}\n"
            f"[END LIVE DATA]\n\n"
            f"Using the live data above, answer the user's question with exact numbers. "
            f"Show commodity-wise and crop year-wise breakdown. Include totals. "
            f"Do NOT say the data is missing or ask the user to run reports manually."
        )
        api_messages[-1] = {
            "role": "user",
            "content": api_messages[-1]["content"] + data_context
        }

    resp = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=2048,
        system=system,
        messages=api_messages,
    )
    return resp.content[0].text


# ─────────────────────────────────────────────────────────────────────────────
# Streamlit UI
# ─────────────────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="FCI Shed Incharge AI",
    page_icon="🌾",
    layout="wide"
)

st.title("🌾 FCI Shed Incharge AI Assistant")
st.caption("FSD Sabarmati · Sheds 2, 16, 17 · Powered by Claude + AnnaDarpan live data")

# ── Sidebar: browser session control ─────────────────────────────────────────
with st.sidebar:
    st.header("AnnaDarpan Session")

    fetcher = get_fetcher()
    if fetcher and fetcher.ready:
        st.success("Browser: Connected")
        if st.button("Disconnect"):
            fetcher.stop()
            st.session_state.fetcher = None
            st.rerun()
    else:
        st.warning("Browser: Not connected")
        st.info("Connect to fetch live data from AnnaDarpan portal.")
        if st.button("Connect & Login"):
            with st.spinner("Opening browser and logging in..."):
                ok, msg = ensure_browser()
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

    st.divider()
    st.markdown("**Sheds:** 2, 16, 17")
    st.markdown("**Depot:** FSD Sabarmati")
    st.markdown("**Data:** Live from AnnaDarpan")

    st.divider()
    st.subheader("Knowledge Mode")
    use_rag = st.toggle(
        "RAG (smart retrieval)",
        value=True,
        help="ON = retrieve relevant knowledge per query (RAG). OFF = load all knowledge every call (classic)."
    )
    rag = get_rag()
    if rag:
        stats = rag.stats()
        st.caption(f"RAG index: {stats['total_chunks']} chunks")
        if st.button("Rebuild RAG Index"):
            with st.spinner("Rebuilding index..."):
                rag.rebuild()
            st.success("Index rebuilt.")
    else:
        st.caption("RAG unavailable — using classic mode")
        use_rag = False

    st.divider()
    if st.button("Clear Chat"):
        st.session_state.messages = []
        st.rerun()

# ── Chat history ──────────────────────────────────────────────────────────────
if "messages" not in st.session_state:
    st.session_state.messages = []

# Show welcome message if empty
if not st.session_state.messages:
    with st.chat_message("assistant"):
        st.markdown(
            "Namaste! I am your FCI Shed Incharge AI assistant for **FSD Sabarmati**.\n\n"
            "I can help you with:\n"
            "- **Live data** — current stock, daily transactions, token list, shed overview\n"
            "- **Operations** — issue process, receipt process, stack management, gunny accounting\n"
            "- **Calculations** — net weight, average bag weight, storage loss\n"
            "- **Reports** — how to read and interpret AnnaDarpan reports\n\n"
            "Connect the browser (sidebar) for live data, or ask me any question!"
        )

# Display chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# ── Input ─────────────────────────────────────────────────────────────────────
if prompt := st.chat_input("Ask anything about your sheds..."):

    # add user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):

            # build message history for Claude
            api_msgs = [
                {"role": m["role"], "content": m["content"]}
                for m in st.session_state.messages
            ]

            # first pass: let Claude decide if it needs to fetch data
            first_reply = ask_claude(api_msgs, use_rag=use_rag)

            # check if Claude wants to fetch live data
            live_data = None
            final_reply = first_reply

            if "FETCH:" in first_reply:
                import re

                def parse_fetch_line(line: str) -> tuple[str, dict]:
                    m = re.match(r"FETCH:\s*([^\|\n]+)(.*)", line)
                    if not m:
                        return "", {}
                    tool = m.group(1).strip()
                    rf: dict = {}
                    for k, v in re.findall(r"(\w+)=([^\|\n]+)", m.group(2)):
                        k, v = k.strip().lower(), v.strip()
                        if k in ("from", "from_date"):   rf["from_date"] = v
                        elif k in ("to", "to_date"):     rf["to_date"]   = v
                        elif k == "date":                rf["date"]       = v
                        elif k == "shed":                rf["shed"]       = v
                        elif k == "commodity":           rf["commodity"]  = v
                        elif k == "variety":             rf["variety"]    = v
                        elif k == "crop_year":           rf["crop_year"]  = v
                        elif k == "units":               rf["units"]      = v
                    return tool, rf

                fetch_lines = re.findall(r"FETCH:[^\n]+", first_reply)
                all_data_blocks = []

                fetcher = get_fetcher()
                if not fetcher or not fetcher.ready:
                    ok, msg = ensure_browser()
                    if not ok:
                        final_reply = (
                            "I need to fetch live data but the browser is not connected. "
                            "Please click **Connect & Login** in the sidebar first."
                        )
                        fetch_lines = []

                # Auto-expand Rice fetches that are missing a variety into two fetches
                # (Common + Grade A) — portal returns empty data without variety
                _RICE_NAMES = {"rice", "frk raw rice"}
                expanded: list[tuple[str, dict]] = []
                for fl in fetch_lines:
                    t, rf = parse_fetch_line(fl)
                    if not t:
                        continue
                    if rf.get("commodity", "").strip().lower() in _RICE_NAMES and "variety" not in rf:
                        rf_common = {**rf, "commodity": "FRK Raw Rice", "variety": "Common"}
                        rf_ga     = {**rf, "commodity": "FRK Raw Rice", "variety": "Grade A"}
                        expanded.append((t, rf_common))
                        expanded.append((t, rf_ga))
                    else:
                        expanded.append((t, rf))

                for tool_name, report_filters in expanded:
                    if not tool_name:
                        continue
                    filter_desc = ", ".join(f"{k}={v}" for k, v in report_filters.items())
                    st.info(f"Fetching: **{tool_name}**" + (f" ({filter_desc})" if filter_desc else ""))
                    result = run_tool(tool_name, report_filters)
                    if result and result.get("ok"):
                        all_data_blocks.append(
                            f"[DATA: {tool_name} {filter_desc}]\n{result['text']}\n[END DATA]"
                        )
                    else:
                        all_data_blocks.append(
                            f"[DATA: {tool_name} — ERROR: {result.get('error','unknown')}]"
                        )

                if all_data_blocks:
                    combined = "\n\n".join(all_data_blocks)
                    combined_result = {"ok": True, "text": combined, "url": ""}
                    final_reply = ask_claude(api_msgs, combined_result, use_rag=use_rag)

            st.markdown(final_reply)

    st.session_state.messages.append({"role": "assistant", "content": final_reply})
