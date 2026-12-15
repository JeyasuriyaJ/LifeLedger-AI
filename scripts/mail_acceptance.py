"""Opt-in SMTP acceptance checks. The sink listens only on loopback."""
import json
import os
import queue
import re
import time
from datetime import datetime, timedelta, timezone
import unittest
from collections import Counter
from email import policy
from email.parser import BytesParser
from unittest.mock import patch

import acceptance
from acceptance import request


@unittest.skipUnless(os.environ.get("TEST_WITH_MAIL") == "1", "requires local mail fixture")
class MailWorkflows(acceptance.ApiFixture):
    account = acceptance.LedgerWorkflows.account

    @classmethod
    def setUpClass(cls):
        from aiosmtpd.controller import Controller

        cls.messages = queue.Queue()
        cls.replies = {}
        cls.attempts = Counter()

        class Mailbox:
            async def handle_DATA(self, server, session, envelope):
                recipient = envelope.rcpt_tos[0]
                cls.attempts[recipient] += 1
                planned = cls.replies.get(recipient)
                if planned:
                    return planned.pop(0)
                cls.messages.put((tuple(envelope.rcpt_tos), envelope.content))
                return "250 accepted by local test catcher"

        sink = Controller(Mailbox(), hostname="127.0.0.1", port=18189)
        sink.start()
        cls.addClassCleanup(sink.stop)
        settings = {
            "SMTP_HOST": "127.0.0.1", "SMTP_PORT": "18189",
            "SMTP_FROM": "lifeledger@example.test", "SMTP_AUTH": "false", "SMTP_USER": "", "SMTP_PASSWORD": "",
            "REMINDER_EMAIL_RETRY_SECONDS": "1", "REMINDER_DELIVERY_INTERVAL_MS": "300",
            "PUBLIC_ORIGIN": "http://127.0.0.1:18187",
            "SPRING_APPLICATION_JSON": json.dumps({
                "spring": {"mail": {"properties": {
                    "mail.smtp.starttls.enable": "false",
                    "mail.smtp.starttls.required": "false",
                }}},
            }),
        }
        environment = patch.dict(os.environ, settings)
        environment.start()
        cls.addClassCleanup(environment.stop)
        super().setUpClass()

    def test_password_reset_email(self):
        login, old_session = self.account()
        missing = request("POST", "/auth/forgot-password",
                          {"email": "unknown@example.test"}, expected=202)
        actual = request("POST", "/auth/forgot-password",
                         {"email": login["email"]}, expected=202)
        self.assertEqual(actual, missing)
        recipients, raw = self.messages.get(timeout=5)
        self.assertEqual(recipients, (login["email"],))
        self.assertTrue(self.messages.empty())
        message = BytesParser(policy=policy.default).parsebytes(raw)
        self.assertEqual(message["Subject"], "Reset your LifeLedger password")
        match = re.search(r"http://127\.0\.0\.1:18187/#reset=([\w-]+)", message.get_body().get_content())
        if not match:
            self.fail("The captured email lacked a reset link for the configured origin.")
        payload = {"token": match.group(1), "newPassword": login["password"] + "-new"}
        request("POST", "/auth/reset-password", payload, expected=204)
        request("POST", "/auth/reset-password", payload, expected=422)
        request("GET", "/users/me", token=old_session, expected=401)
        request("POST", "/auth/login", login, expected=401)
        new_session = request("POST", "/auth/login", {
            "email": login["email"], "password": payload["newPassword"],
        })["data"]["accessToken"]
        self.assertEqual(request("GET", "/users/me", token=new_session)["data"]["email"], login["email"])



    def test_reminder_email_honors_preferences(self):
        login, token = self.account()
        _, other = self.account()
        request("PATCH", "/notification-preferences", {
            "channels": {"email": True},
            "byReminderType": {"maintenance": {"email": True}},
        }, token=token)
        now = datetime.now(timezone.utc)
        scheduled_at = (now + timedelta(seconds=2)).isoformat()
        maintenance = request("POST", "/maintenance", {
            "maintenanceDate": now.date().isoformat(), "status": "scheduled",
        }, token=token, expected=201)["data"]
        bill = request("POST", "/bills", {
            "provider": "Mail fixture", "amount": "50", "currency": "INR",
            "nextDueDate": now.date().isoformat(),
        }, token=token, expected=201)["data"]
        scheduled = {}
        for kind, source in [("maintenance", maintenance), ("bill", bill)]:
            scheduled[kind] = request("POST", "/reminders", {
                "sourceType": kind, "sourceId": source["id"],
                "scheduledAt": scheduled_at, "channel": "email",
            }, token=token, expected=201)["data"]["id"]
        recipients, raw = self.messages.get(timeout=23)
        self.assertEqual(recipients, (login["email"],))
        message = BytesParser(policy=policy.default).parsebytes(raw)
        self.assertEqual(message["Subject"], "LifeLedger reminder")
        self.assertIn("maintenance reminder", message.get_body().get_content())
        for _ in range(20):
            rows = request("GET", "/reminders", token=token)["data"]
            status = {row["id"]: row["status"] for row in rows}
            if status.get(scheduled["maintenance"]) == "delivered" and status.get(scheduled["bill"]) == "cancelled":
                break
            time.sleep(.25)
        self.assertEqual(status[scheduled["maintenance"]], "delivered")
        self.assertEqual(status[scheduled["bill"]], "cancelled")
        self.assertTrue(self.messages.empty())
        items = request("GET", "/notifications?channel=email", token=token)["data"]
        self.assertEqual([(row["reminderId"], row["status"]) for row in items],
                         [(scheduled["maintenance"], "delivered")])
        self.assertEqual(request("GET", "/notifications?channel=email", token=other)["data"], [])


    def test_reminder_email_retries_only_explicit_temporary_rejection(self):
        now = datetime.now(timezone.utc)
        for replies, expected_count, final in [
            (["451 try later"], 2, "delivered"),
            (["451 try later"] * 3, 3, "failed"),
            (["550 rejected"], 1, "failed"),
        ]:
            with self.subTest(replies=replies):
                login, token = self.account()
                recipient = login["email"]
                self.replies[recipient] = list(replies)
                request("PATCH", "/notification-preferences", {
                    "channels": {"email": True},
                    "byReminderType": {"maintenance": {"email": True}},
                }, token=token)
                maintenance = request("POST", "/maintenance", {
                    "maintenanceDate": now.date().isoformat(), "status": "scheduled",
                }, token=token, expected=201)["data"]
                reminder = request("POST", "/reminders", {
                    "sourceType": "maintenance", "sourceId": maintenance["id"],
                    "scheduledAt": now.isoformat(), "channel": "email",
                }, token=token, expected=201)["data"]
                if final == "delivered":
                    recipients, _ = self.messages.get(timeout=10)
                    self.assertEqual(recipients, (recipient,))
                for _ in range(65):
                    rows = request("GET", "/notifications?channel=email", token=token)["data"]
                    if rows:
                        break
                    time.sleep(.15)
                self.assertEqual([(row["reminderId"], row["status"]) for row in rows],
                                 [(reminder["id"], final)])
                self.assertEqual(self.attempts[recipient], expected_count)
                self.assertTrue(self.messages.empty())


if __name__ == "__main__":
    unittest.main(verbosity=2)

