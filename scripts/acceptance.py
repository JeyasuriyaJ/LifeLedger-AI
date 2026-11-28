"""Run A and B against a disposable PostgreSQL database. Starts and restarts its own API."""
import datetime as dt
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import uuid
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:" + os.environ.get("TEST_API_PORT", "18184") + "/api/v1"
JAR = ROOT / "backend/target/lifeledger-0.1.0.jar"


def request(method, path, payload=None, token=None, key=None, expected=200):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if key:
        headers["Idempotency-Key"] = key
    req = urllib.request.Request(BASE + path, data=None if payload is None else json.dumps(payload).encode(),
                                 method=method, headers=headers)
    try:
        response = urllib.request.urlopen(req, timeout=10)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        body = response.read()
        assert response.status == expected, (method, path, response.status, body[:500])
        return json.loads(body) if body else {}


class ApiFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("TEST_DATABASE_URL"):
            raise RuntimeError("Set TEST_DATABASE_URL to an isolated PostgreSQL database for this test.")
        cls.log = open(os.environ["TEST_SERVER_LOG"], "w+b") if "TEST_SERVER_LOG" in os.environ else tempfile.TemporaryFile()
        cls.addClassCleanup(cls.log.close)
        if os.environ.get("TEST_WITH_DOCUMENTS") == "1":
            from document_fixture import services
            cls.addClassCleanup(services().close)
        cls.start()

    @classmethod
    def start(cls):
        env = dict(os.environ, DATABASE_URL=os.environ["TEST_DATABASE_URL"], PORT=BASE.split(":")[2].split("/")[0],
                   SCHEDULE_INTERVAL_MS="300", LISTEN_ADDRESS="127.0.0.1")
        java = Path(os.environ["JAVA_HOME"]) / "bin/java" if "JAVA_HOME" in os.environ else "java"
        cls.process = subprocess.Popen([str(java), "-jar", str(JAR)], env=env, stdout=cls.log, stderr=subprocess.STDOUT)
        cls.addClassCleanup(cls.stop)
        for _ in range(160):
            if cls.process.poll() is not None:
                cls.log.seek(0)
                raise RuntimeError(cls.log.read().decode(errors="replace")[-6000:])
            try:
                request("GET", "/health")
                return
            except (OSError, AssertionError):
                time.sleep(0.25)
        raise RuntimeError("Server did not start")

    @classmethod
    def stop(cls):
        if cls.process.poll() is None:
            cls.process.terminate()
            cls.process.wait(timeout=30)


