"""Run with python3 _tests/test_ledger.py after installing Playwright and Chromium."""
from pathlib import Path
from shutil import which
from unittest import TestCase, main

from playwright.sync_api import expect, sync_playwright


class LedgerTest(TestCase):
    def setUp(self):
        playwright = sync_playwright().start()
        self.addCleanup(playwright.stop)
        browser = playwright.chromium.launch(executable_path=which("chromium"))
        self.addCleanup(browser.close)
        self.page = browser.new_page(timezone_id="Asia/Tokyo", viewport={"width": 375, "height": 812})
        self.page.clock.set_fixed_time("2026-12-18T12:00:00+09:00")
        # A local page on an isolated origin, with a fresh IndexedDB for every test.
        self.page.route("https://ledger.test/**", lambda route: route.fulfill(
            path=Path(__file__).resolve().parents[1] / (route.request.url.split("/")[-1] or "index.html")
        ))
        self.page.goto("https://ledger.test/")
        self.check_balance("¥0")

    def check_balance(self, expected):
        expect(self.page.locator("#total")).to_have_text(expected)

    def test_previous_income_survives_empty_months_and_edits(self):
        page = self.page
        # Seed the old monthly format, including a spending cap smaller than the income.
        page.evaluate("""async () => {
            const db = await new Promise(resolve => {
                const request = indexedDB.open("okane-memo-plans");
                request.onsuccess = () => resolve(request.result);
            });
            const tx = db.transaction("plans", "readwrite");
            tx.objectStore("plans").put({month: "2026-11", income: 10000, limit: 500, revision: 1});
            tx.objectStore("plans").put({month: "2027-02", income: 4000, revision: 1});
            await new Promise(resolve => tx.oncomplete = resolve);
            db.close();
        }""")
        page.reload()
        self.check_balance("¥10,000")
        expect(page.locator("#income-total")).to_have_text("¥0")
        page.click("#previous-month")
        page.click("#edit-income")
        page.fill("#edit-amount", "８，０００")
        page.click("#save-edit")
        self.check_balance("¥8,000")
        page.click("#next-month")
        page.click("#next-month")
        self.check_balance("¥8,000")
        page.click("#next-month")
        self.check_balance("¥12,000")

    def test_expense_counts_once_and_deletion_restores_later_balance(self):
        page = self.page
        page.click('[data-date="2026-12-03"]')
        page.click("#add-entry")
        expect(page.locator("#edit-date")).to_have_value("2026-12-03")
        page.fill("#edit-amount", "1,200")
        page.check('[name="payment"][value="card"]')
        page.click("#save-edit")
        self.check_balance("-¥1,200")
        expect(page.locator("#card-total")).to_have_text("¥1,200")
        page.click("#next-month")
        self.check_balance("-¥1,200")
        expect(page.locator("#spent-total")).to_have_text("¥0")
        page.click("#previous-month")
        page.click(".entry")
        page.click("#start-delete")
        page.click("#finish-delete")
        self.check_balance("¥0")
        page.click("#next-month")
        self.check_balance("¥0")


if __name__ == "__main__":
    main()
