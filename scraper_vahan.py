# scraper_vahan.py
import os
import time
import csv
import sys
from datetime import datetime
from dateutil.relativedelta import relativedelta
from typing import List, Dict

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# -----------------------------
# CONFIG
# -----------------------------
DASHBOARD_URL = "https://analytics.parivahan.gov.in/analytics/publicdashboard/vahan?lang=en"  # VAHAN Analytics portal
# You can tune these dates as needed (inclusive month range)
START_MONTH = "2023-01"  # YYYY-MM
END_MONTH   = "2025-07"  # YYYY-MM

OUT_DIR = "data"
CATEGORY_CSV = os.path.join(OUT_DIR, "category_monthly.csv")
MAKER_CSV    = os.path.join(OUT_DIR, "manufacturer_monthly.csv")

# XPaths/CSS that are relatively robust for embedded analytics canvases/tables.
# If the site updates, you'll get a clear error telling you which locator to re-check.
LOCATORS = {
    "monthly_toggle": (By.XPATH, "//button[contains(., 'Monthly') or contains(@aria-label,'Monthly')]"),
    # Blocks on page often have headings; we find blocks by heading, then look for tables within.
    "block_title_elems": (By.XPATH, "//h2|//h3|//div[contains(@class,'title') or contains(@class,'header')]/span"),
    "any_table": (By.XPATH, ".//table|.//*[contains(@role,'table')]"),
}

BLOCK_NAME_HINTS = {
    "category": ["Vehicle Category Distribution", "Vehicle Category", "Category Distribution"],
    "makers":   ["Top Makers by Registration", "Top Makers", "Top Manufacturers"]
}

def month_range(start_ym: str, end_ym: str) -> List[str]:
    start = datetime.strptime(start_ym, "%Y-%m")
    end = datetime.strptime(end_ym, "%Y-%m")
    months = []
    cur = start
    while cur <= end:
        months.append(cur.strftime("%Y-%m"))
        cur += relativedelta(months=1)
    return months

def safe_click(driver, locator, timeout=20):
    WebDriverWait(driver, timeout).until(EC.element_to_be_clickable(locator)).click()

def find_block_candidates(driver):
    # Returns mapping of {block_title_text_lower: WebElement_of_block_container}
    titles = driver.find_elements(*LOCATORS["block_title_elems"])
    blocks = {}
    for t in titles:
        txt = (t.text or "").strip()
        if not txt:
            continue
        # climb up to a container that likely holds a table/visual under this heading
        container = t.find_element(By.XPATH, "./ancestor::*[self::section or self::div][1]")
        blocks[txt.lower()] = container
    return blocks

def scrape_table_like(container) -> List[List[str]]:
    """
    Tries to read an HTML table (or role=table) from a block container.
    Returns list of rows (as list of cell text).
    """
    try:
        tbl = container.find_element(*LOCATORS["any_table"])
        rows = tbl.find_elements(By.XPATH, ".//tr")
        data = []
        for r in rows:
            cells = r.find_elements(By.XPATH, "./th|./td|.//*[@role='cell']|.//*[@role='columnheader']")
            data.append([c.text.strip() for c in cells])
        # drop empty rows
        data = [row for row in data if any(x for x in row)]
        return data
    except Exception:
        return []

def normalize_category_rows(rows: List[List[str]]) -> List[Dict]:
    """
    Expect something like:
    Category | Count
    2W      | 12345
    3W      | ...
    """
    out = []
    if not rows:
        return out
    # Try to detect header
    header = [h.lower() for h in rows[0]]
    data_rows = rows[1:] if any("category" in x or "count" in x for x in header) else rows
    for r in data_rows:
        if len(r) < 2:
            continue
        cat = r[0]
        # remove commas, spaces from numbers
        cnt = "".join(ch for ch in r[1] if ch.isdigit())
        if not cnt:
            continue
        out.append({"category": cat, "count": int(cnt)})
    return out

