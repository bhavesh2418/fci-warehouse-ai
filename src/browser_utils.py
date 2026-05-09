"""
src/browser_utils.py  —  Selenium browser helpers

All credentials are read from .env via src/config.py — never hardcoded here.
Functions: get_driver, auto_login, get_page_text, get_screenshot_b64,
           fill_date_input, open_dropdown_and_pick, pick_mui_option
"""

import time
import base64
from pathlib import Path

from src.config import (
    ANNADARPAN_URL,
    ANNADARPAN_USERNAME,
    ANNADARPAN_PASSWORD,
    SELENIUM_HEADLESS,
    SELENIUM_TIMEOUT,
    TMP_DIR,
)

try:
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.common.action_chains import ActionChains
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from webdriver_manager.chrome import ChromeDriverManager
except ImportError:
    raise ImportError("pip install selenium webdriver-manager")


# ── Driver ────────────────────────────────────────────────────────────────────

def get_driver() -> webdriver.Chrome:
    """Create a Chrome WebDriver. Headless mode controlled by SELENIUM_HEADLESS in .env."""
    options = Options()
    if SELENIUM_HEADLESS:
        options.add_argument("--headless=new")
    options.add_argument("--window-size=1400,900")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    service = Service(ChromeDriverManager().install())
    driver  = webdriver.Chrome(service=service, options=options)
    driver.set_page_load_timeout(SELENIUM_TIMEOUT)
    return driver


# ── Login ─────────────────────────────────────────────────────────────────────

def auto_login(driver: webdriver.Chrome, client=None) -> bool:
    """
    Log into AnnaDarpan using ANNADARPAN_USERNAME / ANNADARPAN_PASSWORD from .env.
    Returns True on success. Saves a screenshot to .tmp/login_error.png on failure.
    """
    try:
        driver.get(f"{ANNADARPAN_URL}/login")
        wait = WebDriverWait(driver, SELENIUM_TIMEOUT)

        # Username — try common field selectors
        username_el = wait.until(EC.presence_of_element_located((
            By.XPATH,
            "//input[@type='text' or @name='username' or @id='username' "
            "or @placeholder='Username' or @placeholder='User Name']"
        )))
        username_el.clear()
        username_el.send_keys(ANNADARPAN_USERNAME)

        # Password
        password_el = driver.find_element(By.XPATH, "//input[@type='password']")
        password_el.clear()
        password_el.send_keys(ANNADARPAN_PASSWORD)

        # Submit via button click first, fall back to Enter key
        try:
            submit = driver.find_element(
                By.XPATH,
                "//button[@type='submit' or contains(normalize-space(.),'Login')"
                " or contains(normalize-space(.),'Sign In')]"
            )
            ActionChains(driver).move_to_element(submit).click().perform()
        except Exception:
            password_el.send_keys(Keys.RETURN)

        time.sleep(4)

        # Success = no longer on login page
        if "login" not in driver.current_url.lower():
            return True

        # If still on login page save debug screenshot
        TMP_DIR.mkdir(parents=True, exist_ok=True)
        driver.save_screenshot(str(TMP_DIR / "login_error.png"))
        print(f"[Login] Failed — screenshot saved to .tmp/login_error.png")
        return False

    except Exception as e:
        TMP_DIR.mkdir(parents=True, exist_ok=True)
        try:
            driver.save_screenshot(str(TMP_DIR / "login_error.png"))
        except Exception:
            pass
        print(f"[Login] Exception: {e}")
        return False


# ── Page helpers ──────────────────────────────────────────────────────────────

def get_page_text(driver: webdriver.Chrome, max_chars: int = 12000) -> str:
    """Return visible body text of the current page, trimmed to max_chars."""
    try:
        text = driver.find_element(By.TAG_NAME, "body").text
        return text[:max_chars]
    except Exception:
        return ""


def get_screenshot_b64(driver: webdriver.Chrome) -> str:
    """Take a PNG screenshot and return as a base64 string."""
    try:
        return base64.b64encode(driver.get_screenshot_as_png()).decode("utf-8")
    except Exception:
        return ""


# ── Form helpers ──────────────────────────────────────────────────────────────

def fill_date_input(driver: webdriver.Chrome, label: str, date_str: str):
    """
    Fill a date text-input identified by its label.
    date_str format: DD/MM/YYYY
    """
    # Strategy 1: find input that follows the matching label
    for xpath in [
        f"//label[contains(normalize-space(.), '{label}')]"
        f"/following::input[@type='text' or @type='date'][1]",
        f"//input[contains(@placeholder, '{label}')]",
    ]:
        try:
            field = driver.find_element(By.XPATH, xpath)
            field.click()
            time.sleep(0.2)
            field.send_keys(Keys.CONTROL + "a")
            field.send_keys(Keys.DELETE)
            field.send_keys(date_str)
            time.sleep(0.3)
            return
        except Exception:
            continue

    print(f"[fill_date_input] Could not find field for label='{label}'")


def open_dropdown_and_pick(driver: webdriver.Chrome, label: str, value: str = ""):
    """Legacy MUI dropdown picker — used only when caller passes a filters dict."""
    try:
        trigger = driver.find_element(
            By.XPATH,
            f"//label[contains(normalize-space(.), '{label}')]"
            f"/following::div[@role='button'][1]"
        )
        ActionChains(driver).move_to_element(trigger).click().perform()
        time.sleep(1)
        if value:
            option = driver.find_element(
                By.XPATH,
                f"//li[@role='option' and normalize-space(.)='{value}']"
            )
            ActionChains(driver).move_to_element(option).click().perform()
    except Exception as e:
        print(f"[open_dropdown_and_pick] '{label}': {e}")


def pick_mui_option(driver: webdriver.Chrome, option_text: str):
    """Click a visible MUI listbox option by exact text."""
    try:
        option = driver.find_element(
            By.XPATH,
            f"//*[@role='option' and normalize-space(.)='{option_text}']"
        )
        ActionChains(driver).move_to_element(option).click().perform()
    except Exception as e:
        print(f"[pick_mui_option] '{option_text}': {e}")
