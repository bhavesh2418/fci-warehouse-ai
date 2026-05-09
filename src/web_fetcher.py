"""
src/web_fetcher.py  —  Persistent browser session for live AnnaDarpan data

Maintains a single logged-in Chrome session for the duration of the chat.
Provides fetch_page() which navigates to any portal URL, applies filters,
and returns page text + screenshot for Claude to read.
"""

import sys, time, base64, re, struct, logging, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── Debug log — always written regardless of terminal buffering ───────────────
_LOG = ROOT / "vision_debug.log"
logging.basicConfig(
    filename=str(_LOG),
    filemode="a",
    level=logging.DEBUG,
    format="%(asctime)s %(message)s",
    datefmt="%H:%M:%S",
)

def _log(msg: str):
    print(msg, flush=True)
    logging.debug(msg)

from src.config import TMP_DIR
from src.browser_utils import (
    get_driver, auto_login, get_page_text, get_screenshot_b64,
    open_dropdown_and_pick, pick_mui_option, fill_date_input
)

try:
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.action_chains import ActionChains
    import anthropic
except ImportError:
    print("pip install selenium anthropic"); sys.exit(1)


class WebFetcher:
    """
    Singleton-style browser session.
    Call .start() once, then .fetch() for each data request.
    """

    def __init__(self, client: anthropic.Anthropic):
        self.client  = client
        self.driver  = None
        self.ready   = False

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def start(self) -> bool:
        """Launch browser and log in. Returns True on success."""
        print("[WebFetcher] Starting browser...")
        self.driver = get_driver()
        self.ready  = auto_login(self.driver, self.client)
        if self.ready:
            print("[WebFetcher] Logged in — session ready.")
        else:
            print("[WebFetcher] Login failed.")
            self.driver.quit()
        return self.ready

    def stop(self):
        if self.driver:
            self.driver.quit()
            self.driver = None
            self.ready  = False
        print("[WebFetcher] Browser closed.")

    # ── Core fetch ─────────────────────────────────────────────────────────────

    def fetch(self, url: str, filters: dict | None = None,
              click_button: str | None = None,
              wait_secs: float = 3.0,
              report_filters: dict | None = None) -> dict:
        """
        Navigate to url, apply filters, click a button, return page text + screenshot.

        report_filters keys (all optional):
          date        → single date  DD/MM/YYYY  (for shed-wise reports)
          from_date   → range start  DD/MM/YYYY
          to_date     → range end    DD/MM/YYYY
          shed        → shed number as string e.g. "2"
          commodity   → e.g. "Wheat"
          units       → e.g. "Qtls"

        Returns:
          {"text": str, "screenshot_b64": str, "url": str, "ok": bool}
        """
        if not self.ready:
            return {"text": "", "screenshot_b64": "", "url": url, "ok": False,
                    "error": "Browser not started"}
        try:
            _log(f"[FETCH] navigating to {url}")
            self.driver.get(url)
            time.sleep(wait_secs)
            _log(f"[FETCH] page loaded, report_filters={report_filters}")

            rf = report_filters or {}
            is_report_page = "/reporting/" in url
            _log(f"[FETCH] is_report_page={is_report_page}")

            # ── Date inputs ───────────────────────────────────────────────────
            if rf.get("date"):
                fill_date_input(self.driver, "Date", rf["date"])
                time.sleep(0.5)
            if rf.get("from_date"):
                _log(f"[FETCH] filling From Date: {rf['from_date']}")
                fill_date_input(self.driver, "From Date", rf["from_date"])
                time.sleep(0.5)
            if rf.get("to_date"):
                _log(f"[FETCH] filling To Date: {rf['to_date']}")
                fill_date_input(self.driver, "To Date", rf["to_date"])
                time.sleep(0.5)

            # ── Dropdowns — Visual agent: Claude sees page, acts step by step ──────
            if is_report_page:
                required = {
                    "Commodity": rf.get("commodity", "ALL"),
                    "Crop Year": rf.get("crop_year", "All Crop Years"),
                    "Shed":      rf.get("shed",      "All"),
                    "Units":     rf.get("units",     "Qtls"),
                }
                if rf.get("variety"):
                    required["Variety"] = rf["variety"]
                _log(f"[FETCH] starting visual agent with required={required}")
                self._vision_agent(required)

            # legacy dropdown filters (label → auto-pick)
            if filters:
                for label, value in filters.items():
                    open_dropdown_and_pick(self.driver, label)
                    time.sleep(1)

            # ── Click VIEW REPORT / SEARCH ────────────────────────────────────
            if click_button:
                time.sleep(1)          # let dropdowns settle before click
                clicked = self._click_text(click_button)
                if not clicked:
                    # try JS click on any visible button containing the text
                    self.driver.execute_script("""
                        var btns = document.querySelectorAll('button');
                        for (var b of btns) {
                            if (b.textContent.trim().toUpperCase().includes(arguments[0].toUpperCase())) {
                                b.click(); break;
                            }
                        }
                    """, click_button)
                time.sleep(wait_secs + 2)  # extra wait for data to render

            text   = get_page_text(self.driver, max_chars=12000)
            img    = get_screenshot_b64(self.driver)
            return {"text": text, "screenshot_b64": img,
                    "url": self.driver.current_url, "ok": True}

        except Exception as e:
            return {"text": "", "screenshot_b64": "", "url": url,
                    "ok": False, "error": str(e)}

    def _click_text(self, text: str) -> bool:
        for xp in [
            f"//button[normalize-space(.)='{text}']",
            f"//button[normalize-space(.)='{text.upper()}']",
            f"//button//span[normalize-space(.)='{text}']",
            f"//button//span[normalize-space(.)='{text.upper()}']",
            f"//button[contains(normalize-space(.),'{text}')]",
            f"//*[normalize-space(.)='{text}']",
        ]:
            try:
                els = self.driver.find_elements(By.XPATH, xp)
                vis = [e for e in els if e.is_displayed()]
                if vis:
                    ActionChains(self.driver).move_to_element(vis[0]).click().perform()
                    return True
            except Exception:
                continue
        return False

    # ── Claude Vision dropdown selection ─────────────────────────────────────

    def _screenshot_size(self, b64: str) -> tuple[int, int]:
        """Read PNG width/height from base64 without PIL."""
        raw = base64.b64decode(b64)
        w   = struct.unpack('>I', raw[16:20])[0]
        h   = struct.unpack('>I', raw[20:24])[0]
        return w, h

    def _find_and_click_dropdown(self, field_name: str) -> bool:
        """
        Find the MUI Select trigger for field_name and click it with ActionChains.
        ActionChains produces real browser mouse events that React/MUI responds to.
        Strategy 1: aria-labelledby (most reliable if portal sets it)
        Strategy 2: label text → following div[role='button'] via XPath
        """
        # Strategy 1: aria-labelledby
        try:
            label = self.driver.find_element(
                By.XPATH, f"//label[contains(normalize-space(.), '{field_name}')]")
            lid = label.get_attribute("id")
            if lid:
                trigger = self.driver.find_element(
                    By.CSS_SELECTOR, f"[aria-labelledby*='{lid}']")
                if trigger.is_displayed():
                    self.driver.execute_script(
                        "arguments[0].scrollIntoView({block:'center'});", trigger)
                    time.sleep(0.3)
                    ActionChains(self.driver).move_to_element(trigger).click().perform()
                    _log(f"   [DOM] '{field_name}' clicked via aria-labelledby")
                    return True
        except Exception:
            pass

        # Strategy 2: label text → nearest following div[role='button']
        try:
            trigger = self.driver.find_element(
                By.XPATH,
                f"//label[contains(normalize-space(.), '{field_name}')]"
                f"/following::div[@role='button'][1]"
            )
            if trigger.is_displayed():
                self.driver.execute_script(
                    "arguments[0].scrollIntoView({block:'center'});", trigger)
                time.sleep(0.3)
                ActionChains(self.driver).move_to_element(trigger).click().perform()
                _log(f"   [DOM] '{field_name}' clicked via XPath")
                return True
        except Exception:
            pass

        _log(f"   [DOM] trigger not found for '{field_name}'")
        return False

    def _click_listbox_option(self, option_text: str) -> bool:
        """
        Click the matching option in the currently open MUI listbox.
        Uses ActionChains on the actual element — reliable for React state updates.
        Falls back to first option if exact text not found.
        """
        opt_lower = option_text.lower().strip()
        items = [e for e in self.driver.find_elements(
            By.CSS_SELECTOR,
            'ul[role="listbox"] li, [role="option"], .MuiMenuItem-root'
        ) if e.is_displayed() and e.text.strip()]

        if not items:
            _log(f"   [DOM] no listbox items visible for '{option_text}'")
            return False

        # Exact match first, then contains match, then first option
        chosen = next((i for i in items if i.text.strip().lower() == opt_lower), None)
        if not chosen:
            chosen = next((i for i in items if opt_lower in i.text.strip().lower()), None)
        if not chosen:
            chosen = items[0]

        _log(f"   [DOM] selecting option: '{chosen.text.strip()}'")
        try:
            ActionChains(self.driver).move_to_element(chosen).click().perform()
        except Exception:
            self.driver.execute_script("arguments[0].click();", chosen)
        return True

    def _vision_agent(self, required_values: dict) -> bool:
        """
        Visual agent loop — Claude sees the full page screenshot each step,
        identifies every dropdown and its current value, then decides the
        single next action: open a dropdown OR select an option from an open
        listbox OR declare all fields done.

        Handles async-loaded options (e.g. Variety loads after Commodity)
        naturally because Claude checks the screenshot each iteration and
        will click the dropdown again if options haven't appeared yet.

        required_values: {"Commodity": "Wheat", "Variety": "Not Applicable",
                          "Crop Year": "All Crop Years", "Shed": "17", "Units": "Qtls"}
        """
        vw = self.driver.execute_script("return window.innerWidth")
        vh = self.driver.execute_script("return window.innerHeight")

        fields_str = "\n".join(f"  - {k}: {v}" for k, v in required_values.items())

        for step in range(30):
            img          = get_screenshot_b64(self.driver)
            img_w, img_h = self._screenshot_size(img)

            prompt = (
                "You are an intelligent browser agent filling a filter form on AnnaDarpan portal.\n\n"
                f"TARGET VALUES:\n{fields_str}\n\n"
                "INSTRUCTIONS — decide the ONE next action:\n"
                "1. If a dropdown LISTBOX is currently open (popup list of options visible) →\n"
                "   action='click_option', target=<exact option text to select from the list>\n"
                "2. If NO listbox open AND all target fields already show correct values →\n"
                "   action='all_done', target='done'\n"
                "3. If NO listbox open AND fields still need filling →\n"
                "   action='click_dropdown', target=<EXACT field label text e.g. 'Commodity'>\n"
                "   Work left-to-right, top-to-bottom order.\n\n"
                f"Image size: {img_w}x{img_h} px. Include x,y of what you want to click.\n\n"
                "Reply ONLY with JSON, no other text:\n"
                '{"observation":"<current state>","action":"click_option|click_dropdown|all_done",'
                '"target":"<exact field label OR exact option text>","x":<int>,"y":<int>}'
            )

            try:
                resp = self.client.messages.create(
                    model="claude-haiku-4-5-20251001",
                    max_tokens=300,
                    messages=[{
                        "role": "user",
                        "content": [
                            {"type": "image",
                             "source": {"type": "base64",
                                        "media_type": "image/png",
                                        "data": img}},
                            {"type": "text", "text": prompt}
                        ]
                    }]
                )

                raw = resp.content[0].text.strip()
                _log(f"[Agent {step+1}] {raw[:400]}")

                m = re.search(r'\{.*\}', raw, re.DOTALL)
                if not m:
                    _log(f"[Agent {step+1}] no JSON — retrying")
                    time.sleep(1)
                    continue

                data   = json.loads(m.group())
                action = data.get("action", "")
                sx     = int(data.get("x", 0))
                sy     = int(data.get("y", 0))
                target = data.get("target", "unknown")

                _log(f"[Agent {step+1}] action={action}  target={target}  screen=({sx},{sy})")

                if action == "all_done":
                    _log("[Agent] all fields filled — done")
                    return True

                if action == "click_dropdown":
                    # DOM-based click (ActionChains) — reliable for React/MUI
                    ok = self._find_and_click_dropdown(target)
                    if not ok:
                        _log(f"[Agent] DOM click failed for '{target}' — no trigger found")

                    # Wait up to 12s for listbox options to appear
                    listbox_ready = False
                    for _ in range(12):
                        time.sleep(1)
                        listbox_ready = self.driver.execute_script("""
                            return Array.from(document.querySelectorAll(
                                'ul[role="listbox"] li,[role="option"],.MuiMenuItem-root'
                            )).some(function(e){
                                return e.offsetParent!==null && e.textContent.trim();
                            });
                        """)
                        if listbox_ready:
                            _log(f"[Agent] listbox opened for '{target}'")
                            break
                    time.sleep(0.3)

                    # Direct-select immediately — avoids race condition where
                    # listbox closes before the next Claude screenshot round-trip.
                    # Use the known required value for this field if available.
                    known_value = required_values.get(target)
                    if known_value and listbox_ready:
                        _log(f"[Agent] direct-select '{known_value}' for '{target}'")
                        self._click_listbox_option(known_value)
                        time.sleep(1.2)

                elif action == "click_option":
                    # DOM-based click on the visible listbox item
                    self._click_listbox_option(target)
                    time.sleep(1.2)

            except Exception as e:
                _log(f"[Agent {step+1}] error: {e}")
                time.sleep(1)

        _log("[Agent] max steps reached without completion")
        return False

    # ── Convenience data-fetch methods ────────────────────────────────────────

    # ── Shed / stack ──────────────────────────────────────────────────────────

    def get_shed_overview(self) -> dict:
        """Current shed coverage and stack status for all assigned sheds."""
        return self.fetch("https://annadarpan.in/stackCard/viewShed")

    # ── Dashboard ─────────────────────────────────────────────────────────────

    def get_daily_transactions(self) -> dict:
        """Today's truck/rake/offtake counts — real-time summary."""
        return self.fetch("https://annadarpan.in/dashboard/dailyTransactions")

    # ── Sales / Issue ─────────────────────────────────────────────────────────

    def get_sales_token_list(self) -> dict:
        """Active sales (issue) tokens — token number, truck, commodity, status."""
        return self.fetch("https://annadarpan.in/issueTransactions/tokensList",
                          wait_secs=3)

    def get_sales_stack_weight_breakup(self) -> dict:
        """Stack-wise weight breakdown for a sales/issue dispatch."""
        return self.fetch(
            "https://annadarpan.in/issueTransactions/stackWiseWeightBreakup",
            wait_secs=3)

    # ── Road movement / receipt ───────────────────────────────────────────────

    def get_road_token_list(self) -> dict:
        """Road movement token list — road receipt/LRT truck tokens."""
        return self.fetch("https://annadarpan.in/movementByRoad/tokensList",
                          wait_secs=3)

    # ── Rail movement / receipt ───────────────────────────────────────────────

    def get_rail_token_list(self) -> dict:
        """Railway rake token list — rake receipt tokens."""
        return self.fetch("https://annadarpan.in/movementByRail/tokensList",
                          wait_secs=3)

    # ── Internal movement ─────────────────────────────────────────────────────

    def get_internal_movement_list(self) -> dict:
        """Internal movement token list — shed-to-shed transfers."""
        return self.fetch("https://annadarpan.in/internalMovement/viewTokenList",
                          wait_secs=3)

    # ── Stock reports ─────────────────────────────────────────────────────────

    def get_current_stock_report(self) -> dict:
        """Commodity-wise current stock report (All Crop Years)."""
        return self.fetch(
            "https://annadarpan.in/reporting/DepotWiseCurrentStock",
            click_button="VIEW REPORT",
            wait_secs=4
        )

    def get_stock_reports_menu(self) -> dict:
        """Stock Reports menu — lists all available stock report types."""
        return self.fetch("https://annadarpan.in/reporting/STOCK", wait_secs=3)

    # ── Priority / quality ────────────────────────────────────────────────────

    def get_priority_list(self) -> dict:
        """Commodity dispatch priority listing."""
        return self.fetch("https://annadarpan.in/quality/viewPriorityListing",
                          wait_secs=3)

    # ── Labour ────────────────────────────────────────────────────────────────

    def get_labour_allocation(self) -> dict:
        """Labour gang allocations — gang number, activity, shed, bags."""
        return self.fetch(
            "https://annadarpan.in/workforceManagement/labourGangAllocation",
            wait_secs=3
        )

    # ── Physical verification ─────────────────────────────────────────────────

    def get_pv_token_list(self) -> dict:
        """Physical verification token list."""
        return self.fetch("https://annadarpan.in/physicalVerification/tokensList",
                          wait_secs=3)

    # ── Daily Reports (DSI / DSR / DDR) ──────────────────────────────────────

    def get_daily_statement_of_issues(self) -> dict:
        """DSI — Daily Statement of Issues. Shows shed-wise issues for date range."""
        return self.fetch("https://annadarpan.in/reporting/depotDSIReport",
                          click_button="VIEW REPORT", wait_secs=4)

    def get_shed_wise_dsi(self) -> dict:
        """Shed Wise DSI — Issues from a specific shed for a specific date."""
        return self.fetch("https://annadarpan.in/reporting/shedWiseDSIReport",
                          wait_secs=3)

    def get_daily_statement_of_receipts(self) -> dict:
        """DSR — Daily Statement of Receipts. Shows shed-wise receipts for date range."""
        return self.fetch("https://annadarpan.in/reporting/depotDSRReport",
                          click_button="VIEW REPORT", wait_secs=4)

    def get_shed_wise_dsr(self) -> dict:
        """Shed Wise DSR — Receipts into a specific shed for a specific date."""
        return self.fetch("https://annadarpan.in/reporting/shedWiseDSRReport",
                          wait_secs=3)

    def get_daily_dispatch_report(self) -> dict:
        """DDR — Daily Dispatch Report. Shed-wise dispatches for date range."""
        return self.fetch("https://annadarpan.in/reporting/depotDDRReport",
                          click_button="VIEW REPORT", wait_secs=4)

    def get_shed_wise_ddr(self) -> dict:
        """Shed Wise DDR — Dispatches from a specific shed on a specific date."""
        return self.fetch("https://annadarpan.in/reporting/shedWiseDDRReport",
                          wait_secs=3)

    # ── Weighbridge ───────────────────────────────────────────────────────────

    def get_weighbridge_register(self) -> dict:
        """Weighbridge Register — vehicle weighment records by date."""
        return self.fetch("https://annadarpan.in/reporting/weighbridgeRegister",
                          wait_secs=3)

    # ── Storage loss ──────────────────────────────────────────────────────────

    def get_shed_wise_storage_loss(self) -> dict:
        """Shed Wise Storage Loss Report — loss/gain by shed for date range."""
        return self.fetch("https://annadarpan.in/reporting/ShedwiseStorageloss",
                          wait_secs=3)

    def get_killed_stack_history(self) -> dict:
        """Killed Stack History — history of stacks that were killed/closed."""
        return self.fetch("https://annadarpan.in/reporting/killedStacksHistory",
                          wait_secs=3)

    # ── MSA (Monthly Stock Account) ───────────────────────────────────────────

    def get_master_ledger(self) -> dict:
        """Master Ledger — commodity+variety wise opening/receipt/issue/closing stock."""
        return self.fetch("https://annadarpan.in/reporting/masterLedger",
                          wait_secs=3)

    def get_monthly_issue_statement(self) -> dict:
        """Monthly Issue Statement — RO-wise monthly issue summary."""
        return self.fetch("https://annadarpan.in/reporting/monthlyIssueStatement",
                          wait_secs=3)

    # ── Labour reports ────────────────────────────────────────────────────────

    def get_work_done_register(self) -> dict:
        """Work Done Register — daily labour work record."""
        return self.fetch("https://annadarpan.in/reporting/workDoneRegister",
                          wait_secs=3)

    def get_labour_attendance(self) -> dict:
        """Labour Attendance Register — gang attendance by month."""
        return self.fetch("https://annadarpan.in/reporting/labourAttendanceRegister",
                          wait_secs=3)

    # ── Quality / Inspection ──────────────────────────────────────────────────

    def get_inspection_register(self) -> dict:
        """Inspection Register — shed-wise quality inspection records."""
        return self.fetch("https://annadarpan.in/reporting/inspectionRegister",
                          wait_secs=3)

    def get_inventory_stock_report(self) -> dict:
        """Inventory Stock Report — commodity-wise total bags and weight."""
        return self.fetch("https://annadarpan.in/reporting/inventoryStockReport",
                          click_button="VIEW REPORT", wait_secs=4)

    # ── Report category hubs ──────────────────────────────────────────────────

    def get_daily_reports_menu(self) -> dict:
        """Daily Reports hub — links to daily issue, receipt, stock balance reports."""
        return self.fetch("https://annadarpan.in/reporting/DAILY_REPORTS", wait_secs=3)

    def get_storage_loss_reports(self) -> dict:
        """Storage loss/gain reports hub — shed-wise and commodity-wise loss reports."""
        return self.fetch("https://annadarpan.in/reporting/STORAGE_LOSS", wait_secs=3)

    def get_weighbridge_reports(self) -> dict:
        """Weighbridge register and weighment reports."""
        return self.fetch("https://annadarpan.in/reporting/REPORTS_CATEGORY_WEIGHBRIDE",
                          wait_secs=3)

    def get_msa_reports(self) -> dict:
        """MSA (Monthly Stock Account) — issue statements, receipt statements, master ledger."""
        return self.fetch(
            "https://annadarpan.in/reporting/REPORTS_CATEGORY_MSA_REPORTS", wait_secs=3)

    def get_labour_reports(self) -> dict:
        """Labour reports — gang list, attendance, work done register, work slips."""
        return self.fetch("https://annadarpan.in/reporting/REPORTS_CATEGORY_LABOUR",
                          wait_secs=3)

    def get_quality_reports(self) -> dict:
        """Quality reports hub — IMC, quality check records."""
        return self.fetch("https://annadarpan.in/reporting/QUALITY_REPORTS", wait_secs=3)

    def get_dead_stock_reports(self) -> dict:
        """Dead stock, gunny, chemical, asset reports."""
        return self.fetch("https://annadarpan.in/reporting/DEAD_STOCK_REPORTS", wait_secs=3)

    # ── Generic — fetch any portal URL ───────────────────────────────────────

    def fetch_url(self, url: str) -> dict:
        """Fetch any AnnaDarpan URL directly."""
        return self.fetch(url, wait_secs=3)
