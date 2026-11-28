"""Exercise ledger A and B through Chrome against a disposable API and Vite preview."""
import os
import re
import secrets
import subprocess
import time
import unittest
import urllib.request
import uuid

from playwright.sync_api import TimeoutError as PlaywrightTimeout, expect, sync_playwright

from acceptance import ApiFixture, BASE, ROOT


class BrowserLedger(ApiFixture):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.origin = "http://127.0.0.1:18187"
        frontend = ROOT / "frontend"
        preview = subprocess.Popen(
            ["node", "node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1",
             "--port", "18187", "--strictPort"], cwd=frontend,
            env=dict(os.environ, LEDGER_API_ORIGIN=BASE.removesuffix("/api/v1")),
        )
        cls.addClassCleanup(preview.wait, 10)
        cls.addClassCleanup(preview.terminate)
        for _ in range(100):
            if preview.poll() is not None:
                raise RuntimeError("Vite preview exited")
            try:
                with urllib.request.urlopen(cls.origin, timeout=1):
                    break
            except OSError:
                time.sleep(.1)
        else:
            raise RuntimeError("Vite preview did not start")
        driver = sync_playwright().start()
        cls.addClassCleanup(driver.stop)
        cls.browser = driver.chromium.launch(channel="chrome")
        cls.addClassCleanup(cls.browser.close)

    def register(self, page):
        page.get_by_role("button", name="Create account").click()
        page.get_by_label("Your name").fill("Browser test")
        page.get_by_label("Email address").fill(f"{uuid.uuid4()}@example.test")
        page.get_by_label("Password").fill(secrets.token_urlsafe(20))
        page.get_by_role("button", name="Create account").click()
        expect(page.get_by_role("heading", name="Obligations")).to_be_visible()

    def section(self, page, name):
        page.get_by_role("navigation").get_by_role("button", name=name, exact=True).click()
        expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()

    def save(self, dialog):
        dialog.get_by_role("button", name="Save", exact=True).click()
        expect(dialog).to_have_count(0)

    def settlement(self, page):
        self.section(page, "Bills")
        page.get_by_role("button", name="New bill").click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_label("Bill provider").fill("Electricity")
        dialog.get_by_label("Amount", exact=True).fill("5000")
        self.save(dialog)
        expect(page.get_by_role("listitem").filter(has_text="Electricity")).to_be_visible()
        self.section(page, "Obligations")
        row = page.get_by_role("listitem").filter(has_text="Electricity")
        for _ in range(10):
            if row.is_visible():
                break
            page.get_by_role("button", name="Refresh").click()
            try:
                row.wait_for(timeout=1000)
            except PlaywrightTimeout:
                continue
        expect(row).to_contain_text("5,000.00 outstanding")
        row.get_by_role("button", name="Record payment").click()
        dialog.get_by_label("Payment amount").fill("2000")

        # Commit the request at the real API, then lose the response in transit.
        def lose_response(route):
            response = route.fetch()
            self.assertEqual(response.status, 201)
            route.abort()
        page.route("**/api/v1/payments", lose_response, times=1)
        submit = dialog.get_by_role("button", name="Record payment")
        submit.click()
        expect(dialog.get_by_role("alert")).to_be_visible()
        submit.click()
        expect(row).to_contain_text("3,000.00 outstanding")
        expect(row).to_contain_text("partially paid")
        expect(row.locator("summary")).to_have_text("Payment history (1)")
        row.get_by_role("button", name="Record payment").click()
        dialog.get_by_label("Payment amount").fill("3000")
        submit.click()
        expect(dialog).to_have_count(0)
        expect(row.locator("b")).to_have_text("\u20b90.00 outstanding")
        expect(row.locator("small")).to_have_text("paid")
        self.stop()
        self.start()
        with page.expect_response(lambda r: r.url.endswith("/auth/refresh") and r.status == 200):
            page.reload()
        expect(row).to_contain_text("5,000.00 paid of")
        expect(row.locator("small")).to_have_text("paid")
        row.locator("summary").click()
        expect(row.locator("details p")).to_have_count(2)
        expect(row.locator("details")).to_contain_text("2,000.00")
        expect(row.locator("details")).to_contain_text("3,000.00")

    def budget(self, page):
        self.section(page, "Expenses")
        dialog = page.get_by_role("dialog")
        for merchant, currency, status in [
            ("Groceries", "INR", "completed"), ("Pending", "INR", "pending"), ("Dollars", "USD", "completed")
        ]:
            page.get_by_role("button", name="New expense").click()
            dialog.get_by_label("Merchant").fill(merchant)
            dialog.get_by_label("Amount", exact=True).fill("400")
            dialog.get_by_label("Currency").fill(currency)
            dialog.get_by_label("Status").select_option(status)
            category = dialog.get_by_label("Category").select_option(index=1)[0]
            self.save(dialog)
        page.get_by_role("listitem").filter(has_text="Groceries").get_by_role("button", name="Record payment").click()
        dialog.get_by_label("Payment amount").fill("200")
        dialog.get_by_role("button", name="Record payment").click()
        expect(dialog).to_have_count(0)
        self.section(page, "Payments")
        payments = page.get_by_role("listitem")
        expect(payments).to_have_count(3)
        expect(payments.filter(has_text="\u20b9200.00")).to_have_count(1)
        self.section(page, "Budgets")
        page.get_by_role("button", name="New budget").click()
        dialog.get_by_label("Amount", exact=True).fill("1000")
        dialog.get_by_label("Category").select_option(category)
        self.save(dialog)
        budget = page.get_by_role("listitem")
        expect(budget).to_contain_text("400.00 spent")
        expect(budget).to_contain_text("600.00 remaining")
        expect(budget).to_contain_text(re.compile(r"40(?:\.00)?% used"))

    def test_ledger_viewports(self):
        for width, height in [(1440, 900), (768, 1024), (390, 844)]:
            with self.subTest(width=width):
                page = self.browser.new_page(viewport={"width": width, "height": height})
                try:
                    page.goto(self.origin)
                    self.register(page)
                    self.settlement(page)
                    self.budget(page)
                    self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
                    page.get_by_role("button", name="Sign out").click()
                    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
                    page.reload()
                    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
                    self.register(page)
                    expect(page.get_by_text("No obligations yet.", exact=False)).to_be_visible()
                    self.section(page, "Budgets")
                    expect(page.get_by_text("No budgets yet.")).to_be_visible()
                finally:
                    page.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
