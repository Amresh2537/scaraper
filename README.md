# Product Data Extraction System

A scalable, modular Python web scraping system that extracts product data from 14 major eCommerce retailers using Playwright and BeautifulSoup.

---

## Supported Retailers

| Key              | Retailer           | Method              |
|------------------|--------------------|---------------------|
| `westelm`        | West Elm           | Playwright + BS4    |
| `crateandbarrel` | Crate & Barrel     | Playwright + BS4    |
| `article`        | Article            | Playwright + BS4    |
| `hm`             | H&M                | API → HTML fallback |
| `johnlewis`      | John Lewis         | Playwright + BS4    |
| `zara`           | Zara               | API intercept → HTML|
| `serenaandlily`  | Serena & Lily      | Shopify API → HTML  |
| `roomandboard`   | Room & Board       | Playwright + BS4    |
| `luluandgeorgia` | Lulu & Georgia     | Shopify API → HTML  |
| `allmodern`      | AllModern          | GraphQL intercept → HTML |
| `birchlane`      | Birch Lane         | GraphQL intercept → HTML |
| `worldmarket`    | World Market       | Playwright + BS4    |
| `anthropologie`  | Anthropologie      | API → HTML fallback |
| `next`           | Next               | API intercept → HTML|

---

## Folder Structure

```
Extrraction/
├── main.py                    # Main controller / CLI entry point
├── requirements.txt
├── .env.example               # Copy to .env and fill in credentials
│
├── config/
│   ├── settings.py            # Global settings (loaded from .env)
│   └── selectors.py           # Per-retailer CSS selectors
│
├── scrapers/
│   ├── __init__.py            # SCRAPER_REGISTRY mapping
│   ├── base_scraper.py        # Abstract base class
│   ├── westelm.py
│   ├── crateandbarrel.py
│   ├── article.py
│   ├── hm.py
│   ├── johnlewis.py
│   ├── zara.py
│   ├── serenaandlily.py
│   ├── roomandboard.py
│   ├── luluandgeorgia.py
│   ├── allmodern.py
│   ├── birchlane.py
│   ├── worldmarket.py
│   ├── anthropologie.py
│   └── next_scraper.py
│
├── storage/
│   ├── csv_handler.py         # Pandas → CSV
│   └── gsheets_handler.py     # Google Sheets API writer
│
├── utils/
│   ├── browser.py             # Shared Playwright browser/context factory
│   ├── delays.py              # Random delay helpers
│   ├── logger.py              # Rotating file + console logger
│   ├── retry.py               # tenacity decorators
│   └── user_agents.py         # UA pool + random picker
│
├── scheduler/
│   └── cron_scheduler.py      # In-process recurring scheduler
│
├── data/
│   └── output/                # CSV files written here (auto-created)
│
└── logs/                      # Per-scraper rotating log files (auto-created)
```

---

## Quick Start

### 1. Clone and set up the environment

```bash
git clone <repo-url>
cd Extrraction

# Create and activate a virtual environment
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
playwright install chromium
```

### 2. Configure environment variables

```bash
cp .env.example .env
# Edit .env with your settings
```

Key variables:

| Variable                          | Default           | Description                              |
|-----------------------------------|-------------------|------------------------------------------|
| `HEADLESS`                        | `true`            | Run browser headlessly                   |
| `MIN_DELAY` / `MAX_DELAY`         | `2.0` / `6.0`     | Random inter-request delay (seconds)     |
| `MAX_RETRIES`                     | `3`               | Retry attempts per page load             |
| `GOOGLE_SHEETS_CREDENTIALS_FILE`  | `credentials.json`| Path to your service account key file    |
| `GOOGLE_SHEETS_SPREADSHEET_ID`    | *(empty)*         | Google Sheets spreadsheet ID             |
| `ENABLED_RETAILERS`               | *(all)*           | Comma-separated list to scope runs       |
| `SCHEDULE_INTERVAL_HOURS`         | `24`              | Scheduling interval                      |

### 3. Run the scraper

```bash
# Scrape all retailers
python main.py

# Scrape specific retailers only
python main.py --retailers westelm zara hm

# Also export results to Google Sheets
python main.py --gsheets

# Enrich products from detail pages (slower but more complete data)
python main.py --details

# Run on a recurring schedule
python main.py --schedule

# List available retailer keys
python main.py --list-retailers
```