class LedgerWorkflows(ApiFixture):
    def account(self):
        login = {"email": f"{uuid.uuid4()}@example.test", "password": secrets.token_urlsafe(20)}
        request("POST", "/auth/register", dict(login, displayName="Ledger test"), expected=201)
        token = request("POST", "/auth/login", login)["data"]["accessToken"]
        return login, token

    def test_a_bill_partial_payment_and_restart(self):
        login, token = self.account()
        today = dt.date.today().isoformat()
        bill = request("POST", "/bills", {"provider": "Electricity", "amount": "5000", "currency": "INR", "nextDueDate": today}, token, expected=201)["data"]
        for _ in range(40):
            obligations = request("GET", "/obligations", token=token)["data"]
            if obligations:
                break
            time.sleep(0.25)
        self.assertEqual(len(obligations), 1)
        obligation = obligations[0]
        self.assertEqual(obligation["sourceId"], bill["id"])
        path = "/obligations/" + obligation["id"]
        payment = {"amount": "2000", "currency": "INR", "obligationId": obligation["id"], "paymentDate": today}
        key = str(uuid.uuid4())
        first = request("POST", "/payments", payment, token, key, 201)["data"]
        replay = request("POST", "/payments", dict(payment, amount="2000.00"), token, key, 201)["data"]
        self.assertEqual(first["id"], replay["id"])
        request("POST", "/payments", dict(payment, amount="2001"), token, key, 409)
        partial = request("GET", path, token=token)["data"]
        self.assertEqual(partial["status"], "partially_paid")
        self.assertEqual(Decimal(partial["outstandingAmount"]), 3000)
        request("POST", "/payments", dict(payment, amount="3001"), token, str(uuid.uuid4()), 409)
        request("POST", "/payments", dict(payment, amount="3000"), token, str(uuid.uuid4()), 201)
        self.stop()
        self.start()
        token = request("POST", "/auth/login", login)["data"]["accessToken"]
        paid = request("GET", path, token=token)["data"]
        self.assertEqual(paid["status"], "paid")
        self.assertEqual(Decimal(paid["outstandingAmount"]), 0)
        self.assertEqual(len(paid["payments"]), 2)
        self.assertEqual(request("GET", "/bills/"+bill["id"], token=token)["data"]["provider"], "Electricity")
        _, stranger = self.account()
        request("GET", path, token=stranger, expected=404)
        request("POST", "/payments", payment, stranger, str(uuid.uuid4()), 404)

    def test_b_budget_without_double_counting_or_currency_mixing(self):
        _, token = self.account()
        category = request("GET", "/categories", token=token)["data"][0]["id"]
        expense = {"currency":"INR","amount":"400","categoryId":category,"expenseDate":"2026-11-15","status":"completed"}
        row = request("POST", "/expenses", expense, token, expected=201)["data"]
        request("POST","/expenses",dict(expense,currency="USD"),token,expected=201)
        request("POST","/expenses",dict(expense,status="pending"),token,expected=201)
        budget = request("POST","/budgets",{"amount":"1000","currency":"INR","periodStart":"2026-11-01","periodEnd":"2026-12-01","categoryId":category},token,expected=201)["data"]
        request("POST","/payments",{"amount":"200","currency":"INR","expenseId":row["id"],"paymentDate":"2026-11-16"},token,str(uuid.uuid4()),201)
        result = request("GET","/budgets/"+budget["id"]+"/performance",token=token)["data"]
        self.assertEqual(Decimal(result["spentAmount"]),400)
        self.assertEqual(Decimal(result["remainingAmount"]),600)
        self.assertEqual(Decimal(result["utilizationPercent"]),40)
        summary = request("GET","/dashboard/summary?from=2026-11-01&to=2026-11-30",token=token)["data"]
        totals = {r["currency"]:r for r in summary["totals"]}
        self.assertEqual(Decimal(totals["INR"]["completedExpenseAmount"]),400)
        self.assertEqual(Decimal(totals["INR"]["paymentAmount"]),200)
        self.assertEqual(Decimal(totals["USD"]["completedExpenseAmount"]),400)


    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1","requires local document fixture")
    def test_c_review_and_authorized_evidence(self):
        from document_fixture import pdf
        import hashlib
        _, token=self.account()
        _, other=self.account()
        content=pdf("Warranty reference: LL-4815")
        upload=request("POST","/documents/upload-session",{"fileName":"Blender warranty.pdf","mimeType":"application/pdf","sizeBytes":len(content)},token,expected=201)["data"]
        doc=upload["documentId"]
        with urllib.request.urlopen(urllib.request.Request(upload["uploadUrl"],content,upload["uploadHeaders"],method="PUT")) as response:
            self.assertEqual(response.status,200)
        request("POST",f"/documents/{doc}/complete",{"contentHash":hashlib.sha256(content).hexdigest()},token,expected=202)
        for _ in range(100):
            rows=request("GET",f"/documents/{doc}/extractions",token=token)["data"]
            if rows:
                break
            time.sleep(.2)
        self.assertTrue(rows,"No reviewable extraction")
        ex=rows[0]
        self.assertEqual(ex["result"]["fields"]["Warranty reference"],"LL-4815")
        path=f"/documents/{doc}/extractions/{ex['id']}/confirm"
        request("POST",path,{},other,expected=404)
        self.assertEqual(request("POST",path,{},token)["data"]["status"],"confirmed")
        conv=request("POST","/ai/conversations",{},token,expected=201)["data"]["id"]
        chat=f"/ai/conversations/{conv}/messages"
        answer=request("POST",chat,{"content":"What is my blender warranty reference?"},token)["data"]
        self.assertIn("LL-4815",answer["answer"])
        self.assertEqual(answer["citations"][0]["id"],doc)
        self.assertFalse(request("POST",chat,{"content":"What is my pension forecast?"},token)["data"]["citations"])
        request("GET",f"/documents/{doc}/download",token=other,expected=404)
        other_conv=request("POST","/ai/conversations",{},other,expected=201)["data"]["id"]
        self.assertFalse(request("POST",f"/ai/conversations/{other_conv}/messages",{"content":"What is my blender warranty reference?"},other)["data"]["citations"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
