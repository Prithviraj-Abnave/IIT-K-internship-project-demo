import os
import time

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

BASE_URL = os.environ.get("SELENIUM_BASE_URL", "http://localhost:3000")
HEADLESS = os.environ.get("SELENIUM_HEADLESS", "true").lower() != "false"


@pytest.fixture(scope="module")
def driver():
    options = ChromeOptions()
    if HEADLESS:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1440,900")
    options.set_capability("goog:loggingPrefs", {"browser": "SEVERE"})

    drv = webdriver.Chrome(options=options)
    drv.implicitly_wait(5)
    yield drv
    drv.quit()


def _wait_text(driver, text: str, timeout: int = 15):
    WebDriverWait(driver, timeout).until(
        lambda d: text in d.find_element(By.TAG_NAME, "body").text
    )


def _switch_demo_user(driver, user_id: str):
    sel = WebDriverWait(driver, 10).until(
        EC.presence_of_element_located((By.ID, "demo-user-select"))
    )
    Select(sel).select_by_value(user_id)
    time.sleep(0.8)


def test_home_loads_and_shows_accessible_cases(driver):
    driver.get(BASE_URL)
    _wait_text(driver, "Workspace Home")
    _wait_text(driver, "Maya Sen")
    _wait_text(driver, "A-ACQ-001")
    _wait_text(driver, "A-RESTRICTED-002")


def test_access_boundaries_on_documents_page(driver):
    driver.get(f"{BASE_URL}/documents")
    _wait_text(driver, "Case Workspace & Documents")

    # Switch to Nisha Verma -> denied on A-RESTRICTED-002
    _switch_demo_user(driver, "A-EDITOR-2")
    aravali_btn = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.XPATH, "//button[normalize-space()='A-RESTRICTED-002']"))
    )
    aravali_btn.click()
    _wait_text(driver, "403")

    # Switch to Leena Shah -> denied on A-ACQ-001
    _switch_demo_user(driver, "B-MEMBER")
    sahyadri_btn = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.XPATH, "//button[normalize-space()='A-ACQ-001']"))
    )
    sahyadri_btn.click()
    _wait_text(driver, "403")

    # Restore Maya Sen for remaining tests
    _switch_demo_user(driver, "A-PARTNER")


def test_editor_review_table_and_bilingual_hindi(driver):
    driver.get(f"{BASE_URL}/editor")
    _wait_text(driver, "Evidence-Linked Document Editor")
    _wait_text(driver, "Source & Fact Review Table")
    _wait_text(driver, "15 June 2027")
    _wait_text(driver, "1 July 2027")
    _wait_text(driver, "INR 3,000,000")
    _wait_text(driver, "INR 5,000,000")
    _wait_text(driver, "Unknown")
    assert "0 days" not in driver.find_element(By.TAG_NAME, "body").text.lower()

    # Open bilingual Hindi client note document if selector is present
    doc_selects = driver.find_elements(By.CSS_SELECTOR, "select[aria-label='Select document']")
    if doc_selects:
        Select(doc_selects[0]).select_by_value("DOC-A-ACQ-001-SRC-CLIENT-NOTE")
        _wait_text(driver, "सूचना की अवधि अभी तय नहीं हुई है।")


def test_activity_websocket_live_presence(driver):
    driver.get(f"{BASE_URL}/activity")
    _wait_text(driver, "Real-Time Editing & Recovery")
    _wait_text(driver, "Connected (Live)", timeout=15)


def test_revisions_reviews_ai_and_settings_pages(driver):
    driver.get(f"{BASE_URL}/revisions")
    _wait_text(driver, "Revisions, Branches & Merge")
    _wait_text(driver, "Immutable Revision History")

    driver.get(f"{BASE_URL}/reviews")
    _wait_text(driver, "Review Requests")

    driver.get(f"{BASE_URL}/ai")
    _wait_text(driver, "AI Suggestions with Context")
    _wait_text(driver, "local-demo")

    driver.get(f"{BASE_URL}/settings")
    _wait_text(driver, "Backend & PostgreSQL Health")
    _wait_text(driver, "connected")