---

## Google Sheets Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project → enable **Google Sheets API**.
3. Create a **Service Account** → download JSON key → save as `credentials.json` in the project root.
4. Open your target Google Sheet → click **Share** → add the service account email with **Editor** access.
5. Copy the spreadsheet ID from the URL:  
   `https://docs.google.com/spreadsheets/d/<SPREADSHEET_ID>/edit`
6. Set `GOOGLE_SHEETS_SPREADSHEET_ID=<id>` in `.env`.

---

## Extracted Fields

| Field          | Description                                  |
|----------------|----------------------------------------------|
| `retailer`     | Retailer key (e.g. `westelm`)                |
| `product_name` | Full product title                           |
| `product_url`  | Canonical product page URL                   |
| `category`     | Category label as defined in the scraper     |
| `price`        | Current / sale price (string)                |
| `material`     | Material description (from listing or detail)|
| `color`        | Selected / default colour                    |
| `availability` | Stock status (e.g. `In Stock`)               |

Output files land in `data/output/`:
- `products_<YYYYMMDD_HHMMSS>.csv` – timestamped archive
- `products_latest.csv` – always overwritten with the most recent run

---

## Example Selectors

### West Elm

```python
"product_card":    "div.product-summary-v2"
"product_name":    "span.product-name"
"price":           "span.price-formatted"
"color":           "span.color-name"
"availability":    "span.inventory-message"
"next_page":       "a.next-page"
"detail_material": "div.callout-content p"
```

### Zara

```python
"product_card":    "li.product-grid-product"
"product_name":    "a.product-grid-product-info__name"
"price":           "span.money-amount__main"
"color":           "p.product-grid-product-info__color"
"availability":    "span.product-availability"
"next_page":       "button[aria-label='Next page']"
"detail_material": "div.expandable-text__inner-html p"
```

> **Note:** Selectors may need updating when retailers redesign their pages.
> All selectors live in `config/selectors.py` for centralised maintenance.

---

## Adding a New Retailer

1. Create `scrapers/newsite.py` inheriting `BaseScraper`:

```python
from scrapers.base_scraper import BaseScraper

class NewSiteScraper(BaseScraper):
    RETAILER_KEY = "newsite"
    BASE_URL = "https://www.newsite.com"
    CATEGORIES = {
        "Sofas": "https://www.newsite.com/sofas",
    }
    # Optionally override parse_product() for custom logic
```

2. Add CSS selectors to `config/selectors.py`:

```python
"newsite": {
    "product_card":  "div.product",
    "product_name":  "h2.product-title",
    "price":         "span.price",
    ...
},
```

3. Register in `scrapers/__init__.py`:

```python
from scrapers.newsite import NewSiteScraper
SCRAPER_REGISTRY["newsite"] = NewSiteScraper
```

---

## Anti-Bot Measures

- **User-Agent rotation** – random UA picked per browser context from a pool of 18+ modern UAs
- **Random delays** – configurable `MIN_DELAY` / `MAX_DELAY` between page requests
- **Stealth JS** – `navigator.webdriver` suppressed via `page.add_init_script()`
- **Viewport / language headers** – browser contexts mimic real desktop sessions
- **Retry with exponential back-off** – via `tenacity` (configurable `MAX_RETRIES`)
- **Proxy support** – set `PROXY=http://user:pass@host:port` in `.env`

---

## Logging

Each scraper writes to `logs/<retailer_key>.log` (rotating, max 10 MB × 5 backups).  
The main application logger writes to `logs/app.log`.  
All loggers also emit `INFO`+ to stdout.

---

## Scheduling (Cron)

**In-process (simple):**
```bash
python main.py --schedule
```

**OS-level cron (Linux/macOS):**
```cron
0 2 * * * /path/to/.venv/bin/python /path/to/Extrraction/main.py >> /path/to/logs/cron.log 2>&1
```

**Windows Task Scheduler:**
Create a Basic Task pointing to `.venv\Scripts\python.exe` with argument `main.py`.

---

## Requirements

- Python 3.10+
- Playwright Chromium (installed via `playwright install chromium`)
- All packages in `requirements.txt`
