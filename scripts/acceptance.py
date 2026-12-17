"""Run A and B against a disposable PostgreSQL database. Starts and restarts its own API."""
import base64
import datetime as dt
import hashlib
import hmac
import http.client
import http.cookiejar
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
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:" + os.environ.get("TEST_API_PORT", "18184") + "/api/v1"
JAR = Path(os.environ.get("TEST_BACKEND_JAR", ROOT / "backend/target/lifeledger-0.1.0.jar"))


def request(method, path, payload=None, token=None, key=None, expected=200, retry_fixture_auth=False):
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
    if retry_fixture_auth and response.status == 429:
        with response:
            delay = int(response.headers["Retry-After"])
        if 0 < delay <= 60:
            time.sleep(delay)
            return request(method, path, payload, token, key, expected)
    with response:
        body = response.read()
        accepted = expected if isinstance(expected, tuple) else (expected,)
        assert response.status in accepted, (method, path, response.status, body[:500])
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
            cls.local_services = services()
            cls.addClassCleanup(cls.local_services.close)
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
            except (OSError, AssertionError, http.client.BadStatusLine):
                # Windows may echo the probe while the ephemeral port is
                # unbound. Retry only this read-only startup check.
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
        request("POST", "/auth/register", dict(login, displayName="Ledger test"), expected=201, retry_fixture_auth=True)
        token = request("POST", "/auth/login", login, retry_fixture_auth=True)["data"]["accessToken"]
        return login, token

    @unittest.skipUnless(os.getenv("REMINDER_LEAD_DAYS") == "2", "requires two-day reminder fixture")
    def test_automatic_reminders_cover_all_source_types(self):
        _, token = self.account()
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
        due = str(today+dt.timedelta(days=3))
        due_zone = {"timeZone":"Asia/Kolkata","frequency":"monthly","interval":1}
        common = {"amount":"42","currency":"INR"}
        bill = request("POST", "/bills", dict(common,provider="Electricity",nextDueDate=due),token,expected=201)["data"]
        sub = request("POST", "/subscriptions", dict(common,provider="Internet",billingCycle="monthly",
                                                    nextRenewalDate=due),token,expected=201)["data"]
        insurance = request("POST", "/insurance-policies", {"insurer":"Fixture Insurance","category":"Home",
                             "startDate":str(today),"status":"active","premiumSchedule":dict(common,**due_zone,
                             nextDueDate=due)},token,expected=201)["data"]
        loan = request("POST", "/loans", {"lender":"Fixture Loan","principal":"100","currency":"INR",
                       "startDate":str(today),"paymentFrequency":"monthly"},token,expected=201)["data"]
        installment = request("POST", f"/loans/{loan['id']}/installments", {"dueDate":due,
                              "principalDue":"38","interestDue":"4"},token,expected=201)["data"]
        asset = request("POST", "/assets", {"name":"Test appliance","category":"Home"},token,expected=201)["data"]
        warranty = request("POST", f"/assets/{asset['id']}/warranties", {"provider":"Fixture Warranty",
                           "startDate":str(today),"endDate":due},token,expected=201)["data"]
        maintenance = request("POST", "/maintenance", {"maintenanceDate":due,"status":"scheduled"},token,expected=201)["data"]
        budget = request("POST", "/budgets", dict(common,periodStart=str(today),periodEnd=due),token,expected=201)["data"]
        expected = {kind:row["id"] for kind,row in {
            "bill":bill, "subscription":sub, "insurance_policy":insurance, "loan_installment":installment,
            "warranty":warranty, "maintenance":maintenance, "budget":budget,
        }.items()}
        for _ in range(60):
            reminders = request("GET", "/reminders", token=token)["data"]
            if len(reminders) >= len(expected):
                break
            time.sleep(.25)
        self.assertEqual(len(reminders), len(expected))
        self.assertEqual({row["sourceType"]:row["sourceId"] for row in reminders}, expected)
        self.assertEqual({row["channel"] for row in reminders}, {"in_app"})

    def test_inactive_reference_history(self):
        _, token = self.account()
        _, other = self.account()
        category = request("POST","/categories",{"name":"Historical category","type":"expense"},token,expected=201)["data"]["id"]
        method = request("POST","/payment-methods",{"name":"Old card"},token,expected=201)["data"]["id"]
        expense = {"amount":"90","currency":"INR","expenseDate":"2026-12-01","categoryId":category,
                   "paymentMethodId":method,"status":"completed"}
        eid = request("POST","/expenses",expense,token,expected=201)["data"]["id"]
        payment = {"amount":"25","currency":"INR","paymentDate":"2026-12-01","expenseId":eid,"paymentMethodId":method}
        key=str(uuid.uuid4())
        paid=request("POST","/payments",payment,token,key,201)["data"]
        for resource,record in [("categories",category),("payment-methods",method)]:
            path=f"/{resource}/{record}"
            request("PATCH",path,{"active":False},other,expected=404)
            request("PATCH",path,{"active":False},token)
            self.assertNotIn(record,[r["id"] for r in request("GET",f"/{resource}?active=true",token=token)["data"]])
            request("DELETE",path,token=token,expected=409)
        changed=request("PATCH","/expenses/"+eid,{"description":"Reviewed","categoryId":category,"paymentMethodId":method},token)["data"]
        self.assertEqual((changed["categoryId"],changed["paymentMethodId"]),(category,method))
        request("POST","/expenses",expense,token,expected=422)
        request("POST","/payments",payment,token,str(uuid.uuid4()),422)
        self.assertEqual(request("POST","/payments",payment,token,key,201)["data"]["id"],paid["id"])
        request("PATCH","/payment-methods/"+method,{"active":True},token)
        request("POST","/payments",payment,token,str(uuid.uuid4()),201)
        request("PATCH","/categories/"+category,{"active":True},token)
        request("POST","/expenses",expense,token,expected=201)

    @unittest.skipUnless(os.getenv("TEST_DISPOSABLE_CLUSTER") == "1", "requires scripts/run_acceptance.py")
    def test_interrupted_installment_payment(self):
        _, token = self.account()
        today = dt.date.today().isoformat()
        loan = request("POST", "/loans", {"lender":"Fixture lender","principal":"100","currency":"INR",
                       "startDate":today,"paymentFrequency":"monthly"}, token, expected=201)["data"]
        path = f"/loans/{loan['id']}/installments"
        item = request("POST", path, {"principalDue":"90","interestDue":"10","dueDate":today},
                       token, expected=201)["data"]
        owner = uuid.UUID(request("GET", "/users/me", token=token)["data"]["id"])
        def sql(statement):
            subprocess.run(["psql", "-X", "-v", "ON_ERROR_STOP=1", "-c", statement],
                           check=True, stdout=subprocess.DEVNULL)
        sql(f"""CREATE FUNCTION fixture_abort_payment() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN RAISE EXCEPTION 'fixture rollback'; END; $$;
                CREATE TRIGGER fixture_abort_payment BEFORE INSERT ON audit_logs FOR EACH ROW
                WHEN (NEW.owner_user_id = '{owner}' AND NEW.action = 'record_payment')
                EXECUTE FUNCTION fixture_abort_payment();""")
        payment = {"obligationId":item["obligation"]["id"],"amount":"100","currency":"INR","paymentDate":today}
        key = str(uuid.uuid4())
        try:
            request("POST", "/payments", payment, token, key, 500)
            detail = request("GET", f"{path}/{item['id']}", token=token)["data"]
            self.assertNotEqual(detail["status"], "paid")
            self.assertEqual(Decimal(detail["obligation"]["outstandingAmount"]), 100)
            self.assertEqual(request("GET", "/payments", token=token)["data"], [])
        finally:
            sql("DROP TRIGGER fixture_abort_payment ON audit_logs; DROP FUNCTION fixture_abort_payment()")
        first = request("POST", "/payments", payment, token, key, 201)["data"]
        self.assertEqual(request("POST", "/payments", payment, token, key, 201)["data"]["id"], first["id"])
        self.assertEqual(request("GET", f"{path}/{item['id']}", token=token)["data"]["status"], "paid")

    def test_competing_expense_and_maintenance_payments(self):
        _, token = self.account()
        category = request("POST", "/categories", {"name":"Repairs","type":"expense"}, token, expected=201)["data"]
        today = dt.date.today().isoformat()
        for path, link, record in [
            ("/expenses", "expenseId", {"amount":"100","currency":"INR","expenseDate":today,
                                        "categoryId":category["id"],"status":"completed"}),
            ("/maintenance", "maintenanceId", {"cost":"100","currency":"INR","maintenanceDate":today,
                                                "status":"completed"})
        ]:
            with self.subTest(target=path):
                target = request("POST", path, record, token, expected=201)["data"]["id"]
                payment = {link:target,"amount":"70","currency":"INR","paymentDate":today}
                keys = [str(uuid.uuid4()), str(uuid.uuid4())]
                with ThreadPoolExecutor(max_workers=2) as executor:
                    replies = list(executor.map(lambda key: request("POST", "/payments", payment, token, key,
                                                                    expected=(201,409)), keys))
                winners = [i for i, reply in enumerate(replies) if "data" in reply and reply["data"]]
                self.assertEqual(len(winners), 1)
                winner = winners[0]
                self.assertEqual(replies[1-winner]["error"]["code"], "PAYMENT_EXCEEDS_OUTSTANDING")
                replay = request("POST", "/payments", payment, token, keys[winner], 201)
                self.assertEqual(replay["data"]["id"], replies[winner]["data"]["id"])
                request("POST", "/payments", dict(payment, amount="30"), token, str(uuid.uuid4()), 201)
                history = request("GET", f"/payments?{link}={target}", token=token)["data"]
                self.assertEqual(sorted(Decimal(row["amount"]) for row in history), [30,70])

    @unittest.skipUnless(os.getenv("TEST_DISPOSABLE_CLUSTER")=="1","requires disposable database audit access")
    def test_catalog_change_metadata(self):
        _, token=self.account()
        _, outsider=self.account()
        owner=request("GET","/users/me",token=token)["data"]["id"]
        asset=request("POST","/assets",dict(name="Desk",category="Home"),token,expected=201)["data"]["id"]
        date="2026-12-01"
        money=dict(amount="100",currency="INR")
        cases=[
            ("categories",dict(name="Fixture",type="expense"),dict(name="Travel",active=False)),
            ("payment-methods",dict(name="Cash"),dict(name="Cash wallet",active=False)),
            ("income",dict(**money,source="Work",incomeDate=date),dict(description="Private",source="Salary")),
            ("budgets",dict(**money,periodStart=date,periodEnd="2027-01-01"),dict(amount="105.00")),
            ("bills",dict(**money,provider="Utility",nextDueDate=date),dict(accountLabel="Household")),
            ("subscriptions",dict(**money,provider="Music",billingCycle="monthly",nextRenewalDate=date),dict(plan="Family")),
            ("assets",dict(name="Oven",category="Home"),dict(location="Kitchen",identifier="Private ID")),
            ("warranties",dict(provider="Store",startDate=date),dict(coverage="Parts")),
            ("maintenance",dict(maintenanceDate=date,status="scheduled"),dict(notes="Private",provider="Shop")),
            ("insurance-policies",dict(insurer="Cover",category="Home",startDate=date,status="active"),
             dict(insuredParties=["Private"],coverage={"description":"Home cover"})),
            ("loans",dict(lender="Bank",principal="500",currency="INR",startDate=date,paymentFrequency="monthly"),
             dict(lender="Credit Union")),
        ]
        for resource,create,edit in cases:
            with self.subTest(resource=resource):
                path="/"+resource
                create_path=f"/assets/{asset}/warranties" if resource=="warranties" else path
                entity=request("POST",create_path,create,token,expected=201)["data"]["id"]
                path+="/"+entity
                request("PATCH",path,edit,outsider,expected=404)
                request("PATCH",path,edit,token)
                request("PATCH",path,edit,token)
                request("PATCH",path,dict(unknownField="Private"),token,expected=400)
                query=f"""select json_build_object('owner',owner_user_id,'metadata',change_metadata)
                          from audit_logs where entity_id='{uuid.UUID(entity)}' and action='update'
                          order by created_at,id"""
                rows=[json.loads(line) for line in subprocess.check_output(
                    ["psql","-XAt","-v","ON_ERROR_STOP=1","-c",query],text=True).splitlines()]
                self.assertEqual(rows,[{"owner":owner,"metadata":{"changedFields":sorted(edit)}},
                                       {"owner":owner,"metadata":{"changedFields":[]}}])

    @unittest.skipUnless(os.getenv("TEST_DISPOSABLE_CLUSTER")=="1","requires disposable database audit access")
    def test_expense_change_metadata(self):
        _, token=self.account()
        _, other=self.account()
        owner=request("GET","/users/me",token=token)["data"]["id"]
        category=request("POST","/categories",{"name":"Audit fixture","type":"expense"},token,expected=201)["data"]["id"]
        expense=request("POST","/expenses",{"categoryId":category,"amount":"10","expenseDate":"2026-12-01",
            "currency":"INR","tags":["one"],"status":"completed"},token,expected=201)["data"]["id"]
        path="/expenses/"+expense
        body={"amount":"10.00","description":"Private fixture description","tags":["two"],"documentIds":[]}
        request("PATCH",path,body,other,expected=404)
        request("PATCH",path,body,token)
        request("PATCH",path,body,token)
        request("PATCH",path,{"amount":"-2"},token,expected=422)
        query=f"""select json_build_object('owner',owner_user_id,'metadata',change_metadata)
                  from audit_logs where entity_id='{uuid.UUID(expense)}' and action='update'
                  order by created_at,id"""
        rows=[json.loads(line) for line in subprocess.check_output(
            ["psql","-XAt","-v","ON_ERROR_STOP=1","-c",query],text=True).splitlines()]
        self.assertEqual(rows,[{"owner":owner,"metadata":{"changedFields":["description","tags"]}},
                               {"owner":owner,"metadata":{"changedFields":[]}}])

    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1","requires document storage")
    def test_concurrent_duplicate_uploads(self):
        from document_fixture import pdf
        _,token=self.account()
        _,other=self.account()
        content=pdf("Merchant: Riverside\nInvoice total: INR 700")
        checksum={"contentHash":hashlib.sha256(content).hexdigest()}
        def stage(auth,name):
            data=request("POST","/documents/upload-session",dict(fileName=name,sizeBytes=len(content),
                mimeType="application/pdf"),auth,expected=201)["data"]
            with urllib.request.urlopen(urllib.request.Request(data["uploadUrl"],content,
                    data["uploadHeaders"],method="PUT"),timeout=10) as response:
                self.assertEqual(response.status,200)
            return data["documentId"]
        ids=[stage(token,name) for name in ("original.pdf","renamed.pdf")]
        self.assertNotEqual(*ids)
        def complete(doc):
            return request("POST",f"/documents/{doc}/complete",checksum,token,expected=(202,409))
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses=list(pool.map(complete,ids))
        self.assertEqual(sum("error" in response for response in responses),1)
        winner=ids[next(i for i,r in enumerate(responses) if "error" not in r)]
        request("POST",f"/documents/{winner}/complete",checksum,token,expected=202)
        self.assertEqual([row["id"] for row in request("GET","/documents",token=token)["data"]
                          if row.get("contentHash")==checksum["contentHash"]],[winner])
        independent=stage(other,"original.pdf")
        request("POST",f"/documents/{independent}/complete",checksum,other,expected=202)
        request("GET",f"/documents/{independent}",token=token,expected=404)
        request("GET",f"/documents/{winner}",token=other,expected=404)

    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1","requires document storage")
    def test_concurrent_invoice_drafts(self):
        from document_fixture import pdf
        _,token=self.account()
        _,other=self.account()
        content=pdf("Merchant: Market Square\nGrand Total: INR 90.00")
        upload=request("POST","/documents/upload-session",{"fileName":"market.pdf","mimeType":"application/pdf",
                       "sizeBytes":len(content)},token,expected=201)["data"]
        with urllib.request.urlopen(urllib.request.Request(upload["uploadUrl"],content,upload["uploadHeaders"],method="PUT")) as result:
            self.assertEqual(result.status,200)
        doc=upload["documentId"]
        request("POST",f"/documents/{doc}/complete",{"contentHash":hashlib.sha256(content).hexdigest()},token,expected=202)
        category=request("POST","/categories",{"type":"expense","name":"Shopping"},token,expected=201)["data"]
        item={"amount":"90.00","currency":"INR","categoryId":category["id"],"expenseDate":"2026-12-10",
              "documentIds":[doc],"status":"pending"}
        path="/expenses?checkInvoice=true"
        request("POST",path,item,other,expected=404)
        with ThreadPoolExecutor(max_workers=3) as pool:
            replies=list(pool.map(lambda amount:request("POST",path,dict(item,amount=amount),token,expected=(201,409)),
                                  ["90","90.00","90.0000"]))
        self.assertEqual(sum(bool(row.get("data")) for row in replies),1)
        self.assertEqual([row["error"]["code"] for row in replies if row.get("error")],["DUPLICATE_INVOICE_EXPENSE"]*2)
        self.assertEqual(len(request("GET","/expenses",token=token)["data"]),1)
        request("POST",path,dict(item,amount="25"),token,expected=201)
        request("POST","/expenses",item,token,expected=201)

    def test_premium_calendar_days_and_recurrence_validation(self):
        _, token=self.account()
        _, other=self.account()
        today=dt.date.today()
        due=today+dt.timedelta(days=2)
        schedule=dict(frequency="custom",interval=10,timeZone="Asia/Kolkata",amount="9.25",
                      currency="INR",nextDueDate=str(due))
        policy=dict(insurer="Calendar",category="Home",startDate=str(today),status="active",
                    endDate=str(due+dt.timedelta(days=20)))
        for invalid in [dict(interval=0),dict(interval=1.5),dict(interval=True),dict(interval=1001),
                        dict(timeZone="Unlisted"),dict(dayOfMonth=5),dict(monthOfYear=11)]:
            body=dict(policy,premiumSchedule=dict(schedule,**invalid))
            request("POST","/insurance-policies",body,token,expected=422)
        for rule in [dict(frequency="weekly",dayOfMonth=2),dict(frequency="monthly",monthOfYear=2),
                     dict(frequency="custom"),dict(frequency="yearly",monthOfYear=13)]:
            body=dict(provider="Utility",currency="INR",amount="15",nextDueDate=str(due),
                      recurrence=dict(rule,interval=1,timeZone="Asia/Kolkata"))
            request("POST","/bills",body,token,expected=422)
        created=request("POST","/insurance-policies",dict(policy,premiumSchedule=schedule),token,expected=201)["data"]
        path="/insurance-policies/"+created["id"]
        for _ in range(60):
            current=request("GET",path,token=token)["data"]
            if current["premiumSchedule"]["nextDueDate"]==str(due+dt.timedelta(days=30)):
                break
            time.sleep(.25)
        self.assertEqual(current["premiumSchedule"]["nextDueDate"],str(due+dt.timedelta(days=30)))
        query="/obligations?sourceType=insurance_policy&sort=dueDate,asc"
        obligations=request("GET",query,token=token)["data"]
        self.assertEqual([r["dueDate"] for r in obligations],[str(due+dt.timedelta(days=n)) for n in (0,10,20)])
        self.assertTrue(all(Decimal(r["amountDue"])==Decimal("9.25") and r["currency"]=="INR" for r in obligations))
        self.assertEqual(request("GET",query,token=other)["data"],[])
        request("PATCH",path,dict(premiumSchedule=None),token)
        self.assertEqual([r["id"] for r in request("GET",query,token=token)["data"]],[r["id"] for r in obligations])

    def test_archive_visibility_and_ownership(self):
        _, owner = self.account()
        _, outsider = self.account()
        day = dt.date.today().isoformat()
        cases = {
            "income": dict(amount="25",currency="INR",incomeDate=day,source="Contract"),
            "assets": dict(name="Washer",category="Appliance"),
            "insurance-policies": dict(insurer="Fixture",category="Home",status="active",startDate=day),
            "budgets": dict(periodStart="2027-01-01",periodEnd="2027-02-01",amount="90",currency="INR"),
            "loans": dict(lender="Fixture",principal="100",currency="INR",startDate=day,paymentFrequency="monthly"),
        }
        for resource, body in cases.items():
            with self.subTest(resource=resource):
                path = "/" + resource
                record = request("POST", path, body, owner, expected=201)["data"]["id"]
                detail = path + "/" + record
                archive = detail + "/archive"
                request("POST", archive, token=outsider, expected=404)
                self.assertIsNone(request("GET", detail, token=owner)["data"]["archivedAt"])
                archived = request("POST", archive, token=owner)["data"]
                self.assertTrue(archived["archivedAt"])
                self.assertEqual(request("POST", archive, token=owner)["data"], archived)
                for token, query, visible in [(owner,"",False),(owner,"?archived=false",False),
                                               (owner,"?archived=true",True),(outsider,"?archived=true",False)]:
                    rows = request("GET", path + query, token=token)["data"]
                    self.assertEqual(record in [row["id"] for row in rows], visible)

    @unittest.skipUnless(os.getenv("TEST_DISPOSABLE_CLUSTER")=="1","requires disposable audit database")
    def test_concurrent_lifecycle_retries(self):
        _, token = self.account()
        _, other = self.account()
        today = dt.date.today().isoformat()
        asset = request("POST","/assets",dict(name="Printer",category="Office"),token,expected=201)["data"]
        request("POST","/bills",dict(provider="Power",amount="12",currency="INR",nextDueDate=today),token,expected=201)
        for _ in range(60):
            dues = request("GET","/obligations",token=token)["data"]
            if dues:
                break
            time.sleep(.25)
        self.assertEqual(len(dues),1)
        subscription = request("POST","/subscriptions",dict(provider="Music",billingCycle="monthly",
            amount="15",currency="INR",nextRenewalDate=today),token,expected=201)["data"]
        for resource, row, action in [("assets",asset,"archive"), ("obligations",dues[0],"cancel"),
                                      ("subscriptions",subscription,"cancel")]:
            with self.subTest(resource=resource):
                path=f"/{resource}/{row['id']}/{action}"
                request("POST",path,{},other,expected=404)
                with ThreadPoolExecutor(max_workers=3) as pool:
                    results=list(pool.map(lambda _: request("POST",path,{},token)["data"],range(3)))
                self.assertEqual(results,[results[0]]*3)
                if action=="cancel":
                    self.assertEqual(results[0]["status"],"cancelled")
                query=f"select count(*) from audit_logs where entity_id='{uuid.UUID(row['id'])}' and action='{action}'"
                self.assertEqual(subprocess.check_output(["psql","-XAt","-v","ON_ERROR_STOP=1","-c",query],text=True).strip(),"1")

    def test_scheduled_cancellation_replay(self):
        _, token = self.account()
        today = dt.datetime.now(dt.timezone.utc).date()
        renewal = (today+dt.timedelta(days=45)).isoformat()
        item = request("POST","/subscriptions",dict(provider="Books",billingCycle="monthly",
            amount="55",currency="INR",nextRenewalDate=renewal),token,expected=201)["data"]
        path="/subscriptions/"+item["id"]
        self.assertIsNone(item["cancelOn"])
        first = dict(effectiveDate=(today+dt.timedelta(days=7)).isoformat())
        saved = request("POST",path+"/cancel",first,token)["data"]
        self.assertEqual(saved["status"],"active")
        self.assertEqual(saved["cancelOn"],first["effectiveDate"])
        self.assertEqual(request("POST",path+"/cancel",first,token)["data"],saved)
        self.assertEqual(request("GET","/subscriptions",token=token)["data"][0]["cancelOn"],first["effectiveDate"])
        denied=request("PATCH",path,{"cancelOn":renewal},token,expected=400)
        self.assertEqual(denied["error"]["code"],"MALFORMED_REQUEST")
        self.assertEqual(request("GET",path,token=token)["data"]["cancelOn"],first["effectiveDate"])
        cancelled=request("POST",path+"/cancel",{},token)["data"]
        self.assertEqual(cancelled["status"],"cancelled")
        self.assertLess(cancelled["cancelOn"],first["effectiveDate"])

    def test_final_field_combinations(self):
        _, token = self.account()
        def bad(method, path, body, field):
            error = request(method,path,body,token,expected=422)["error"]
            self.assertEqual(error["code"], "VALIDATION_ERROR")
            self.assertEqual(error["details"][0]["field"], field)
        for path, body, amount, currency in [
            ("/assets",{"name":"Washer","category":"Appliance"},"purchaseAmount","purchaseCurrency"),
            ("/maintenance",{"maintenanceDate":"2026-12-01","status":"scheduled"},"cost","currency")
        ]:
            bad("POST",path,dict(body,**{amount:"10"}),currency)
            row = request("POST",path,dict(body,**{amount:"10",currency:"INR"}),token,expected=201)["data"]
            detail = path+"/"+row["id"]
            bad("PATCH", detail, {currency:None}, currency)
            self.assertEqual(request("GET",detail,token=token)["data"][currency],"INR")
            cleared = request("PATCH",detail,{amount:None,currency:None},token)["data"]
            self.assertIsNone(cleared[amount])
        budget = {"periodStart":"2026-12-01","periodEnd":"2027-01-01","currency":"INR","amount":"10"}
        row = request("POST","/budgets",budget,token,expected=201)["data"]
        bad("PATCH","/budgets/"+row["id"],{"periodStart":"2027-01-01"},"periodEnd")
        method = request("POST","/payment-methods",{"name":"Card"},token,expected=201)["data"]
        bad("PATCH","/payment-methods/"+method["id"],{"active":None},"active")
        bad("POST","/categories",{"type":"expense"},"name")
        policy=dict(insurer="Fixture",category="Home",status="active",startDate="2026-12-01")
        for value in [{"description":"  "},{"description":"x"*4097},{"description":"Cover","extra":"value"},[]]:
            bad("POST","/insurance-policies",dict(policy,coverage=value),"coverage")
        bad("POST","/insurance-policies",dict(policy,insuredParties=[False]),"insuredParties")
        bad("POST","/insurance-policies",dict(policy,endDate="2026-11-30"),"endDate")
        loan=dict(lender="Fixture",principal="100",currency="INR",startDate="2026-12-01",paymentFrequency="monthly")
        for rate in ["-1","0.0000001","1000",0.5]:
            bad("POST","/loans",dict(loan,interestRate=rate),"interestRate")
        bad("POST","/loans",dict(loan,status=None),"status")
        bad("POST","/loans",dict(loan,endDate="2026-11-30"),"endDate")
        category=request("POST","/categories",{"name":"Tags","type":"expense"},token,expected=201)["data"]["id"]
        expense=dict(amount="5",currency="INR",expenseDate="2026-12-01",status="completed",categoryId=category)
        for tags in [None,42,[{}],["x"*501],["x"]*101]:
            bad("POST","/expenses",dict(expense,tags=tags),"tags")
        for body,field in [
            ({"amount":"invalid"},"amount"),({"categoryId":"1-1-1-1-1"},"categoryId"),
            ({"currency":"ZZZ"},"currency"),({"periodStart":"2026-02-30"},"periodStart"),
        ]:
            bad("POST","/budgets",dict(budget,**body),field)
        bad("PATCH","/payment-methods/"+method["id"],{"active":"false"},"active")
        sub = request("POST","/subscriptions",{"provider":"Fixture","billingCycle":"monthly","amount":"5",
                      "currency":"INR","nextRenewalDate":"2027-01-01"},token,expected=201)["data"]
        bad("PATCH","/subscriptions/"+sub["id"],{"status":None},"status")
        for invalid in [None, [], {"effectiveFrom":"2027-01-01"}, {"amount":"5","currency":"INR","effectiveFrom":"2027-01-01","typo":True}]:
            bad("PATCH","/subscriptions/"+sub["id"],{"newPrice":invalid},"newPrice")
        self.assertEqual(len(request("GET","/subscriptions/"+sub["id"]+"/price-history",token=token)["data"]),1)

    def test_list_contracts(self):
        _, token = self.account()
        _, other = self.account()
        for name, amount in [("Beta","20"),("Alpha","20"),("Alpha","10")]:
            request("POST","/income",{"source":name,"amount":amount,"incomeDate":"2026-11-01","currency":"INR"},
                    token, expected=201)
        path="/income?sort=source,asc&sort=amount,desc&size=2"
        first=request("GET",path,token=token)
        second=request("GET",path+"&page=1",token=token)
        self.assertEqual([(r["source"],Decimal(r["amount"])) for r in first["data"]+second["data"]],
                         [("Alpha",20),("Alpha",10),("Beta",20)])
        self.assertEqual(request("GET",path,token=other)["data"],[])
        for endpoint in ["/income?sort=description,asc","/income?from=2026-11-02&to=2026-11-01",
                         "/income?renewalFrom=2026-01-01","/expenses?dueTo=2026-01-01",
                         "/expenses?categoryId=1-1-1-1-1","/expenses?status=COMPLETED",
                         "/categories?active=yes","/categories?type=all","/payment-methods?archived=true",
                         "/bills?archived=invalid","/subscriptions?status=completed",
                         "/obligations?sourceType=unknown","/obligations?status=settled",
                         "/maintenance?status=unknown","/insurance-policies?status=overdue",
                         "/income?from=2026-11-01&dueFrom=2026-11-01",
                         "/reminders?scheduledFrom=2026-11-02T00:00:00Z&scheduledTo=2026-11-01T00:00:00Z",
                         "/notifications?channel=in_app&channel=email","/notifications?size=101",
                         "/auth/sessions?sort=password,desc","/reminders?sort=status,sideways"]:
            request("GET",endpoint,token=token,expected=400)
        sessions=request("GET","/auth/sessions?sort=expiresAt,desc",token=token)
        self.assertEqual(sessions["pagination"]["totalElements"],1)

    def test_ledger_corrections_and_installment_ownership(self):
        _, token = self.account()
        _, other = self.account()
        today = dt.date.today()
        due = today + dt.timedelta(days=5)
        bill = request("POST", "/bills", {"provider":"Fixture Power","amount":"53","currency":"INR",
                       "nextDueDate":str(due)}, token, expected=201)["data"]
        for _ in range(60):
            rows = request("GET", "/obligations", token=token)["data"]
            if rows:
                break
            time.sleep(.25)
        self.assertEqual(len(rows), 1)
        request("PATCH", f"/bills/{bill['id']}", {"provider":"New name","amount":"53.0"}, token)
        request("PATCH", f"/bills/{bill['id']}", {"nextDueDate":str(due+dt.timedelta(days=1))}, token, expected=409)
        self.assertEqual(len(request("GET", "/obligations", token=token)["data"]), 1)

        body = {"lender":"Fixture Lender","principal":"900","currency":"INR","startDate":str(today),
                "paymentFrequency":"monthly"}
        loan = request("POST", "/loans", body, token, expected=201)["data"]
        path = f"/loans/{loan['id']}/installments"
        item = {"principalDue":"43","interestDue":"7","dueDate":str(due)}
        request("POST", path, item, other, expected=404)
        request("POST", path, dict(item, principalDue="0",interestDue="0"), token, expected=422)
        installment = request("POST", path, item, token, expected=201)["data"]
        self.assertEqual(Decimal(installment["amountDue"]), Decimal("50"))
        request("GET", f"{path}/{installment['id']}", token=other, expected=404)
        self.assertEqual(request("GET", path, token=token)["data"][0]["obligation"]["id"],
                         installment["obligation"]["id"])
        request("POST", "/payments", {"obligationId":installment["obligation"]["id"],"amount":"25",
            "currency":"INR","paymentDate":str(today)}, token, str(uuid.uuid4()), 201)
        partial = request("GET", f"{path}/{installment['id']}", token=token)["data"]
        self.assertEqual(partial["status"], "upcoming")
        self.assertEqual(partial["obligation"]["status"], "partially_paid")
        self.assertEqual(Decimal(partial["obligation"]["outstandingAmount"]), Decimal("25"))

    def test_notification_archive_ownership(self):
        _, token = self.account()
        _, other = self.account()
        now = dt.datetime.now(dt.timezone.utc)
        budget = request("POST", "/budgets", {"periodStart":str(now.date()-dt.timedelta(days=1)),
                         "periodEnd":str(now.date()+dt.timedelta(days=25)),"amount":"200","currency":"INR"},
                         token, expected=201)["data"]
        reminder = request("POST", "/reminders", {"sourceType":"budget","sourceId":budget["id"],
                           "scheduledAt":now.isoformat()}, token, expected=201)["data"]
        for _ in range(100):
            rows = request("GET", "/notifications", token=token)["data"]
            if rows:
                break
            time.sleep(.25)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["reminderId"], reminder["id"])
        path = f"/notifications/{rows[0]['id']}"
        request("GET", path, token=other, expected=404)
        request("POST", path+"/archive", token=other, expected=404)
        archived = request("POST", path+"/archive", token=token)["data"]
        self.assertTrue(archived["archivedAt"])
        self.assertEqual(request("POST", path+"/archive", token=token)["data"], archived)
        self.assertEqual(request("GET", "/notifications", token=token)["data"], [])
        self.assertEqual(request("GET", "/notifications?archived=true", token=token)["data"], [archived])
        self.assertEqual(request("GET", "/notifications?archived=true", token=other)["data"], [])

    @unittest.skipUnless(os.getenv("REMINDER_LEAD_DAYS") == "2", "requires two-day reminder fixture")
    def test_automatic_reminder_occurrences(self):
        _, token = self.account()
        _, other = self.account()
        zone = dt.timezone(dt.timedelta(hours=5, minutes=30))
        due = dt.datetime.now(zone).date() + dt.timedelta(days=3)
        asset = request("POST", "/assets", {"name":"Fixture", "category":"Equipment"}, token, expected=201)["data"]
        warranty = request("POST", f"/assets/{asset['id']}/warranties",
                           {"provider":"Fixture", "startDate":str(due-dt.timedelta(days=3)), "endDate":str(due)},
                           token, expected=201)["data"]
        bill = request("POST", "/bills", {"provider":"Fixture", "amount":"50", "currency":"INR", "nextDueDate":str(due)},
                       token, expected=201)["data"]
        for _ in range(60):
            rows = request("GET", "/reminders", token=token)["data"]
            if len(rows) == 2:
                break
            time.sleep(.25)
        self.assertEqual({row["sourceId"] for row in rows}, {warranty["id"], bill["id"]})
        expected = dt.datetime.combine(due-dt.timedelta(days=2), dt.time(9), zone)
        self.assertTrue(all(dt.datetime.fromisoformat(row["scheduledAt"].replace("Z","+00:00")) == expected for row in rows))
        request("PATCH", "/users/me/preferences", {"timezone":"Asia/Dubai"}, token)
        time.sleep(1)
        self.assertEqual({row["id"] for row in request("GET", "/reminders", token=token)["data"]},
                         {row["id"] for row in rows})
        self.assertEqual(request("GET", "/reminders", token=other)["data"], [])

        reminders = {row["sourceType"]: row for row in rows}
        for _ in range(40):
            match = next((row for row in request("GET", "/obligations", token=token)["data"]
                          if row["sourceId"] == bill["id"]), None)
            if match:
                break
            time.sleep(.25)
        self.assertIsNotNone(match)
        request("POST", "/payments", {"obligationId":match["id"], "amount":"50",
                "currency":"INR", "paymentDate":str(dt.datetime.now(zone).date())},
                token, str(uuid.uuid4()), 201)

        scheduled = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=2)).isoformat()
        for row in reminders.values():
            request("PATCH", f"/reminders/{row['id']}", {"scheduledAt":scheduled}, token)
        for _ in range(80):
            current = {row["id"]: row["status"] for row in request("GET", "/reminders", token=token)["data"]}
            if current.get(reminders["bill"]["id"]) == "cancelled" and current.get(reminders["warranty"]["id"]) == "delivered":
                break
            time.sleep(.25)
        self.assertEqual(current[reminders["bill"]["id"]], "cancelled")
        self.assertEqual(current[reminders["warranty"]["id"]], "delivered")
        notifications = request("GET", "/notifications?unread=true", token=token)["data"]
        self.assertEqual([(n["reminderId"], n["status"]) for n in notifications],
                         [(reminders["warranty"]["id"], "delivered")])
        self.assertEqual(request("GET", "/notifications", token=other)["data"], [])
        notification_path = f"/notifications/{notifications[0]['id']}/read"
        request("PATCH", notification_path, token=other, expected=404)
        request("PATCH", notification_path, token=token)
        self.assertEqual(request("GET", "/notifications?unread=true", token=token)["data"], [])


    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1","requires local document fixture")
    def test_worker_outage_recovers(self):
        from document_fixture import pdf
        _, token = self.account()
        content = pdf("Service reference: RECOVERY-721")
        upload = request("POST", "/documents/upload-session", {
            "fileName": "recovery.pdf", "mimeType": "application/pdf", "sizeBytes": len(content),
        }, token, expected=201)["data"]
        path = "/documents/" + upload["documentId"]
        with urllib.request.urlopen(urllib.request.Request(upload["uploadUrl"], content, upload["uploadHeaders"], method="PUT")):
            pass

        def wait_for(state, attempts):
            # Allow for dispatch overhead in addition to each 10s retry delay.
            started = time.monotonic()
            deadline = started + 25 + 15 * (attempts - 1)
            timeline = []
            while time.monotonic() < deadline:
                job = request("GET", path+"/processing-status", token=token)["data"]
                if not timeline or timeline[-1][1] != job:
                    timeline.append((round(time.monotonic()-started, 2), job))
                if job and job["status"] == state and job["attempts"] == attempts:
                    return job
                time.sleep(.25)
            self.fail(f"Did not observe {state} after {attempts} attempts: {timeline}")

        self.local_services.stop_worker()
        try:
            request("POST", path+"/complete", {"contentHash":hashlib.sha256(content).hexdigest()}, token, expected=202)
            queued = wait_for("queued", 1)
            self.assertEqual(queued["errorCode"], "SERVICE_UNAVAILABLE")
            self.assertIsNotNone(queued["retryAt"])
        finally:
            self.local_services.start_worker()
        completed = wait_for("complete", 2)
        self.assertEqual(completed["id"], queued["id"])
        self.assertIsNone(completed["errorCode"])
        self.assertIsNone(completed["retryAt"])
        reviews = request("GET", path+"/extractions", token=token)["data"]
        self.assertEqual(len(reviews), 1)
        self.assertIn("RECOVERY-721", reviews[0]["result"]["text"])

        from document_fixture import set_fixture_original
        set_fixture_original(upload["uploadUrl"], None)
        try:
            retry = request("POST", path+"/process", {"force":True}, token, expected=202)["data"]
            failed = wait_for("failed", 3)
            self.assertEqual(failed["id"], retry["jobId"])
            self.assertEqual(failed["errorCode"], "SERVICE_UNAVAILABLE")
            self.assertIsNone(failed["retryAt"])
        finally:
            set_fixture_original(upload["uploadUrl"], content)
        fresh = request("POST", path+"/process", {}, token, expected=202)["data"]
        self.assertNotEqual(fresh["jobId"], failed["id"])
        self.assertEqual(wait_for("complete", 1)["id"], fresh["jobId"])

    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1","requires local document fixture")
    def test_processing_diagnostics(self):
        _, token = self.account()
        _, stranger = self.account()
        broken = b"%PDF-broken fixture"
        upload = request("POST", "/documents/upload-session", {
            "fileName":"broken.pdf", "mimeType":"application/pdf", "sizeBytes":len(broken),
        }, token, expected=201)["data"]
        path = "/documents/"+upload["documentId"]
        status_path = path+"/processing-status"
        self.assertIsNone(request("GET", status_path, token=token)["data"])
        request("GET", status_path, token=stranger, expected=404)
        checksum = {"contentHash": hashlib.sha256(broken).hexdigest()}
        request("POST", path+"/complete", checksum, token, expected=503)
        with urllib.request.urlopen(urllib.request.Request(upload["uploadUrl"], broken, upload["uploadHeaders"], method="PUT")):
            pass
        request("POST", path+"/complete", checksum, token, expected=202)
        for _ in range(60):
            job = request("GET", status_path, token=token)["data"]
            if job and job["status"]=="failed":
                break
            time.sleep(.25)
        self.assertEqual((job["status"],job["errorCode"],job["attempts"],job["retryAt"]),
                         ("failed","UNREADABLE_DOCUMENT",1,None))
        self.assertEqual(request("GET", path, token=token)["data"]["status"], "failed")
        retry = request("POST", path+"/process", {}, token, expected=202)["data"]
        self.assertNotEqual(retry["jobId"],job["id"])

    def test_logout_after_access_expiration(self):
        login, _ = self.account()
        cookies = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookies))

        def post(path, token=None, payload=None, status=200, retry=True):
            headers = {"Content-Type": "application/json"}
            if token:
                headers["Authorization"] = "Bearer " + token
            for cookie in cookies:
                if cookie.name == "ll_csrf":
                    headers["X-CSRF-Token"] = cookie.value
                # The harness uses loopback HTTP. Production cookies remain Secure.
                cookie.secure = False
            req = urllib.request.Request(BASE + path, headers=headers,
                data=json.dumps(payload).encode() if payload is not None else None, method="POST")
            try:
                response = opener.open(req, timeout=10)
            except urllib.error.HTTPError as exc:
                response = exc
            if response.status == 429 and retry:
                with response:
                    delay = int(response.headers["Retry-After"])
                if 0 < delay <= 60:
                    time.sleep(delay)
                    return post(path, token, payload, status, retry=False)
            with response:
                self.assertEqual(response.status, status)
                return json.loads(response.read()) if status == 200 else None

        access = post("/auth/login", payload=login)["data"]["accessToken"]
        header, claims, _ = access.split(".")
        values = json.loads(base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4)))
        values["exp"] = int(time.time()) - 120
        encoded = base64.urlsafe_b64encode(json.dumps(values).encode()).decode().rstrip("=")
        signing_input = f"{header}.{encoded}"
        signature = hmac.digest(base64.b64decode(os.environ["JWT_SECRET"]),
                                signing_input.encode(), hashlib.sha256)
        expired = signing_input + "." + base64.urlsafe_b64encode(signature).decode().rstrip("=")
        post("/auth/logout", token=expired, status=401)
        refreshed = post("/auth/refresh")["data"]["accessToken"]
        old_cookies = list(cookies)
        post("/auth/logout", token=refreshed, status=204)
        for cookie in old_cookies:
            cookies.set_cookie(cookie)
        post("/auth/refresh", status=401)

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
        with ThreadPoolExecutor(max_workers=4) as executor:
            ids = list(executor.map(
                lambda _: request("POST", "/payments", payment, token, key, 201)["data"]["id"],
                range(4),
            ))
        self.assertEqual(len(set(ids)), 1)
        replay = request("POST", "/payments", dict(payment, amount="2000.00"), token, key, 201)["data"]
        self.assertEqual(ids[0], replay["id"])
        conflict = request("POST", "/payments", dict(payment, amount="2001"), token, key, 409)
        self.assertEqual(conflict["error"]["code"], "IDEMPOTENCY_CONFLICT")
        partial = request("GET", path, token=token)["data"]
        self.assertEqual(partial["status"], "partially_paid")
        self.assertEqual(Decimal(partial["outstandingAmount"]), 3000)
        if os.getenv("TEST_WITH_DOCUMENTS") == "1":
            conversation = request("POST", "/ai/conversations", {}, token, expected=201)["data"]["id"]
            chat = f"/ai/conversations/{conversation}/messages"
            reply = request("POST", chat, {"content":"How much is left to be paid on my electricity bill?"}, token)["data"]
            self.assertIn("INR 3000", reply["answer"])
            self.assertEqual([(c["type"], c["id"]) for c in reply["citations"]], [("obligation", obligation["id"])])
            washer = request("POST", "/assets", {"name":"Washing machine","category":"Appliance"}, token, expected=201)["data"]
            warranty = request("POST", "/assets/"+washer["id"]+"/warranties", {
                "provider":"Willow","startDate":"2026-01-31","endDate":"2028-01-31"
            }, token, expected=201)["data"]
            reply = request("POST", chat, {"content":"When does my washer warranty expire?"}, token)["data"]
            self.assertIn("2028-01-31", reply["answer"])
            self.assertEqual([(c["type"], c["id"]) for c in reply["citations"]], [("warranty", warranty["id"])])
        expected_target={"type":"obligation","id":obligation["id"],"label":"Electricity"}
        for payment_row in [partial["payments"][0],replay,request("GET","/payments/"+ids[0],token=token)["data"],
                            request("GET","/payments?obligationId="+obligation["id"],token=token)["data"][0]]:
            self.assertEqual(payment_row["target"],expected_target)
        request("POST", "/payments", dict(payment, amount="3001"), token, str(uuid.uuid4()), 409)
        request("POST", "/payments", dict(payment, amount="3000"), token, str(uuid.uuid4()), 201)
        self.stop()
        self.start()
        token = request("POST", "/auth/login", login, retry_fixture_auth=True)["data"]["accessToken"]
        persisted_replay = request("POST", "/payments", payment, token, key, 201)["data"]
        self.assertEqual(ids[0], persisted_replay["id"])
        paid = request("GET", path, token=token)["data"]
        self.assertEqual(paid["status"], "paid")
        self.assertEqual(Decimal(paid["outstandingAmount"]), 0)
        self.assertEqual(len(paid["payments"]), 2)
        self.assertEqual(request("GET", "/bills/"+bill["id"], token=token)["data"]["provider"], "Electricity")
        _, stranger = self.account()
        request("GET", path, token=stranger, expected=404)
        request("POST", "/payments", payment, stranger, str(uuid.uuid4()), 404)

    def test_dashboard_outstanding_balances(self):
        _, token = self.account()
        bill_ids = {}
        for name, amount, currency, date in [
            ("Overdue", "5000.0001", "INR", "2026-11-27"),
            ("Upcoming", "50.25", "USD", "2026-12-01"),
            ("Beyond horizon", "9.75", "USD", "2027-03-01"),
            ("Cancelled", "900", "USD", "2026-12-01"),
            ("Settled", "100", "USD", "2026-12-01"),
        ]:
            bill_ids[name] = request("POST", "/bills", {
                "provider": name, "amount": amount, "currency": currency, "nextDueDate": date
            }, token, expected=201)["data"]["id"]
        for _ in range(60):
            items = request("GET", "/obligations", token=token)["data"]
            if len(items) == len(bill_ids):
                break
            time.sleep(.25)
        self.assertEqual(len(items), len(bill_ids))
        obligations = {item["sourceId"]: item["id"] for item in items}
        request("POST", f"/obligations/{obligations[bill_ids['Cancelled']]}/cancel", {}, token)
        for name, amount, currency in [("Overdue", "2000", "INR"), ("Overdue", "500", "INR"),
                                        ("Settled", "100", "USD")]:
            request("POST", "/payments", {
                "obligationId": obligations[bill_ids[name]], "paymentDate": "2026-11-28",
                "amount": amount, "currency": currency
            }, token, str(uuid.uuid4()), expected=201)
        path = "/dashboard/upcoming-obligations?asOf=2026-11-28"
        result = request("GET", path, token=token)["data"]
        balances = {row["currency"]: row for row in result["outstandingByCurrency"]}
        self.assertEqual(set(balances), {"USD", "INR"})
        for currency, amount, count, overdue, overdue_count, upcoming in [
            ("INR", "2500.0001", 1, "2500.0001", 1, 0),
            ("USD", "60", 2, "0", 0, 1),
        ]:
            row = balances[currency]
            self.assertEqual(Decimal(row["outstandingAmount"]), Decimal(amount))
            self.assertEqual(Decimal(row["overdueAmount"]), Decimal(overdue))
            self.assertEqual((row["obligationCount"], row["overdueCount"], row["upcomingCount"]),
                             (count, overdue_count, upcoming))
        self.assertEqual({item["sourceId"] for item in result["items"]},
                         {bill_ids["Overdue"], bill_ids["Upcoming"]})
        _, stranger = self.account()
        self.assertEqual(request("GET", path, token=stranger)["data"]["outstandingByCurrency"], [])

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
        expense_day = request("GET","/dashboard/summary?from=2026-11-15&to=2026-11-15",token=token)["data"]
        expense_totals = {r["currency"]:r for r in expense_day["totals"]}
        self.assertEqual(Decimal(expense_totals["INR"]["completedExpenseAmount"]),400)
        self.assertEqual(Decimal(expense_totals["USD"]["completedExpenseAmount"]),400)
        self.assertEqual(Decimal(expense_totals["INR"]["paymentAmount"]),0)
        period = "?from=2026-11-01&to=2026-11-30"
        def report(name, query=""):
            return request("GET", "/analytics/" + name + period + query, token=token)["data"]

        expenses = report("expenses", "&categoryId=" + category)
        self.assertEqual([(r["currency"],Decimal(r["amount"]),r["count"]) for r in expenses["totals"]],
                         [("INR",400,1),("USD",400,1)])
        self.assertEqual([r["categoryId"] for r in expenses["series"]], [category,category])
        self.assertEqual(report("expenses","&currency=EUR")["series"], [])
        breakdown = report("category-breakdown","&currency=INR")["items"]
        self.assertEqual(len(breakdown), 1)
        self.assertEqual(breakdown[0]["categoryId"], category)
        self.assertTrue(breakdown[0]["categoryName"])
        request("POST", "/income", {"currency":"INR","amount":"750","incomeDate":"2026-11-30","source":"Fixture"}, token, expected=201)
        income = report("income")
        self.assertEqual(Decimal(income["totals"][0]["amount"]),750)
        self.assertEqual(income["series"][0]["date"], "2026-11-30")
        trends = report("monthly-trends")["items"]
        self.assertEqual([(r["month"],r["currency"],Decimal(r["expenseAmount"]),Decimal(r["incomeAmount"]),
                           Decimal(r["paymentAmount"])) for r in trends],
                         [("2026-11","INR",400,750,200),("2026-11","USD",400,0,0)])
        self.assertEqual(len(report("monthly-trends","&metrics=income,payments")["items"]),1)
        request("GET","/analytics/monthly-trends"+period+"&metrics=bogus",token=token,expected=422)
        payment_day = request("GET","/dashboard/summary?from=2026-11-16&to=2026-11-16",token=token)["data"]
        payment_totals = {r["currency"]:r for r in payment_day["totals"]}
        self.assertEqual(Decimal(payment_totals["INR"]["completedExpenseAmount"]),0)
        self.assertEqual(Decimal(payment_totals["INR"]["paymentAmount"]),200)
        _, stranger = self.account()
        self.assertEqual(request("GET","/dashboard/summary?from=2026-11-01&to=2026-11-30",token=stranger)["data"]["totals"],[])
        for name, key in [("expenses","series"),("income","totals"),("category-breakdown","items"),("monthly-trends","items")]:
            self.assertEqual(request("GET","/analytics/"+name+period,token=stranger)["data"][key],[])


    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1","requires local document fixture")
    def test_c_review_and_authorized_evidence(self):
        from document_fixture import pdf
        import hashlib
        _, token=self.account()
        _, other=self.account()
        content=pdf("Delivery information\n" * 320 + "Warranty reference: LL-4815")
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
        self.assertIsNone(ex["confidence"])
        self.assertEqual(ex["result"]["fields"]["Warranty reference"],"LL-4815")
        path=f"/documents/{doc}/extractions/{ex['id']}/confirm"
        request("POST",path,{},other,expected=404)
        self.assertEqual(request("POST",path,{},token)["data"]["status"],"confirmed")
        conv=request("POST","/ai/conversations",{},token,expected=201)["data"]["id"]
        chat=f"/ai/conversations/{conv}/messages"
        answer=request("POST",chat,{"content":"What is my blender warranty reference?"},token)["data"]
        self.assertIn("LL-4815",answer["answer"])
        citation = answer["citations"][0]
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
        request("PATCH","/users/me/preferences",{"timezone":"Asia/Kolkata"},token)
        query = "/documents?fileName=BLENDER&from="+str(today)+"&to="+str(today)
        matches = request("GET", query, token=token)["data"]
        self.assertEqual([item["id"] for item in matches], [doc])
        self.assertEqual(request("GET", query, token=other)["data"], [])
        self.assertEqual(citation["id"], doc)
        self.assertEqual(citation["extractionId"], ex["id"])
        self.assertGreater(citation["startOffset"], 4000)
        start = citation["startOffset"]
        self.assertEqual(citation["excerpt"], ex["result"]["text"][start:start+640])
        history = request("GET", chat, token=token)["data"]
        self.assertEqual(next(m for m in history if m["id"] == answer["id"])["citations"], [citation])
        self.assertFalse(request("POST",chat,{"content":"What is my pension forecast?"},token)["data"]["citations"])
        request("GET",f"/documents/{doc}/download",token=other,expected=404)
        other_conv=request("POST","/ai/conversations",{},other,expected=201)["data"]["id"]
        self.assertFalse(request("POST",f"/ai/conversations/{other_conv}/messages",{"content":"What is my blender warranty reference?"},other)["data"]["citations"])

        for keyword, action, corrected in [("Zircon", "confirm", "ZX-7621"), ("Jasper", "reject", None)]:
            content=pdf(f"{keyword} serial reference: ORIGINAL-930")
            upload=request("POST","/documents/upload-session",{"fileName":f"{keyword}.pdf","mimeType":"application/pdf","sizeBytes":len(content)},token,expected=201)["data"]
            document=upload["documentId"]
            with urllib.request.urlopen(urllib.request.Request(upload["uploadUrl"],content,upload["uploadHeaders"],method="PUT")) as response:
                self.assertEqual(response.status,200)
            request("POST",f"/documents/{document}/complete",{"contentHash":hashlib.sha256(content).hexdigest()},token,expected=202)
            for _ in range(100):
                reviews=request("GET",f"/documents/{document}/extractions",token=token)["data"]
                if reviews:
                    break
                time.sleep(.2)
            self.assertTrue(reviews)
            review_path=f"/documents/{document}/extractions/{reviews[0]['id']}/{action}"
            body={"corrections":{"text":f"{keyword} serial reference: {corrected}"}} if corrected else {"reason":"Incorrect evidence"}
            request("POST",review_path,body,other,expected=404)
            reviewed=request("POST",review_path,body,token)["data"]
            self.assertEqual(reviewed["status"],"confirmed" if corrected else "rejected")
            evidence=request("POST",chat,{"content":keyword},token)["data"]
            self.assertEqual(document in {citation["id"] for citation in evidence["citations"]},bool(corrected))
            if corrected:
                self.assertIn(corrected,evidence["answer"])
                self.assertNotIn("ORIGINAL-930",evidence["answer"])
                self.assertIn(corrected,evidence["citations"][0]["excerpt"])
                request("POST",f"/documents/{document}/archive",{},token)
                self.assertFalse(request("POST",chat,{"content":keyword},token)["data"]["citations"])
                history = request("GET", chat, token=token)["data"]
                old = next(m for m in history if m["id"] == evidence["id"])
                self.assertEqual(old["citations"], evidence["citations"])
        messages=request("GET",chat,token=token)["data"]
        summary=request("GET","/ai/conversations/"+conv,token=token)["data"]["messageSummary"]
        self.assertEqual(summary["messageCount"],len(messages))
        self.assertIsNotNone(summary["lastMessageAt"])
        request("GET","/ai/conversations/"+conv,token=other,expected=404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
