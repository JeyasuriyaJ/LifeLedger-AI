"""Defensive checks against a disposable API using synthetic accounts and normal client requests."""
import http.cookies
import json
import os
import time
import urllib.error
import urllib.request
import unittest
from unittest.mock import patch
from acceptance import ApiFixture, BASE, LedgerWorkflows, request


class SecurityControls(ApiFixture):
    account = LedgerWorkflows.account

    @classmethod
    def setUpClass(cls):
        settings=patch.dict(os.environ, {"RATE_LIMIT_WRITES_PER_MINUTE":"8","RATE_LIMIT_DOCUMENTS_PER_MINUTE":"1",
                                        "RATE_LIMIT_QUESTIONS_PER_MINUTE":"1"})
        settings.start()
        cls.addClassCleanup(settings.stop)
        super().setUpClass()

    def call(self, method, path, expected, payload=None, headers=None):
        req = urllib.request.Request(BASE+path,method=method,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Content-Type":"application/json", **(headers or {})})
        try:
            response = urllib.request.urlopen(req,timeout=10)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            self.assertEqual(response.status,expected,f"{method} {path}")
            return response.headers, response.read()

    def test_rotating_session_and_private_logs(self):
        login, _ = self.account()
        headers, body = self.call("POST","/auth/login",200,login)
        token = json.loads(body)["data"]["accessToken"]
        cookies = http.cookies.SimpleCookie()
        for value in headers.get_all("Set-Cookie"):
            cookies.load(value)
        refresh = cookies["ll_refresh"]
        self.assertTrue(refresh["httponly"] and refresh["secure"])
        self.assertEqual(refresh["samesite"].lower(),"strict")
        cookie_header={"Cookie":"ll_refresh="+refresh.value}
        self.call("POST","/auth/refresh",403,headers=cookie_header)
        protected={**cookie_header,"X-CSRF-Token":cookies["ll_csrf"].value}
        rotated, data=self.call("POST","/auth/refresh",200,headers=protected)
        fresh=json.loads(data)["data"]["accessToken"]
        self.call("GET","/users/me",401,headers={"Authorization":"Bearer "+token})
        self.call("GET","/users/me",200,headers={"Authorization":"Bearer "+fresh})
        self.call("POST","/auth/refresh",401,headers=protected)
        self.assertTrue(rotated.get_all("Set-Cookie"))
        incorrect = "fixture-incorrect-"+str(time.time_ns())
        _, failed_login=self.call("POST","/auth/login",401,dict(login,password=incorrect))
        bad_amount="fixture-amount-"+str(time.time_ns())
        _, failed_entry=self.call("POST","/income",422,{"amount":bad_amount,"incomeDate":"2026-12-01",
            "source":"Fixture","currency":"INR"},{"Authorization":"Bearer "+fresh})
        self.assertNotIn(incorrect.encode(),failed_login)
        self.assertNotIn(bad_amount.encode(),failed_entry)
        private="fixture-private-"+str(time.time_ns())
        auth={"Authorization":"Bearer "+fresh}
        _,unknown=self.call("POST","/income",400,{private:private},auth)
        _,invalid_date=self.call("POST","/income",422,{"source":private,"currency":"INR",
            "incomeDate":private,"amount":"10"},auth)
        _,invalid_filter=self.call("GET","/income?sort="+private+",desc",400,headers=auth)
        for response in [unknown,invalid_date,invalid_filter]:
            self.assertNotIn(private.encode(),response)
            self.assertTrue(json.loads(response)["error"]["requestId"])
        # Stop the disposable writer before inspecting its complete log.
        self.stop()
        try:
            self.log.seek(0)
            captured=self.log.read()
            for secret in [login["password"],token,fresh,refresh.value,cookies["ll_csrf"].value,incorrect,bad_amount,private]:
                self.assertFalse(secret.encode() in captured,"A synthetic credential appeared in the API log")
        finally:
            self.start()

    def test_write_limits_and_owner_isolation(self):
        _, token = self.account()
        _, other = self.account()
        # Keep the short request burst within a single fixed minute on busy CI runners.
        remaining=60-time.time()%60
        if remaining<10:
            time.sleep(remaining+.05)
        auth={"Authorization":"Bearer "+token}
        for index in range(8):
            self.call("PATCH","/users/me",200,{"displayName":f"Fixture {index}"},auth)
        headers, body = self.call("PATCH","/users/me",429,{"displayName":"Limited"},auth)
        self.assertTrue(1<=int(headers["Retry-After"])<=60)
        self.assertEqual(json.loads(body)["error"]["code"],"RATE_LIMITED")
        self.assertEqual(request("GET","/users/me",token=token)["data"]["displayName"],"Fixture 7")
        request("PATCH","/users/me",{"displayName":"Independent"},other)

    @unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS")=="1","requires local document fixture")
    def test_specialized_limits(self):
        _, token = self.account()
        remaining=60-time.time()%60
        if remaining<10:
            time.sleep(remaining+.05)
        upload={"fileName":"fixture.pdf","sizeBytes":64,"mimeType":"application/pdf"}
        request("POST","/documents/upload-session",upload,token,expected=201)
        request("POST","/documents/upload-session",upload,token,expected=429)
        conversation=request("POST","/ai/conversations",{},token,expected=201)["data"]["id"]
        path="/ai/conversations/"+conversation+"/messages"
        request("POST",path,{"content":"Fixture question"},token)
        request("POST",path,{"content":"Fixture question"},token,expected=429)
        self.assertEqual(len(request("GET",path,token=token)["data"]),2)
