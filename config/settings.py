import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

# ─── Directories ──────────────────────────────────────────────────────────────
OUTPUT_DIR = BASE_DIR / "data" / "output"
LOGS_DIR = BASE_DIR / "logs"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# ─── Google Sheets ────────────────────────────────────────────────────────────
GOOGLE_SHEETS_CREDENTIALS_FILE = os.getenv("GOOGLE_SHEETS_CREDENTIALS_FILE", "credentials.json")
GOOGLE_SHEETS_SPREADSHEET_ID = os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID", "")
GOOGLE_SHEETS_WORKSHEET_NAME = os.getenv("GOOGLE_SHEETS_WORKSHEET_NAME", "Products")

# ─── Scraping ─────────────────────────────────────────────────────────────────
MAX_RETRIES = int(os.getenv("MAX_RETRIES", 3))
MIN_DELAY = float(os.getenv("MIN_DELAY", 0.5))
MAX_DELAY = float(os.getenv("MAX_DELAY", 1.5))
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", 30000))   # milliseconds
BROWSER_TIMEOUT = int(os.getenv("BROWSER_TIMEOUT", 60000))   # milliseconds
NETWORK_IDLE_TIMEOUT = int(os.getenv("NETWORK_IDLE_TIMEOUT", 5000))
HEADLESS = os.getenv("HEADLESS", "true").lower() == "true"
CONCURRENT_RETAILERS = int(os.getenv("CONCURRENT_RETAILERS", 3))
DETAIL_CONCURRENCY = int(os.getenv("DETAIL_CONCURRENCY", 8))

# ─── Proxy ────────────────────────────────────────────────────────────────────
PROXY = os.getenv("PROXY", None)  # e.g. "http://user:pass@host:port"
_proxy_list_raw = os.getenv("PROXIES", "").strip()
PROXY_LIST = [p.strip() for p in _proxy_list_raw.split(",") if p.strip()] if _proxy_list_raw else []

# ─── Output ───────────────────────────────────────────────────────────────────
CSV_OUTPUT_FILENAME = os.getenv("CSV_OUTPUT_FILENAME", "products.csv")

# ─── Scheduling ───────────────────────────────────────────────────────────────
SCHEDULE_INTERVAL_HOURS = int(os.getenv("SCHEDULE_INTERVAL_HOURS", 24))

# ─── Retailer scope ───────────────────────────────────────────────────────────
_raw = os.getenv("ENABLED_RETAILERS", "").strip()
ENABLED_RETAILERS = [r.strip() for r in _raw.split(",") if r.strip()] if _raw else []

# ─── Canonical product fields ─────────────────────────────────────────────────
RAW_PRODUCT_FIELDS = [
    "retailer",
    "product_name",
    "product_url",
    "category",
    "price",
    "material",
    "color",
    "availability",
]

PRODUCT_FIELDS = [
    "retailer",
    "product_name",
    "product_url",
    "collection_name",
    "construction",
    "material",
    "style",
    "colors_available",
    "price_8x10",
    "price_range_low",
    "price_range_high",
    "on_sale",
    "country_of_origin",
    "in_stock",
]