def normalize_maker_rows(rows: List[List[str]]) -> List[Dict]:
    """
    Expect:
    Maker | Count
    TVS Motor | 251,187
    """
    out = []
    if not rows:
        return out
    header = [h.lower() for h in rows[0]]
    data_rows = rows[1:] if any("maker" in x or "manufacturer" in x or "count" in x for x in header) else rows
    for r in data_rows:
        if len(r) < 2:
            continue
        maker = r[0]
        cnt = "".join(ch for ch in r[1] if ch.isdigit())
        if not cnt:
            continue
        out.append({"manufacturer": maker, "count": int(cnt)})
    return out

def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    chrome_opts = Options()
    chrome_opts.add_argument("--headless=new")
    chrome_opts.add_argument("--no-sandbox")
    chrome_opts.add_argument("--disable-gpu")
    chrome_opts.add_argument("--window-size=1400,1000")

    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_opts)
    driver.get(DASHBOARD_URL)

    # Wait for the page to stabilize
    WebDriverWait(driver, 30).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
    time.sleep(3)

    # Try to set to Monthly
    try:
        safe_click(driver, LOCATORS["monthly_toggle"], timeout=10)
        time.sleep(2)
    except Exception:
        print("[WARN] Could not find a 'Monthly' toggle. Proceeding with default granularity.")

    months = month_range(START_MONTH, END_MONTH)

    # Prepare CSV writers
    with open(CATEGORY_CSV, "w", newline="", encoding="utf-8") as fc, \
         open(MAKER_CSV, "w", newline="", encoding="utf-8") as fm:

        cat_writer = csv.writer(fc)
        cat_writer.writerow(["month", "category", "registrations"])

        mak_writer = csv.writer(fm)
        mak_writer.writerow(["month", "manufacturer", "registrations"])

        for ym in months:
            print(f"[INFO] Scraping month {ym} ...")

            # Many gov dashboards change data by hovering/clicking the month on a small timeline.
            # A generic approach: if there's a Month dropdown/input, try common patterns.
            # Otherwise, we scrape the *current* tables as-is for the present month.
            # If you see repeated data, scroll or interact manually (or adjust selectors below).

            # Attempt: look for blocks and extract tables
            blocks = find_block_candidates(driver)

            # Heuristic: find a block whose title contains our hints
            def pick_block(hints):
                for k, elem in blocks.items():
                    if any(h.lower() in k for h in hints):
                        return elem
                return None

            category_block = pick_block(BLOCK_NAME_HINTS["category"])
            makers_block   = pick_block(BLOCK_NAME_HINTS["makers"])

            # Try to scroll into view to trigger lazy-loading
            if category_block:
                driver.execute_script("arguments[0].scrollIntoView(true);", category_block)
                time.sleep(1)
            if makers_block:
                driver.execute_script("arguments[0].scrollIntoView(true);", makers_block)
                time.sleep(1)

            # Extract tables
            if category_block:
                rows = scrape_table_like(category_block)
                parsed = normalize_category_rows(rows)
                for rec in parsed:
                    cat_writer.writerow([ym, rec["category"], rec["count"]])
            else:
                print("[WARN] Could not locate 'Vehicle Category Distribution' block. Update BLOCK_NAME_HINTS['category'].")

            if makers_block:
                rows = scrape_table_like(makers_block)
                parsed = normalize_maker_rows(rows)
                for rec in parsed:
                    mak_writer.writerow([ym, rec["manufacturer"], rec["count"]])
            else:
                print("[WARN] Could not locate 'Top Makers by Registration' block. Update BLOCK_NAME_HINTS['makers'].")

            # In many dashboards, the month toggling needs real interactions.
            # Here you can add custom actions per your observation (date picker, timeline, next/prev buttons).
            # For now, we just sleep a bit before next loop.
            time.sleep(1.5)

    driver.quit()
    print(f"[OK] Saved: {CATEGORY_CSV} and {MAKER_CSV}")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("[ERROR] Scraper failed:", e)
        print("\nTIPS:")
        print("  1) Open the URL in a normal browser and confirm the exact headings near the charts/tables.")
        print("  2) Update BLOCK_NAME_HINTS to match exact titles rendered at your time.")
        print("  3) If there is a month selector/timeline, add a Selenium click to change month each loop.")
        sys.exit(1)
