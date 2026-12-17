"""Exercise ledger A and B through Chrome against a disposable API and Vite preview."""
import os
import re
import secrets
import subprocess
import time
import unittest
import urllib.request
import uuid

from playwright.sync_api import expect, sync_playwright

from acceptance import ApiFixture, BASE, ROOT


class BrowserLedger(ApiFixture):
    @classmethod
    def setUpClass(cls):
        frontend = ROOT / "frontend"
        output = frontend / "dist" / "index.html"
        inputs = [frontend / "index.html", frontend / "package.json",
                  *frontend.glob("vite.config.*"), *(frontend / "src").rglob("*")]
        if not output.is_file() or any(
            path.is_file() and path.stat().st_mtime_ns > output.stat().st_mtime_ns
            for path in inputs
        ):
            raise RuntimeError("Browser preview is missing or stale. Run npm --prefix frontend run build first.")
        super().setUpClass()
        cls.origin = "http://127.0.0.1:18187"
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

    def register(self, page, password=None):
        page.get_by_role("button", name="Create account").click()
        page.get_by_label("Your name").fill("Browser test")
        email = f"{uuid.uuid4()}@example.test"
        page.get_by_label("Email address").fill(email)
        page.get_by_label("Password").fill(password or secrets.token_urlsafe(20))
        page.get_by_role("button", name="Create account").click()
        expect(page.get_by_role("heading", name="Obligations")).to_be_visible()

        return email

    def section(self, page, name):
        navigation = page.get_by_role("navigation")
        selector = navigation.get_by_label("Go to section")
        if selector.is_visible():
            selector.select_option(label=name)
        else:
            navigation.get_by_role("button", name=name, exact=True).click()
        expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()

    def run_at_three_widths(self, workflow):
        for width,height in [(390,844),(768,1024),(1440,900)]:
            with self.subTest(width=width):
                page = self.browser.new_page(viewport={"width":width,"height":height})
                try:
                    workflow(page)
                    self.fits(page)
                finally:
                    page.close()

    def fits(self, page):
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), page.viewport_size["width"])

    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1", "requires local document fixture")
    def test_document_drafts_browser(self):
        self.run_at_three_widths(self.document_drafts)

    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1","requires local document fixture")
    def test_receipt_batch(self):
        from document_fixture import pdf
        def workflow(page):
            page.goto(self.origin)
            self.register(page)
            self.section(page,"Documents")
            content=pdf("Seller: Willow\nGrand total: INR 450")
            def receipt(name,data):
                return dict(name=name,mimeType="application/pdf",buffer=data)
            files=page.get_by_label("PDF or image")
            upload=page.get_by_role("button",name="Upload document")
            files.set_input_files([receipt(f"{i}.pdf",content) for i in range(11)])
            upload.click()
            expect(page.get_by_role("alert")).to_contain_text("up to 10")
            files.set_input_files([receipt("A.pdf",content),receipt("Empty.pdf",b""),
                                   receipt("Copy.pdf",content),receipt("B.pdf",pdf("Seller: Quartz"))])
            upload.click()
            results=page.get_by_role("region",name="Import results")
            expect(results.locator("span")).to_have_text(["Uploaded","The file is empty.",
                "Already in library","Uploaded"],timeout=30000)
            expect(page.locator(".library-list button")).to_have_count(2)
            self.fits(page)
            results.get_by_role("button",name="Review").nth(1).click()
            expect(page.get_by_role("heading",name="A.pdf")).to_be_visible()
            expect(page.get_by_role("button",name="Confirm extraction")).to_be_visible(timeout=30000)
            page.get_by_role("button",name="Confirm extraction").click()
            advance=page.get_by_role("button",name="Review next")
            expect(advance).to_be_visible(timeout=30000)
            advance.click()
            expect(page.get_by_role("heading",name="B.pdf")).to_be_visible()
            expect(page.get_by_role("button",name="Confirm extraction")).to_be_visible()
        self.run_at_three_widths(workflow)

    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1","requires local document fixture")
    def test_vertical_invoice(self):
        from document_fixture import pdf
        def workflow(page):
            page.goto(self.origin)
            self.register(page)
            self.section(page, "Documents")
            text = ("Supplier: Office Market\nInvoice date: 03/04/2026\nItem description\nQty\nRate\nAmount\n"
                    "Desk light\n2\n150.00\n300.00\nMouse\n1\n450.50\n450.50\nTotal including tax:\nINR 750.50")
            page.get_by_label("PDF or image").set_input_files({
                "name":"Office.pdf","mimeType":"application/pdf","buffer":pdf(text)})
            page.get_by_role("button",name="Upload document").click()
            items=page.locator(".invoice-review article")
            expect(items).to_have_count(2,timeout=30000)
            expect(items.locator("b")).to_have_text(["₹300.00","₹450.50"])
            expect(items.get_by_role("button",name="Review expense")).to_have_count(0)
            page.get_by_role("button",name="Confirm extraction").click()
            items.first.get_by_role("button",name="Review expense").click()
            dialog=page.get_by_role("dialog")
            expect(dialog.get_by_label("Description")).to_have_value("Desk light × 2")
            expect(dialog.get_by_label("Expense date")).to_have_value("")
            dialog.get_by_role("button",name="3 April 2026").click()
            expect(dialog.get_by_label("Expense date")).to_have_value("2026-04-03")
            dialog.get_by_role("button",name="4 March 2026").click()
            expect(dialog.get_by_label("Expense date")).to_have_value("2026-03-04")
            expect(dialog.get_by_label("Amount")).to_have_value("300.00")
            self.fits(page)
        self.run_at_three_widths(workflow)

    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1","requires local document fixture")
    def test_email_attachment_review(self):
        import hashlib
        from email.message import EmailMessage
        from document_fixture import pdf
        def workflow(page):
            page.goto(self.origin)
            self.register(page)
            self.section(page,"Documents")
            mail=EmailMessage()
            mail.set_content("PrivateInboxMarker")
            content=pdf("Merchant: Willow\nItem: Laptop\nGrand total: INR 100")
            mail.add_attachment(content,maintype="application",subtype="pdf",filename="Receipt.pdf")
            mail.add_attachment(pdf("SecondPrivateMarker"),maintype="application",subtype="pdf",filename="Other.pdf")
            sent=[]
            puts=[]
            page.on("request",lambda req:puts.append(req.method) if req.method=="PUT" else sent.append(req.post_data_buffer or b""))
            page.get_by_text("Import from a saved email",exact=True).click()
            page.get_by_label("Saved email",exact=True).set_input_files({
                "name":"saved.eml","mimeType":"message/rfc822","buffer":mail.as_bytes()})
            choice=page.get_by_role("button",name=re.compile("Receipt.pdf"))
            expect(choice).to_be_visible()
            self.assertFalse(puts)
            self.assertNotIn(b"Receipt.pdf",b"".join(sent))
            choice.click()
            expect(page.get_by_role("button",name="Confirm extraction")).to_be_visible(timeout=30000)
            # Chrome omits streamed File bodies. The server validates this digest against storage.
            self.assertEqual(puts,["PUT"])
            self.assertIn(hashlib.sha256(content).hexdigest().encode(),b"".join(sent))
            self.assertNotIn(b"PrivateInboxMarker",b"".join(sent))
            self.assertNotIn(b"Other.pdf",b"".join(sent))
            self.assertNotIn(pdf("SecondPrivateMarker"),sent)
            expect(page.get_by_role("button",name=re.compile("Other.pdf"))).to_be_visible()
            self.fits(page)
        self.run_at_three_widths(workflow)

    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1","requires local document fixture")
    def test_invoice_adjustments(self):
        from document_fixture import pdf
        def workflow(page):
            page.goto(self.origin)
            self.register(page)
            self.section(page,"Documents")
            text=("Vendor: Willow\nItem | Qty | Amount\nSoap | 2 | 80\nTowel | 1 | 120.50\n"
                  "Blue edition | |\nSubtotal: 200.50\nShipping: INR 35\nDelivery: 0.00\n"
                  "GST: 15.25\nCoupon: -10\nGrand total: INR 240.75")
            page.get_by_label("PDF or image").set_input_files(dict(name="Shop.pdf",
                mimeType="application/pdf",buffer=pdf(text)))
            page.get_by_role("button",name="Upload document").click()
            items=page.locator(".invoice-review article")
            expect(items).to_have_count(1,timeout=30000)
            expect(items.locator("dd")).to_have_text(["₹80.00","₹120.50","₹35.00","₹15.25","-₹10.00"])
            expect(items).to_contain_text("Towel Blue edition")
            self.fits(page)
            page.get_by_role("button",name="Confirm extraction").click()
            items.get_by_role("button",name="Review expense").click()
            dialog=page.get_by_role("dialog")
            expect(dialog.get_by_label("Amount")).to_have_value("240.75")
            expect(dialog.get_by_label("Merchant")).to_have_value("Willow")
        self.run_at_three_widths(workflow)

    def document_drafts(self, page):
        from document_fixture import pdf

        page.goto(self.origin)
        self.register(page)
        self.section(page, "Documents")

        def upload(name, text):
            page.get_by_label("PDF or image").set_input_files({
                "name": name, "mimeType": "application/pdf", "buffer": pdf(text),
            })
            page.get_by_role("button", name="Upload document").click()
            confirm = page.get_by_role("button", name="Confirm extraction")
            expect(confirm).to_be_visible(timeout=30000)
            expect(page.get_by_role("button", name="Draft purchase")).to_have_count(0)
            confirm.click()
            expect(page.get_by_role("heading", name="Extraction · confirmed")).to_be_visible()

        receipt = "Merchant: Quartz Appliance\nItem: Washer\nPurchase date: 2026-11-25\nGrand total: INR 12,345.60"
        upload("Appliance receipt.pdf", receipt)
        page.get_by_label("PDF or image").set_input_files({
            "name":"Renamed receipt.pdf","mimeType":"application/pdf","buffer":pdf(receipt)})
        page.get_by_role("button",name="Upload document").click()
        expect(page.get_by_text("This file is already in your library.",exact=False)).to_be_visible()
        expect(page.get_by_role("combobox",name="Document",exact=True).locator("option")).to_have_count(2)
        page.get_by_role("button", name="Draft purchase").click()
        draft = page.get_by_role("dialog")
        self.fits(page)
        expect(draft.get_by_label("Merchant")).to_have_value("Quartz Appliance")
        expect(draft.get_by_label("Description")).to_have_value("Washer")
        expect(draft.get_by_label("Amount")).to_have_value("12345.60")
        expect(draft.get_by_label("Currency")).to_have_value("INR")
        expect(draft.get_by_label("Expense date")).to_have_value("2026-11-25")
        expect(draft.get_by_label("Status")).to_have_value("pending")
        category = draft.get_by_label("Category")
        expect(category.locator("option").nth(1)).to_be_attached()
        category.select_option(index=1)
        draft.get_by_role("button", name="Save").click()
        expect(page.get_by_role("heading", name="Expenses", exact=True)).to_be_visible()
        purchase = page.get_by_role("listitem").filter(has_text="Quartz Appliance")
        purchase.get_by_role("button", name="Edit expense").click()
        draft.get_by_label("Status").select_option("completed")
        draft.get_by_label("Tags (one per line)").fill("appliance\nhousehold")
        draft.get_by_label("Location").fill("Kitchen")
        draft.get_by_role("button", name="Save").click()
        expect(purchase).to_contain_text("completed")
        purchase.get_by_role("button", name="Open source document").click()
        expect(page.get_by_role("heading", name="Appliance receipt.pdf")).to_be_visible()

        upload("Utility statement.pdf", "Utility: Quartz Power\nDue date: 2026-12-25\nInvoice value: INR 5000.00\nNet amount payable:\nINR 3000.00")
        page.get_by_role("button", name="Draft bill").click()
        expect(draft.get_by_label("Bill provider")).to_have_value("Quartz Power")
        expect(draft.get_by_label("Due date")).to_have_value("2026-12-25")
        expect(draft.get_by_label("Amount")).to_have_value("3000.00")
        draft.get_by_role("button", name="Save").click()
        expect(page.get_by_role("heading", name="Bills", exact=True)).to_be_visible()
        bill = page.get_by_role("listitem").filter(has_text="Quartz Power")
        bill.get_by_role("button", name="Open source document").click()
        expect(page.get_by_role("heading", name="Utility statement.pdf")).to_be_visible()
        self.section(page, "Expenses")
        purchase.get_by_role("button", name="Edit expense").click()
        expect(draft.get_by_label("Tags (one per line)")).to_have_value("appliance\nhousehold")
        expect(draft.get_by_label("Location")).to_have_value("Kitchen")
        draft.get_by_text("Linked documents (1)",exact=True).click()
        draft.get_by_role("checkbox",name="Utility statement.pdf").check()
        draft.get_by_role("button",name="Save").click()
        expect(purchase.get_by_role("button",name="Open source document 2")).to_be_visible()
        purchase.get_by_role("button",name="Edit expense").click()
        draft.get_by_text("Linked documents (2)",exact=True).click()
        draft.get_by_role("checkbox",name="Utility statement.pdf").uncheck()
        draft.get_by_role("button",name="Save").click()
        purchase.get_by_role("button",name="Open source document",exact=True).click()
        expect(page.get_by_role("heading",name="Appliance receipt.pdf")).to_be_visible()
        self.section(page, "Bills")
        bill.get_by_role("button", name="Archive bill").click()
        draft.get_by_role("button", name="Confirm archive").click()
        expect(bill).to_have_count(0)
        page.get_by_role("button", name="View archive").click()
        expect(bill).to_be_visible()
        expect(bill.get_by_role("button", name="Open source document")).to_be_visible()

        self.section(page,"Documents")
        upload("Household shopping.pdf","Seller: Market Square\nInvoice date: December 3, 2026\n"
               "Item | Qty | Line total\nSoap | 2 | 80.00\nTowel | 1 | 120.50\nGrand total: INR 200.50")
        entries=page.locator(".invoice-review article")
        expect(entries).to_have_count(2)
        entries.first.get_by_role("button",name="Review expense").click()
        expect(draft.get_by_label("Description")).to_have_value("Soap × 2")
        expect(draft.get_by_label("Amount")).to_have_value("80.00")
        expect(draft.get_by_label("Expense date")).to_have_value("2026-12-03")
        draft.get_by_role("button",name="Cancel").click()

    def test_ledger_and_reminder_management_browser(self):
        self.run_at_three_widths(self.ledger_and_reminder_management)

    def ledger_and_reminder_management(self, page):
        import datetime as dt
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
        due = str(today + dt.timedelta(days=4))
        page.goto(self.origin)
        self.register(page)
        dialog = page.get_by_role("dialog")

        self.section(page, "Insurance")
        page.get_by_role("button", name="New policy").click()
        dialog.get_by_label("Insurer").fill("Quartz Cover")
        dialog.get_by_label("Policy category").fill("Home")
        dialog.get_by_label("Premium frequency").select_option("monthly")
        dialog.get_by_label("Premium amount").fill("80")
        dialog.get_by_label("Premium currency").fill("INR")
        dialog.get_by_label("Next premium date").fill(due)
        dialog.get_by_role("button", name="Save").click()
        insurer = page.get_by_role("listitem").filter(has_text="Quartz Cover")
        expect(insurer).to_contain_text("Next premium")
        insurer.get_by_role("button", name="Edit policy").click()
        frequency = dialog.get_by_label("Premium frequency")
        frequency.select_option("custom")
        days = dialog.get_by_label("Repeat every (days)")
        days.fill("1001")
        dialog.get_by_role("button", name="Save").click()
        expect(days).to_be_visible()
        days.fill("45")
        dialog.get_by_role("button", name="Save").click()
        expect(insurer).to_contain_text("Every 45 days")
        insurer.get_by_role("button", name="Edit policy").click()
        expect(days).to_have_value("45")
        days.fill("30")
        dialog.get_by_role("button", name="Save").click()
        expect(insurer).to_contain_text("Every 30 days")
        self.section(page, "Obligations")
        expect(page.get_by_role("listitem").filter(has_text="Quartz Cover")).to_contain_text("80.00 outstanding", timeout=15000)
        self.section(page, "Insurance")
        insurer.get_by_role("button", name="Schedule reminder").click()
        dialog.get_by_label("Scheduled time", exact=False).fill(due + "T09:00")
        dialog.get_by_role("button", name="Save").click()
        expect(dialog).not_to_be_visible()
        self.section(page, "Reminders")
        reminder = page.get_by_role("listitem").filter(has_text="insurance policy")
        reminder.get_by_role("button", name="Disable reminder").click()
        expect(reminder).to_contain_text("Disabled")
        self.fits(page)
        reminder.get_by_role("button", name="Enable reminder").click()
        expect(reminder).not_to_contain_text("Disabled")
        reminder.get_by_role("button", name="Reschedule reminder").click()
        expect(dialog.get_by_label("Scheduled time")).to_have_value(due + "T09:00")
        dialog.get_by_label("Scheduled time", exact=False).fill(due + "T10:00")
        dialog.get_by_role("button", name="Save").click()
        expect(reminder).to_contain_text(re.compile(r"10:00"))
        reminder.get_by_role("button", name="Cancel reminder").click()
        dialog.get_by_role("button", name="Confirm cancellation").click()
        expect(reminder).to_contain_text("cancelled")
        expect(reminder.get_by_role("button", name="Enable reminder")).to_have_count(0)

        self.section(page, "Subscriptions")
        page.get_by_role("button", name="New subscription").click()
        dialog.get_by_label("Provider").fill("Quartz Internet")
        dialog.get_by_label("Amount").fill("41")
        dialog.get_by_label("Next renewal").fill(due)
        dialog.get_by_role("button", name="Save").click()
        expect(page.get_by_role("listitem").filter(has_text="Quartz Internet")).to_be_visible()
        self.section(page, "Obligations")
        expect(page.get_by_role("listitem").filter(has_text="Quartz Internet")).to_contain_text("41.00 outstanding", timeout=15000)
        page.get_by_label("Search obligations").fill("internet")
        expect(page.locator(".due-row")).to_have_count(1)
        page.get_by_label("Filter obligations").select_option("closed")
        expect(page.get_by_text("No matching obligations.", exact=False)).to_be_visible()
        page.get_by_role("button", name="Clear filters").click()
        expect(page.get_by_role("listitem").filter(has_text="Quartz Internet")).to_be_visible()

        self.section(page, "Loans")
        page.get_by_role("button", name="New loan").click()
        dialog.get_by_label("Lender").fill("Quartz Lending")
        dialog.get_by_label("Principal", exact=True).fill("1000")
        dialog.get_by_role("button", name="Save").click()
        loan = page.get_by_role("listitem").filter(has_text="Quartz Lending")
        loan.get_by_text("Installments", exact=True).click()
        loan.get_by_role("button", name="Add installment").click()
        dialog.get_by_label("Due date").fill(due)
        dialog.get_by_label("Principal due").fill("90")
        dialog.get_by_label("Interest due").fill("10")
        dialog.get_by_role("button", name="Save").click()
        expect(loan).to_contain_text("Installment 1")
        expect(loan).to_contain_text("100.00 outstanding")

        self.section(page, "Obligations")
        installment = page.get_by_role("listitem").filter(has_text="loan installment")
        installment.get_by_role("button", name="Record payment").click()
        dialog.get_by_label("Payment amount").fill("100")
        dialog.get_by_role("button", name="Record payment").click()
        expect(installment).to_contain_text("0.00 outstanding")
        self.section(page, "Loans")
        loan.get_by_text("Installments", exact=True).click()
        expect(loan).to_contain_text("paid")

    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1","requires local document fixture")
    def test_document_chat_browser(self):
        from document_fixture import pdf

        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.origin)
        self.register(page)
        page.reload()
        expect(page.get_by_role("button", name="Sign out")).to_be_visible()
        self.section(page, "Documents")
        page.get_by_label("PDF or image").set_input_files({
            "name":"Quartz.pdf","mimeType":"application/pdf",
            "buffer":pdf("Quartz warranty reference: QZ-4132"),
        })
        page.get_by_role("button", name="Upload document").click()
        confirm = page.get_by_role("button", name="Confirm extraction")
        expect(confirm).to_be_visible(timeout=30000)
        confirm.click()
        expect(page.get_by_role("heading", name="Extraction · confirmed")).to_be_visible()
        self.section(page, "Assistant")
        page.get_by_label("Question").fill("What is the Quartz warranty reference?")
        page.get_by_role("button", name="Ask assistant").click()
        expect(page.get_by_role("log")).to_contain_text("QZ-4132")
        page.get_by_text("Cited passage", exact=True).click()
        expect(page.get_by_role("log").locator("blockquote")).to_contain_text("QZ-4132")
        page.get_by_label("Question",exact=True).fill("Quartz warranty")
        page.get_by_role("button",name="Find related records").click()
        expect(page.get_by_role("log")).to_contain_text("Possible matches")
        page.get_by_role("button", name="Quartz.pdf").last.click()
        expect(page.get_by_role("heading", name="Quartz.pdf")).to_be_visible()
        self.section(page,"Overview")
        page.get_by_role("region",name="Recent documents").get_by_role("button",name="Quartz.pdf").click()
        expect(page.get_by_role("heading", name="Quartz.pdf")).to_be_visible()
        page.get_by_text("Archive document",exact=True).click()
        page.get_by_role("button",name="Confirm archive").click()
        expect(page.get_by_role("heading",name="Quartz.pdf")).to_have_count(0)
        page.locator("summary").filter(has_text="Find documents").click()
        page.get_by_label("File name contains").fill("QUARTZ")
        page.get_by_label("Library").select_option("true")
        page.get_by_role("button",name="Find documents").click()
        picker=page.get_by_role("combobox",name="Document",exact=True)
        expect(picker.locator("option")).to_have_count(2)
        picker.select_option(label="Quartz.pdf")
        expect(page.get_by_text("Archived document",exact=True)).to_be_visible()
        expect(page.get_by_role("button",name="Draft purchase")).to_have_count(0)
        page.get_by_label("PDF or image").set_input_files({
            "name":"Quartz duplicate.pdf","mimeType":"application/pdf","buffer":pdf("Quartz warranty reference: QZ-4132")})
        page.get_by_role("button",name="Upload document").click()
        expect(page.get_by_text("This file is already in your library.",exact=False)).to_be_visible()
        expect(page.get_by_text("Archived document",exact=True)).to_be_visible()
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_role("heading", name="Sign in")).to_be_visible()

    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1", "requires local document fixture")
    def test_unreadable_document_browser(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.origin)
        self.register(page)
        self.section(page, "Documents")
        page.get_by_label("PDF or image").set_input_files({
            "name": "unreadable.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-broken fixture",
        })
        page.get_by_role("button", name="Upload document").click()
        expect(page.get_by_text("Extraction failed. Upload a readable copy. Attempts: 1")).to_be_visible(timeout=30000)
        expect(page.get_by_role("button", name="Process document")).to_be_enabled()

    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1", "requires local document fixture")
    def test_reviewed_document_evidence_browser(self):
        from document_fixture import pdf

        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.origin)
        self.register(page)
        self.section(page, "Documents")

        def upload(name, text):
            page.get_by_label("PDF or image").set_input_files({
                "name": name, "mimeType": "application/pdf", "buffer": pdf(text),
            })
            page.get_by_role("button", name="Upload document").click()
            expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()
            expect(page.get_by_role("button", name="Confirm extraction")).to_be_visible(timeout=30000)

        upload("Zircon.pdf", "Zircon warranty reference: ORIGINAL-930")
        page.get_by_label("Review extracted text").fill("Zircon warranty reference: ZX-7621")
        page.get_by_role("button", name="Confirm extraction").click()
        expect(page.get_by_role("heading", name="Extraction · confirmed")).to_be_visible()

        upload("Jasper.pdf", "Jasper warranty reference: REJECTED-441")
        page.get_by_role("button", name="Reject extraction").click()
        expect(page.get_by_role("heading", name="Extraction · rejected")).to_be_visible()

        self.section(page, "Assistant")
        page.get_by_role("button", name="New conversation").click()
        question = page.get_by_label("Question")
        chat = page.get_by_role("log")
        question.fill("What is the Zircon warranty reference?")
        page.get_by_role("button", name="Ask assistant").click()
        expect(chat).to_contain_text("ZX-7621")
        expect(chat).not_to_contain_text("ORIGINAL-930")
        expect(chat.get_by_role("button", name="Zircon.pdf")).to_be_visible()

        question.fill("Jasper")
        page.get_by_role("button", name="Ask assistant").click()
        expect(chat).to_contain_text("could not find sufficient evidence", ignore_case=True)
        expect(chat).not_to_contain_text("REJECTED-441")
        expect(chat.get_by_role("button", name="Jasper.pdf")).to_have_count(0)
        page.get_by_role("button",name="Archive conversation",exact=True).click()
        page.get_by_role("button",name="View archived conversations").click()
        page.get_by_role("combobox",name="Conversation",exact=True).select_option(index=1)
        expect(chat).to_contain_text("ZX-7621")
        expect(page.get_by_role("button",name="Ask assistant")).to_have_count(0)
        page.get_by_role("button",name="Back to active conversations").click()
        page.get_by_label("New conversation title").fill("Household review")
        page.get_by_role("button",name="New conversation").click()
        expect(page.locator("option:checked").filter(has_text="Household review")).to_have_count(1)


    def test_active_session_controls(self):
        from acceptance import request
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.origin)
        password = secrets.token_urlsafe(20)
        email = self.register(page, password)
        login = {"email":email,"password":password}
        other = request("POST","/auth/login",login)["data"]["accessToken"]
        self.section(page,"Preferences")
        sessions = page.get_by_role("region",name="Active sessions")
        expect(sessions).to_contain_text("This session")
        sessions.get_by_role("button",name="Revoke session").click()
        expect(sessions.get_by_text("Other session",exact=True)).to_have_count(0)
        request("GET","/users/me",token=other,expected=401)
        another = request("POST","/auth/login",login)["data"]["accessToken"]
        sessions.get_by_role("button",name="Sign out of all sessions").click()
        expect(page.get_by_role("heading",name="Sign in")).to_be_visible()
        request("GET","/users/me",token=another,expected=401)
        page.reload()
        expect(page.get_by_role("heading",name="Sign in")).to_be_visible()

    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1", "requires local document fixture")
    def test_asset_service_and_warranty_documents(self):
        from acceptance import request
        from document_fixture import pdf
        def workflow(page):
            page.goto(self.origin)
            with page.expect_response(lambda r: r.url.endswith("/auth/login") and r.ok) as login:
                self.register(page)
            token = login.value.json()["data"]["accessToken"]
            self.section(page, "Documents")
            filename = "Washer service invoice.pdf"
            page.get_by_label("PDF or image").set_input_files({"name":filename,"mimeType":"application/pdf",
                "buffer":pdf("Washer service completed. Reference WSR-737.")})
            page.get_by_role("button", name="Upload document").click()
            expect(page.get_by_role("button", name="Confirm extraction")).to_be_visible(timeout=30000)
            document = request("GET", "/documents", token=token)["data"][0]
            asset = request("POST","/assets",{"name":"Washer","category":"Appliance"},token,expected=201)["data"]
            other = request("POST","/assets",{"name":"Television","category":"Appliance"},token,expected=201)["data"]
            for target in (asset,other):
                request("POST","/maintenance",{"assetId":target["id"],"maintenanceDate":"2026-12-01",
                    "status":"completed","provider":target["name"]+" repair","documentIds":[document["id"]]},
                    token,expected=201)
            request("POST","/assets/"+asset["id"]+"/warranties",{"provider":"Washer coverage",
                    "startDate":"2026-12-01","documentIds":[document["id"]]}, token,expected=201)
            for summary, label in [("Maintenance history","Washer repair"),("Warranties","Washer coverage")]:
                self.section(page,"Assets")
                card = page.get_by_role("listitem").filter(has_text="Washer").first
                card.get_by_text(summary,exact=True).click()
                detail = card.locator("details").filter(has=page.locator("summary",has_text=summary))
                expect(detail).to_contain_text(label)
                expect(detail).not_to_contain_text("Television repair")
                detail.get_by_role("button",name="Open source document").click()
                expect(page.get_by_role("heading",name=filename)).to_be_visible()
        self.run_at_three_widths(workflow)

    def test_asset_purchase_validation_focus(self):
        page = self.browser.new_page(viewport={"width":390,"height":844})
        self.addCleanup(page.close)
        page.goto(self.origin)
        self.register(page)
        self.section(page,"Assets")
        page.get_by_role("button",name="New asset").click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_label("Asset name").fill("Desk")
        dialog.get_by_label("Category").fill("Furniture")
        dialog.get_by_label("Purchase amount").fill("350")
        dialog.get_by_role("button",name="Save").click()
        expect(dialog.get_by_role("alert")).to_contain_text("amount and currency together")
        expect(dialog.get_by_label("Purchase currency")).to_be_focused()
        dialog.get_by_label("Purchase currency").fill("INR")
        dialog.get_by_role("button",name="Save").click()
        expect(dialog).not_to_be_visible()
        expect(page.get_by_role("listitem").filter(has_text="Desk")).to_contain_text("350")

    @unittest.skipUnless(os.getenv("TEST_MARKETPLACE_PDF") and os.getenv("TEST_WITH_DOCUMENTS")=="1",
                         "requires a local five-invoice marketplace fixture")
    def test_marketplace_review(self):
        from acceptance import request
        def workflow(page):
            page.goto(self.origin)
            with page.expect_response(lambda response: response.url.endswith("/auth/login") and response.ok) as login:
                self.register(page)
            token = login.value.json()["data"]["accessToken"]
            self.section(page,"Documents")
            page.get_by_label("PDF or image").set_input_files(os.environ["TEST_MARKETPLACE_PDF"])
            page.get_by_role("button",name="Upload document").click()
            entries = page.locator(".invoice-review article")
            expect(entries).to_have_count(5,timeout=30000)
            self.assertEqual(entries.locator("b").all_text_contents(),["₹579.00","₹443.00","₹63.99","₹19.00","₹93.00"])
            expect(entries.first).to_contain_text("1 Year warranty")
            expect(page.get_by_role("button",name="Review expense")).to_have_count(0)
            self.fits(page)
            page.get_by_role("button",name="Confirm extraction").click()
            entries.first.get_by_role("button",name="Review expense").click()
            dialog = page.get_by_role("dialog")
            expect(dialog.get_by_label("Description")).to_have_value(re.compile("TP-Link UE300"))
            expect(dialog.get_by_label("Merchant")).to_have_value(re.compile("Tech-Connect"))
            expect(dialog.get_by_label("Amount")).to_have_value("579.00")
            expect(dialog.get_by_label("Expense date")).to_have_value("")
            dialog.get_by_label("Expense date").fill("2026-12-03")
            category = dialog.get_by_label("Category")
            expect(category.locator("option").nth(1)).to_be_attached()
            category.select_option(index=1)
            self.assertTrue(dialog.evaluate("el => el.scrollWidth <= el.clientWidth"))
            dialog.get_by_role("button",name="Save").click()
            expect(page.get_by_role("heading",name="Expenses",exact=True)).to_be_visible()
            rows = request("GET","/expenses",token=token)["data"]
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["status"],"pending")
            self.assertEqual(len(rows[0]["documentIds"]),1)
            conv=request("POST","/ai/conversations",{},token,expected=201)["data"]["id"]
            chat=f"/ai/conversations/{conv}/messages"
            # Never log the original invoice text or assistant response on failure.
            answer=request("POST",chat,{"content":"What is my UE300 warranty?"},token)["data"]
            self.assertTrue(bool(answer["citations"]), "Expected marketplace warranty citation")
            citation=answer["citations"][0]
            self.assertEqual(citation["type"],"document")
            self.assertEqual(citation["id"],rows[0]["documentIds"][0])
            self.assertTrue("1 year warranty" in answer["answer"].lower(), "Missing printed coverage")
            unknown=request("POST",chat,{"content":"What is my UE99999 warranty?"},token)["data"]
            self.assertEqual(len(unknown["citations"]),0)
            page.get_by_role("button",name="Open source document").click()
            expect(entries).to_have_count(5)
            entries.first.get_by_role("button",name="Review expense").click()
            dialog.get_by_label("Expense date").fill("2026-12-03")
            category.select_option(index=1)
            dialog.get_by_role("button",name="Save").click()
            expect(dialog.get_by_role("alert")).to_contain_text("already exists")
            self.assertEqual(len(request("GET","/expenses",token=token)["data"]),1)
            dialog.get_by_role("button",name="Cancel").click()
        self.run_at_three_widths(workflow)

    def test_edit_inactive_expense_references(self):
        from acceptance import request
        page = self.browser.new_page(viewport={"width":390,"height":844})
        self.addCleanup(page.close)
        page.goto(self.origin)
        with page.expect_response(lambda r: r.url.endswith("/auth/login") and r.ok) as login:
            self.register(page)
        token = login.value.json()["data"]["accessToken"]
        category = request("POST", "/categories", {"name":"Retired repairs","type":"expense"}, token, expected=201)["data"]
        method = request("POST", "/payment-methods", {"name":"Retired card"}, token, expected=201)["data"]
        expense = request("POST", "/expenses", {"categoryId":category["id"],"paymentMethodId":method["id"],
            "merchant":"Repair shop","amount":"13","currency":"INR","status":"completed","expenseDate":"2026-12-01"},
            token, expected=201)["data"]
        for path, row in [("/categories/",category),("/payment-methods/",method)]:
            request("PATCH", path+row["id"], {"active":False}, token)
        self.section(page, "Expenses")
        page.get_by_role("button", name="Edit expense").click()
        dialog = page.get_by_role("dialog")
        expect(dialog.locator("select[name=categoryId] option:checked")).to_have_text("Retired repairs (inactive)")
        expect(dialog.locator("select[name=paymentMethodId] option:checked")).to_have_text("Retired card (inactive)")
        dialog.get_by_label("Merchant").fill("Repair shop updated")
        dialog.get_by_role("button", name="Save").click()
        expect(dialog).not_to_be_visible()
        saved = request("GET", "/expenses/"+expense["id"], token=token)["data"]
        self.assertEqual((saved["merchant"],saved["categoryId"],saved["paymentMethodId"]),
                         ("Repair shop updated",category["id"],method["id"]))
        page.get_by_role("button", name="New expense").click()
        expect(dialog.locator("select[name=categoryId] option")).not_to_have_count(1)
        expect(dialog.get_by_role("option", name="Retired repairs", exact=False)).to_have_count(0)
        expect(dialog.get_by_role("option", name="Retired card", exact=False)).to_have_count(0)
        self.fits(page)

    def test_income_filters_and_pagination(self):
        from acceptance import request
        page = self.browser.new_page(viewport={"width":390,"height":844})
        self.addCleanup(page.close)
        page.goto(self.origin)
        with page.expect_response(lambda r: r.url.endswith("/auth/login") and r.ok) as login:
            self.register(page)
        token = login.value.json()["data"]["accessToken"]
        for index in range(21):
            request("POST","/income",{"currency":"INR","amount":str(index+1),"incomeDate":"2026-09-05",
                    "source":f"Source {index:02d}"},token,expected=201)
        self.section(page,"Income")
        expect(page.get_by_text("Page 1 of 2")).to_be_visible()
        page.get_by_role("button",name="Next page").click()
        expect(page.get_by_text("Page 2 of 2")).to_be_visible()
        page.get_by_text("Filter and sort",exact=True).click()
        page.get_by_label("Income source").fill("Source 03")
        page.get_by_role("button",name="Apply filters").click()
        records=page.locator(".ledger .records li")
        expect(records).to_have_count(1)
        expect(records.first).to_contain_text("Source 03")
        page.get_by_role("button",name="Clear filters").click()
        expect(records).to_have_count(20)
        page.get_by_label("Sort by").select_option("amount,asc")
        page.get_by_role("button",name="Apply filters").click()
        expect(records.first).to_contain_text("Source 00")
        self.fits(page)

    def test_overview_reporting_period_browser(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.origin)
        self.register(page)

        self.section(page, "Expenses")
        page.get_by_role("button", name="New expense").click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_label("Merchant").fill("Overview sample")
        dialog.get_by_label("Amount", exact=True).fill("400")
        dialog.get_by_label("Category").select_option(index=1)
        self.save(dialog)

        self.section(page, "Budgets")
        page.get_by_role("button", name="New budget").click()
        dialog.get_by_label("Amount", exact=True).fill("1000")
        self.save(dialog)

        self.section(page, "Overview")
        spending = page.get_by_role("region", name="Spending", exact=True)
        budgets = page.get_by_role("region", name="Budgets")
        recent = page.get_by_role("region", name="Recent activity")
        expect(spending).to_contain_text("400.00")
        expect(budgets).to_contain_text("600.00 remaining")
        expect(recent).to_contain_text("Overview sample")
        horizon = page.get_by_label("Upcoming deadlines", exact=True)
        self.assertEqual(horizon.input_value(), "30")
        with page.expect_response(lambda response: "/dashboard/upcoming-obligations?days=7" in response.url) as changed:
            horizon.select_option("7")
        self.assertTrue(changed.value.ok)
        categories = page.get_by_role("region", name="Spending by category")
        trends = page.get_by_role("region", name="Monthly activity")
        expect(categories).to_contain_text("400.00")
        expect(trends).to_contain_text("400.00")
        period = page.get_by_label("Reporting period")
        period.select_option("last-month")
        expect(spending).to_contain_text("No completed expenses in this period.")
        expect(budgets).to_contain_text("No budgets overlap this period.")
        expect(categories).to_contain_text("No completed expenses in this period.")
        expect(trends).to_contain_text("No activity in this period.")
        expect(recent).to_contain_text("Overview sample")
        period.select_option("month-to-date")
        expect(spending).to_contain_text("400.00")
        expect(budgets).to_contain_text("600.00 remaining")


    def test_overview_commitments_browser(self):
        from datetime import datetime, timedelta, timezone

        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.origin)
        self.register(page)
        dialog = page.get_by_role("dialog")

        self.section(page, "Subscriptions")
        page.get_by_role("button", name="New subscription").click()
        dialog.get_by_label("Provider").fill("Example Internet")
        dialog.get_by_label("Amount", exact=True).fill("599")
        self.save(dialog)

        self.section(page, "Loans")
        page.get_by_role("button", name="New loan").click()
        dialog.get_by_label("Lender").fill("Example lender")
        dialog.get_by_label("Principal").fill("10000")
        self.save(dialog)

        self.section(page, "Maintenance")
        page.get_by_role("button", name="New maintenance record").click()
        dialog.get_by_label("Service provider").fill("Example repair")
        self.save(dialog)
        page.get_by_role("listitem").filter(has_text="Example repair").get_by_role(
            "button", name="Schedule reminder"
        ).click()
        tomorrow = datetime.now(timezone.utc) + timedelta(days=1)
        dialog.get_by_label("Scheduled time", exact=False).fill(tomorrow.strftime("%Y-%m-%dT12:00"))
        self.save(dialog)

        self.section(page, "Overview")
        commitments = page.get_by_role("region", name="Recurring commitments")
        expect(commitments).to_contain_text("Example Internet")
        expect(commitments).to_contain_text("Example lender")
        reminders = page.get_by_role("region", name="Reminders in the next 30 days")
        expect(reminders).to_contain_text("Maintenance")
        expect(reminders).to_contain_text("In app")


    @unittest.skipUnless(os.getenv("TEST_WITH_OCR") == "1", "requires a Tesseract worker")
    def test_scanned_documents_browser(self):
        from io import BytesIO
        from PIL import Image, ImageDraw, ImageFont

        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.origin)
        self.register(page)
        self.section(page, "Documents")
        font = ImageFont.load_default(size=52)
        for name, mime, image_format, label, reference in [
            ("Cedar.png", "image/png", "PNG", "Cedar", "CEDAR-4275"),
            ("Maple.jpg", "image/jpeg", "JPEG", "Maple", "MAPLE-4827"),
            ("Willow.pdf", "application/pdf", "PDF", "Willow", "WILLOW-7932"),
        ]:
            image = Image.new("RGB", (1460, 360), "white")
            ImageDraw.Draw(image).text((65, 115), f"{label} warranty reference: {reference}",
                                       font=font, fill="black")
            data = BytesIO()
            image.save(data, format=image_format, resolution=150)
            page.get_by_label("PDF or image").set_input_files({
                "name": name, "mimeType": mime, "buffer": data.getvalue(),
            })
            page.get_by_role("button", name="Upload document").click()
            expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()
            confirm = page.get_by_role("button", name="Confirm extraction")
            expect(confirm).to_be_visible(timeout=45000)
            expect(page.get_by_text(re.compile(r"OCR word confidence: [\d.]+/100 across [1-9]\d* recognized words"))).to_be_visible()
            expect(page.get_by_label("Review extracted text")).to_have_value(re.compile(re.escape(reference)))
            confirm.click()
            expect(page.get_by_role("heading", name="Extraction · confirmed")).to_be_visible()

        self.section(page, "Assistant")
        page.get_by_role("button", name="New conversation").click()
        page.get_by_label("Question").fill("What is the Willow warranty reference?")
        page.get_by_role("button", name="Ask assistant").click()
        chat = page.get_by_role("log")
        expect(chat).to_contain_text("WILLOW-7932")
        chat.get_by_role("button", name="Willow.pdf").click()
        expect(page.get_by_role("heading", name="Willow.pdf")).to_be_visible()


    def save(self, dialog):
        dialog.get_by_role("button", name="Save", exact=True).click()
        expect(dialog).to_have_count(0)

    def settlement(self, page):
        self.section(page, "Payment methods")
        page.get_by_role("button", name="New payment method").click()
        method_dialog = page.get_by_role("dialog")
        method_dialog.get_by_label("Payment method name").fill("Cash")
        self.save(method_dialog)
        self.section(page, "Bills")
        page.get_by_role("button", name="New bill").click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_label("Bill provider").fill("Electricity")
        dialog.get_by_label("Amount", exact=True).fill("5000")
        self.save(dialog)
        expect(page.get_by_role("listitem").filter(has_text="Electricity")).to_be_visible()
        self.section(page, "Overview")
        expect(page.get_by_role("heading", name="Upcoming deadlines")).to_be_visible()
        expect(page.get_by_role("listitem").filter(has_text="Electricity")).to_be_visible(timeout=15000)
        self.fits(page)
        self.section(page, "Obligations")
        row = page.get_by_role("listitem").filter(has_text="Electricity")
        expect(row).to_contain_text("5,000.00 outstanding", timeout=15000)
        self.fits(page)
        row.get_by_role("button", name="Record payment").click()
        dialog.get_by_label("Payment amount").fill("2000")
        dialog.get_by_label("Payment method").select_option(label="Cash")

        requests = []

        # Commit the request at the real API, then lose the response in transit.
        def lose_response(route):
            requests.append((route.request.headers["idempotency-key"], route.request.post_data))
            response = route.fetch()
            self.assertEqual(response.status, 201)
            route.abort()
        page.route("**/api/v1/payments", lose_response, times=1)
        submit = dialog.get_by_role("button", name="Record payment")
        box = dialog.bounding_box()
        self.assertGreaterEqual(box["x"], 0)
        self.assertLessEqual(box["x"] + box["width"], page.viewport_size["width"])
        self.assertLessEqual(box["y"] + box["height"], page.viewport_size["height"])
        submit.click()
        expect(dialog.get_by_role("alert")).to_be_visible()
        dialog.get_by_role("button", name="Cancel").click()
        row.get_by_role("button", name="Record payment").click()
        expect(dialog.get_by_label("Payment amount")).to_have_value("2000")
        page.route("**/api/v1/payments", lose_response, times=1)
        dialog.get_by_role("button", name="Retry payment").click()
        expect(dialog.get_by_role("alert")).to_be_visible()
        page.reload()
        row.get_by_role("button", name="Record payment").click()
        expect(dialog.get_by_label("Payment amount")).to_have_value("2000")

        def hold_request():
            page.evaluate("""() => {
                const send = window.fetch;
                window.fetch = (url, options) => {
                    if (url !== '/api/v1/payments') return send(url, options);
                    window.heldPayment = [options.headers['Idempotency-Key'], options.body];
                    return new Promise(() => {});
                };
            }""")
            dialog.get_by_role("button", name="Record payment").or_(
                dialog.get_by_role("button", name="Retry payment")).click()
            page.wait_for_function("window.heldPayment !== undefined")
            return tuple(page.evaluate("window.heldPayment"))

        requests.append(hold_request())
        page.reload()
        row.get_by_role("button", name="Record payment").click()

        def expired_access(route):
            requests.append((route.request.headers["idempotency-key"], route.request.post_data))
            route.fulfill(status=401, json={"error": {"message": "Expired access token"}})

        page.route("**/api/v1/payments", expired_access, times=1)
        with page.expect_response(lambda r: r.url.endswith("/auth/refresh") and r.status == 200):
            dialog.get_by_role("button", name="Retry payment").click()
        self.assertEqual(len(requests), 4)
        self.assertTrue(all(request == requests[0] for request in requests))
        expect(row).to_contain_text("3,000.00 outstanding")
        expect(row).to_contain_text("partially paid")
        expect(row.locator("summary")).to_have_text("Payment history (1)")
        self.section(page, "Overview")
        balances = page.get_by_role("region", name="Outstanding balances")
        expect(balances).to_contain_text("3,000.00")
        expect(balances).to_contain_text("1 outstanding")
        self.fits(page)
        self.section(page, "Obligations")
        row.get_by_role("button", name="Record payment").click()
        dialog.get_by_label("Payment amount").fill("3000")
        new_key, new_payload = hold_request()
        self.assertNotEqual(new_key, requests[0][0])
        page.reload()
        row.get_by_role("button", name="Record payment").click()
        with page.expect_request("**/api/v1/payments") as resumed_request:
            dialog.get_by_role("button", name="Retry payment").click()
        self.assertEqual(resumed_request.value.headers["idempotency-key"], new_key)
        self.assertEqual(resumed_request.value.post_data, new_payload)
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
        expect(row.locator("details")).to_contain_text("Cash")
        expect(row.locator("details")).to_contain_text("3,000.00")
        self.fits(page)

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
        expect(budget.get_by_role("meter")).to_be_visible()
        expect(budget).to_contain_text("Under budget")
        self.fits(page)

        for amount, status in [("600", "Budget fully utilized"), ("100", "Over budget")]:
            self.section(page, "Expenses")
            page.get_by_role("button", name="New expense").click()
            dialog.get_by_label("Amount", exact=True).fill(amount)
            dialog.get_by_label("Category").select_option(category)
            self.save(dialog)
            self.section(page, "Budgets")
            expect(budget.get_by_text(status, exact=True)).to_be_visible()
        expect(budget).to_contain_text("100.00 over budget")
        expect(budget).to_contain_text("110.00% used")
        self.fits(page)

    def test_lifecycle_forms_at_three_widths(self):
        from datetime import datetime, timedelta, timezone
        tomorrow = (datetime.now(timezone(timedelta(hours=5, minutes=30))).date()+timedelta(days=1)).isoformat()
        for width,height in [(390,844),(768,1024),(1440,900)]:
            with self.subTest(width=width):
                page = self.browser.new_page(viewport={"width":width,"height":height})
                try:
                    page.goto(self.origin)
                    self.register(page)
                    dialog = page.get_by_role("dialog")

                    def open_form(name):
                        page.get_by_role("button", name=name, exact=True).click()
                        expect(dialog).to_be_visible()
                        self.fits(page)

                    def save(label="Save"):
                        dialog.get_by_role("button", name=label, exact=True).click()
                        expect(dialog).not_to_be_visible()

                    for section, resource, field, name in [
                        ("Categories","category","Category name","Appliances"),
                        ("Payment methods","payment method","Payment method name","Household card"),
                    ]:
                        self.section(page, section)
                        open_form("New "+resource)
                        dialog.get_by_label(field).fill(name)
                        save()
                        row = page.get_by_role("listitem").filter(has_text=name)
                        row.get_by_role("button", name="Edit "+resource).click()
                        dialog.get_by_label("Availability").select_option("Inactive")
                        save()
                        expect(row).to_contain_text("Inactive")

                    self.section(page, "Income")
                    open_form("New income entry")
                    dialog.get_by_label("Income source").fill("Fixture salary")
                    dialog.get_by_label("Amount").fill("1250")
                    save()
                    open_form("Edit income entry")
                    dialog.get_by_label("Amount").fill("1350")
                    save()
                    expect(page.get_by_role("listitem")).to_contain_text("1,350")
                    open_form("Archive income entry")
                    save("Confirm archive")
                    page.get_by_role("button", name="View archive").click()
                    expect(page.get_by_role("listitem")).to_contain_text("Fixture salary")

                    self.section(page, "Assets")
                    open_form("New asset")
                    dialog.get_by_label("Asset name").fill("Fixture washer")
                    dialog.get_by_label("Category").fill("Appliances")
                    save()
                    asset = page.get_by_role("listitem").filter(has_text="Fixture washer")
                    asset.get_by_text("Warranties", exact=True).click()
                    open_form("New warranty")
                    dialog.get_by_label("Warranty provider").fill("Warranty Company")
                    save()
                    open_form("Edit warranty")
                    dialog.get_by_label("Warranty provider").fill("Updated warranty")
                    save()
                    expect(asset).to_contain_text("Updated warranty")
                    self.fits(page)

                    self.section(page, "Maintenance")
                    open_form("New maintenance record")
                    dialog.get_by_label("Asset").select_option(label="Fixture washer")
                    dialog.get_by_label("Service provider").fill("Washer repair")
                    save()
                    open_form("Edit maintenance record")
                    dialog.get_by_label("Status").select_option("completed")
                    save()
                    expect(page.get_by_role("listitem")).to_contain_text("completed")

                    self.section(page, "Subscriptions")
                    open_form("New subscription")
                    dialog.get_by_label("Provider").fill("Fixture internet")
                    dialog.get_by_label("Amount").fill("25")
                    dialog.get_by_label("Next renewal").fill(tomorrow)
                    save()
                    page.get_by_text("Price history", exact=True).click()
                    open_form("Change price")
                    dialog.get_by_label("New amount").fill("35")
                    dialog.get_by_label("Effective from").fill(tomorrow)
                    save()
                    history = page.locator("details").filter(has_text="Price history")
                    expect(history).to_contain_text("35.00")
                    expect(history).to_contain_text("25.00")
                    open_form("Cancel subscription")
                    cancel_date = dialog.get_by_label("Cancellation date")
                    today = cancel_date.input_value()
                    cancel_date.fill(tomorrow)
                    save("Confirm cancellation")
                    policy = page.get_by_role("listitem").filter(has_text="Fixture internet")
                    expect(policy).to_contain_text("Cancellation scheduled for")
                    open_form("Change cancellation date")
                    expect(cancel_date).to_have_value(tomorrow)
                    cancel_date.fill(today)
                    save("Confirm cancellation")
                    expect(page.get_by_role("listitem").filter(has_text="Fixture internet")).to_contain_text("cancelled")
                    self.fits(page)
                finally:
                    page.close()

    def test_first_visit(self):
        def workflow(page):
            page.goto(self.origin)
            page.get_by_label("Email address").fill(f"{uuid.uuid4()}@example.test")
            page.get_by_label("Password").fill(secrets.token_urlsafe(18))
            page.get_by_role("button",name="Sign in",exact=True).click()
            expect(page.get_by_role("status")).to_contain_text("Check your email and password")
            self.register(page)
            page.get_by_role("button",name="Upload a receipt").click()
            expect(page.get_by_label("PDF or image")).to_be_visible()
            self.section(page,"Obligations")
            page.get_by_role("button",name="Track spending").click()
            expect(page.get_by_role("button",name="New expense")).to_be_visible()
            self.section(page,"Obligations")
            page.get_by_role("button",name="Add a bill").click()
            dialog = page.get_by_role("dialog")
            dialog.get_by_label("Bill provider").fill("First bill")
            dialog.get_by_label("Amount").fill("250")
            dialog.get_by_role("button",name="Save").click()
            expect(page.get_by_role("heading",name="Bills",exact=True)).to_be_visible()
            expect(page.get_by_role("listitem").filter(has_text="First bill")).to_be_visible()
        self.run_at_three_widths(workflow)

    def test_forgot_password_confirmation(self):
        confirmation = "If delivery is configured and your account exists, check your inbox."
        for width, height in [(1440, 900), (768, 1024), (390, 844)]:
            with self.subTest(width=width):
                page = self.browser.new_page(viewport={"width": width, "height": height})
                try:
                    page.goto(self.origin)
                    existing_email = self.register(page)
                    page.get_by_role("button", name="Sign out").click()
                    page.get_by_role("button", name="Forgot password?").click()
                    for email in [existing_email, f"{uuid.uuid4()}@example.test"]:
                        page.get_by_label("Email address").fill(email)
                        with page.expect_response(lambda r: r.url.endswith("/auth/forgot-password")) as response:
                            page.get_by_role("button", name="Request reset email").click()
                        self.assertEqual(response.value.status, 202)
                        self.assertEqual(response.value.body(), b"")
                        expect(page.get_by_role("status")).to_have_text(confirmation)
                        expect(page.get_by_role("button", name="Request reset email")).to_be_enabled()
                        self.fits(page)
                    page.get_by_role("button", name="Back to sign in").click()
                    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
                finally:
                    page.close()

    def test_ledger_viewports(self):
        for width, height in [(1440, 900), (768, 1024), (390, 844)]:
            with self.subTest(width=width):
                page = self.browser.new_page(viewport={"width": width, "height": height})
                try:
                    page.goto(self.origin)
                    self.register(page)
                    self.settlement(page)
                    self.section(page, "Overview")
                    expect(page.get_by_role("heading", name="Upcoming deadlines")).to_be_visible()
                    self.fits(page)
                    self.budget(page)
                    self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
                    self.section(page, "Expenses")
                    page.get_by_role("listitem").filter(has_text="Groceries").get_by_role(
                        "button", name="Record payment").click()
                    dialog = page.get_by_role("dialog")
                    dialog.get_by_label("Payment amount").fill("1")
                    page.route("**/api/v1/payments", lambda route: route.abort(), times=1)
                    dialog.get_by_role("button", name="Record payment").click()
                    expect(dialog.get_by_role("alert")).to_be_visible()
                    dialog.get_by_role("button", name="Cancel").click()
                    prefix = "lifeledger.pending-payment.v1:"
                    self.assertTrue(page.evaluate("(prefix) => Object.keys(sessionStorage).some(key => key.startsWith(prefix))", prefix))
                    page.get_by_role("button", name="Sign out").click()
                    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
                    self.assertFalse(page.evaluate("(prefix) => Object.keys(sessionStorage).some(key => key.startsWith(prefix))", prefix))
                    page.reload()
                    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
                    self.register(page)
                    expect(page.get_by_role("heading", name="What would you like to track?")).to_be_visible()
                    self.section(page, "Budgets")
                    expect(page.get_by_text("No budgets yet.")).to_be_visible()
                finally:
                    page.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
