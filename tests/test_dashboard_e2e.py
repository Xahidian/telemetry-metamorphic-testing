"""Playwright end-to-end checks of the dashboard UI.

Run:  PORT=5000 python app/main.py   (in one terminal)
      pytest tests/test_dashboard_e2e.py   (needs: playwright install chromium)
Skipped automatically if the server/browser is unavailable.
"""
import os
import pytest

BASE = os.environ.get("DASHBOARD_URL", "http://127.0.0.1:5000")

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def page():
    try:
        with playwright.sync_playwright() as p:
            browser = p.chromium.launch()
            pg = browser.new_page()
            pg.goto(BASE, timeout=5000)
            yield pg
            browser.close()
    except Exception as e:
        pytest.skip(f"dashboard/browser unavailable: {e}")


def test_dashboard_shows_ok_by_default(page):
    assert page.get_by_test_id("alarm").inner_text() == "OK"
    assert "72" in page.get_by_test_id("temp").inner_text()


def test_high_temperature_alarms(page):
    page.fill("#temperature_c", "100")
    page.click("button[type=submit]")
    page.wait_for_function(
        "document.querySelector('[data-testid=alarm]').textContent=='ALARM'")
    assert page.get_by_test_id("alarm").inner_text() == "ALARM"


def test_stale_reading_flagged(page):
    page.fill("#temperature_c", "72")
    page.fill("#age_seconds", "120")
    page.click("button[type=submit]")
    page.wait_for_function(
        "document.querySelector('[data-testid=stale]').textContent=='STALE'")


def test_trust_verdict_shown_for_good_reading(page):
    page.fill("#temperature_c", "72")
    page.fill("#age_seconds", "2")
    page.click("button[type=submit]")
    page.wait_for_function(
        "document.querySelector('[data-testid=trust]')"
        ".textContent.includes('GOOD')")


def test_stale_reading_warns_not_to_trust_alarm(page):
    page.fill("#age_seconds", "600")
    page.click("button[type=submit]")
    page.wait_for_function(
        "document.querySelector('[data-testid=trust]')"
        ".textContent.includes('UNTRUSTWORTHY')")
    assert "DO NOT TRUST" in page.get_by_test_id("trust").inner_text()
