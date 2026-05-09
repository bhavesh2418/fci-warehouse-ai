"""
src/config.py
Centralised config: paths, credentials, thresholds.
All secrets loaded from .env — never commit .env.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# ── Paths ─────────────────────────────────────────────────────────────────────

ROOT         = Path(__file__).resolve().parent.parent
DATA_RAW_DIR = ROOT / "data" / "raw"
TMP_DIR      = ROOT / ".tmp"

DATA_RAW_DIR.mkdir(parents=True, exist_ok=True)
TMP_DIR.mkdir(parents=True, exist_ok=True)

# ── Credentials ───────────────────────────────────────────────────────────────

load_dotenv(ROOT / ".env")

ANNADARPAN_USERNAME = os.getenv("ANNADARPAN_USERNAME", "")
ANNADARPAN_PASSWORD = os.getenv("ANNADARPAN_PASSWORD", "")
ANTHROPIC_API_KEY   = os.getenv("ANTHROPIC_API_KEY", "")

ANNADARPAN_URL = os.getenv("ANNADARPAN_URL", "https://annadarpan.in")

# ── Selenium ──────────────────────────────────────────────────────────────────

SELENIUM_HEADLESS = os.getenv("SELENIUM_HEADLESS", "false").lower() == "true"
SELENIUM_TIMEOUT  = int(os.getenv("SELENIUM_TIMEOUT", "30"))

# ── Claude ────────────────────────────────────────────────────────────────────

CLAUDE_MODEL      = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")
CLAUDE_MAX_TOKENS = int(os.getenv("CLAUDE_MAX_TOKENS", "2048"))

# ── Business rules ────────────────────────────────────────────────────────────

CRITICAL_THRESHOLD = 0.90   # >= 90%  🔴 CRITICAL
HIGH_THRESHOLD     = 0.75   # >= 75%  🟡 HIGH
LOW_THRESHOLD      = 0.20   # <= 20%  ⚠️ SHORTAGE

GRAINS = ["wheat", "rice", "coarse_grains", "pulses", "sugar"]
