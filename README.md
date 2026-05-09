# FCI Shed Incharge AI — AnnaDarpan Warehouse Intelligence

> An AI-powered chatbot that gives a Food Corporation of India (FCI) Shed Incharge real-time answers from the AnnaDarpan government portal — combining Claude AI, Retrieval-Augmented Generation (RAG), and a Selenium Vision Agent to fully automate complex government portal interactions.

[![Python](https://img.shields.io/badge/Python-3.11+-blue)](https://python.org)
[![AI](https://img.shields.io/badge/AI-Claude%20Sonnet%20%2B%20Haiku-purple)](https://anthropic.com)
[![RAG](https://img.shields.io/badge/RAG-ChromaDB%20%2B%20sentence--transformers-green)](https://www.sbert.net/)
[![UI](https://img.shields.io/badge/UI-Streamlit-red)](https://streamlit.io)
[![Automation](https://img.shields.io/badge/Automation-Selenium%20%2B%20Vision%20Agent-orange)](https://selenium.dev)

---

## Why This Project Exists

FCI depot workers spend hours manually navigating the AnnaDarpan government portal to answer simple questions:

- *"How much wheat stock is in Shed 16?"*
- *"What was the total rice receipt in April?"*
- *"How many trucks were dispatched today?"*

Every report requires navigating menus, selecting multiple dropdowns (Commodity, Variety, Crop Year, Shed, Units), reading tables, and mentally summing rows across sheds and dates.

**This project replaces that entire workflow with a single chat message.**

---

## What It Does

| Capability | Details |
|---|---|
| **Live data fetching** | Logs into AnnaDarpan, navigates to any report page, fills all filter dropdowns, and returns extracted table data |
| **Natural language queries** | *"How much wheat did Shed 2 receive in April?"* → fetches DSR report, extracts totals, answers in plain language |
| **Vision Agent dropdown automation** | Claude Haiku reads live screenshots and drives MUI React dropdowns that resist standard Selenium automation |
| **RAG knowledge base** | Retrieves relevant domain knowledge (portal rules, commodity specs, shed structure) per query using local embeddings |
| **Rice auto-expansion** | Rice queries without a variety automatically fetch both Common and Grade A, then sum the results |
| **Multi-shed aggregation** | Fetches Shed 2, 16, 17 separately and aggregates; auto-splits queries that exceed the portal's 31-day limit |

---

## System Architecture

```
User types question
        │
        ▼
┌──────────────────┐    system prompt + RAG context    ┌──────────────────────┐
│   Streamlit UI   │ ──────────────────────────────►   │  Claude AI (Sonnet)  │
│  app/chatbot.py  │ ◄──────────────────────────────   │  decides: answer or  │
└──────────────────┘       FETCH: tool | params         │  FETCH live data     │
        │                                               └──────────────────────┘
        │  FETCH lines parsed
        │  Rice auto-expanded → 2 fetches if no variety
        ▼
┌──────────────────┐
│  Tool Dispatcher │   looks up report URL in TOOL_URLS dict
│  run_tool()      │
└──────────────────┘
        │
        ▼
┌──────────────────────────────────────────────────────────────────┐
│           WebFetcher  —  src/web_fetcher.py                      │
│                                                                  │
│  1. Navigate to report URL (Selenium)                            │
│  2. Vision Agent loop (Claude Haiku):                            │
│       screenshot → JSON action → ActionChains execute            │
│  3. Select all dropdowns: Commodity, Variety, Shed, Units …      │
│  4. Click VIEW REPORT button                                     │
│  5. Wait for table to render → extract text                      │
└──────────────────────────────────────────────────────────────────┘
        │
        │  raw table text returned
        ▼
┌──────────────────┐
│  Claude AI       │   reads data + injects knowledge → final answer
│  (second call)   │
└──────────────────┘
        │
        ▼
   Answer shown in chat
```

**RAG pipeline** runs on every user message — `RAGPipeline.retrieve()` embeds the query, searches ChromaDB, and injects the top-5 most relevant knowledge chunks into the system prompt before Claude responds.

---

## Key Technical Challenges Solved

### Challenge 1: MUI React Dropdown Automation

Government portals built with Material UI use React synthetic events. `element.click()` in Selenium does nothing. Standard XPath and JavaScript injection both failed to open dropdowns.

**Solution — Hybrid Claude Vision + ActionChains agent:**
- Claude Haiku receives a screenshot each step and returns a JSON action (`click_dropdown`, `click_option`, `all_done`)
- `_find_and_click_dropdown()` uses `aria-labelledby` detection first, XPath fallback second, then fires real browser mouse events via `ActionChains`
- **Direct-select** after listbox appears (no second Claude round-trip) eliminates the race condition where the listbox closes before the next screenshot is taken

### Challenge 2: Rice Variety Portal Behaviour

The AnnaDarpan portal returns **empty data silently** if Variety is not set for Rice (FRK Raw Rice). Users never say "Common" or "Grade A" in a natural language query.

**Solution — Three-layer fix:**
1. **System prompt rule** — Claude always generates two FETCH lines when Rice variety is unspecified
2. **Code-level auto-expansion** — The FETCH parser expands any Rice fetch without a variety into two calls (`variety=Common` + `variety=Grade A`) before any browser action
3. **RAG knowledge** — `commodity_variety.md` documents the rule so it surfaces in every rice-related query

### Challenge 3: Portal Date Range Limits

DSR/DSI/DDR reports silently return no data for ranges longer than 31 days.

**Solution:** System prompt instructs Claude to split any multi-month query into separate monthly FETCH lines and sum results.

---

## Tech Stack

| Layer | Technology |
|---|---|
| LLM — reasoning & answers | Anthropic Claude Sonnet (`claude-sonnet-4-6`) |
| LLM — Vision Agent | Anthropic Claude Haiku (screenshot analysis, step decisions) |
| RAG embeddings | `sentence-transformers` · `all-MiniLM-L6-v2` (local, ~90 MB) |
| Vector store | `ChromaDB` · persistent on disk · cosine similarity |
| Browser automation | `Selenium` · `webdriver-manager` · `ActionChains` |
| UI | `Streamlit` |
| Knowledge base | Markdown + JSON files in `data/` |
| Config / secrets | `python-dotenv` · `.env` (never committed) |

---

## Project File Structure

```
fci-warehouse-ai/
│
├── app/
│   └── chatbot.py                  # Streamlit UI, tool dispatcher, Claude call loop
│
├── src/
│   ├── config.py                   # Paths, API keys, model name (loaded from .env)
│   ├── web_fetcher.py              # Selenium + Claude Vision Agent for portal automation
│   └── rag_pipeline.py             # RAG: embed docs → ChromaDB → retrieve per query
│
├── data/
│   ├── knowledge/                  # Markdown files indexed by RAG at startup
│   │   ├── commodity_variety.md    # Wheat / Rice rules, crop year specs
│   │   ├── portal_rules.md         # Date limits, depot vs shed, filter rules
│   │   └── shed_stack.md           # Stack card URLs, compartments, stack numbering
│   └── raw/                        # JSON maps loaded into system prompt every call
│       ├── portal_map.json         # Full URL map of AnnaDarpan report pages
│       ├── commodity_variety_map.json  # Commodity → variety + specification data
│       ├── shed_stack_map.json     # Shed stack IDs, URLs, compartments
│       └── warehouses.json         # Depot reference data
│
├── fsd_concept.md                  # FCI operations domain knowledge (roles, process, terms)
├── .env.example                    # Credential template (copy → .env, never commit .env)
├── requirements.txt                # Python dependencies
├── start_chatbot.bat               # One-click Windows launcher
└── .streamlit/
    └── config.toml                 # Streamlit theme + server config
```

---

## How the Vision Agent Works

```
Step 1  Navigate to report URL in the Selenium browser

Step 2  Take full-page screenshot (PNG → base64)

Step 3  Send screenshot to Claude Haiku with required values:
           "Select: Commodity=Wheat, Variety=Not Applicable, Shed=2, Units=Qtls"

Step 4  Claude returns JSON action:
           { "action": "click_dropdown", "target": "Commodity" }

Step 5  _find_and_click_dropdown("Commodity")
           → strategy 1: locate by aria-labelledby attribute
           → strategy 2: XPath //div[@role='button'] fallback
           → ActionChains.move_to_element().click() — fires real browser events

Step 6  Listbox appears → immediately direct-select target option
           _click_listbox_option("Wheat")
           → finds matching <li> element in open listbox
           → ActionChains click (no waiting for next Claude step)

Step 7  Repeat Steps 2–6 for each remaining dropdown (Variety, Shed, Units …)

Step 8  Claude returns: { "action": "all_done" }
           → click VIEW REPORT button → wait for table render

Step 9  Extract all text from rendered report table → return to chatbot
```

---

## Setup

### Prerequisites

- Python 3.11+
- Google Chrome installed
- Anthropic API key ([get one here](https://console.anthropic.com/))
- AnnaDarpan portal login credentials (FCI employees only)

### Install

```bash
git clone https://github.com/YOUR_USERNAME/fci-warehouse-ai.git
cd fci-warehouse-ai

python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

pip install -r requirements.txt
```

### Configure

```bash
cp .env.example .env
```

Edit `.env`:
```
ANTHROPIC_API_KEY=sk-ant-...
ANNADARPAN_USERNAME=your_username
ANNADARPAN_PASSWORD=your_password
```

### Run

```bash
streamlit run app/chatbot.py
```

Or double-click `start_chatbot.bat` on Windows.

Open `http://localhost:8501` → click **Connect & Login** in the sidebar → start asking questions.

---

## Example Conversations

```
You:  What is the current stock in Shed 2?

AI:   [fetches shed_wise_stock for shed=2]
      Shed 2 current stock:
      • Wheat 2025-26 (Not Applicable) — 45,230 Qtls
      • FRK Raw Rice 2024-25 Common    —  8,140 Qtls
      • FRK Raw Rice 2024-25 Grade A   — 12,320 Qtls
      Total: 65,690 Qtls
```

```
You:  How much rice was received across all three sheds in April 2026?

AI:   [auto-expands → 6 FETCH lines: shed 2/16/17 × variety Common/Grade A]
      April 2026 Rice Receipts:
      Common:  Shed 2 = 3,200 | Shed 16 = 1,800 | Shed 17 = 2,100  → 7,100 Qtls
      Grade A: Shed 2 = 4,500 | Shed 16 = 2,200 | Shed 17 = 1,900  → 8,600 Qtls
      Total Rice Received: 15,700 Qtls
```

```
You:  How many trucks today?

AI:   [fetches daily_transactions]
      Today's operations: 14 trucks issued, 3 road receipts, 0 rake movements.
```

---

## Domain Context

| Field | Detail |
|---|---|
| **Organization** | Food Corporation of India (FCI) |
| **Depot** | FSD Sabarmati, Ahmedabad, Gujarat |
| **State type** | Consumer state (procures from Punjab, Haryana, MP) |
| **Commodities** | Wheat, FRK Raw Rice |
| **Sheds managed** | Shed 2 (Godowns 2, 16, 17) — non-railway siding godowns |
| **Portal** | [AnnaDarpan](https://annadarpan.in) — FCI's national grain management system |

Key operations: Road receipt (LRT), Issue to FPS/other depots, Stack management, Gunny accounting, Daily reports (DSR/DSI/DDR), Monthly Stock Account (MSA).

---

## Skills Demonstrated

- **Agentic AI systems** — multi-step tool-use loop where Claude decides when to fetch data, what tool to call, and how to interpret results
- **Multimodal AI** — Claude Vision reading live browser screenshots to drive UI interactions
- **Retrieval-Augmented Generation (RAG)** — local sentence-transformer embeddings, ChromaDB vector search, per-query relevant context injection
- **Selenium browser automation** — handling a complex React/MUI government portal with dynamic dropdowns and async AJAX loading
- **Prompt engineering** — structured system prompt with tool routing, domain rules, edge case handling, and auto-expansion logic
- **Real-world problem solving** — built around actual government portal constraints (silent empty results, variety requirements, 31-day date limits)
- **Production architecture** — persistent browser session, cached RAG index, modular src/ package layout, credential isolation

---

## License

MIT — built as a productivity tool for FCI Shed Incharge operations at FSD Sabarmati depot.
