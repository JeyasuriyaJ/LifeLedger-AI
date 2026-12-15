"""Rehearse recovery with disposable PostgreSQL, S3 and an isolated GnuPG keyring."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
import uuid
from unittest.mock import patch

from acceptance import ApiFixture, LedgerWorkflows, ROOT, request
from document_fixture import pdf


@unittest.skipUnless(os.getenv("TEST_WITH_DOCUMENTS") == "1", "requires the isolated document fixture")
class RecoveryDrill(ApiFixture):
    account = LedgerWorkflows.account

    def test_restore_ledger_and_originals(self):
        login, token = self.account()
        _, other = self.account()
        bill = request("POST", "/bills", {"provider":"Fixture Water","amount":"50",
                       "currency":"INR","nextDueDate":"2026-12-25"}, token, expected=201)["data"]
        for _ in range(60):
            dues = request("GET", "/obligations", token=token)["data"]
            if dues:
                break
            time.sleep(.25)
        due = dues[0]["id"]
        request("POST", "/payments", {"obligationId":due, "amount":"20", "currency":"INR",
                "paymentDate":"2026-12-01"}, token, str(uuid.uuid4()), 201)
        original = pdf("Water invoice reference: WTR-48")
        upload = request("POST", "/documents/upload-session", {"fileName":"water.pdf",
                         "mimeType":"application/pdf","sizeBytes":len(original)}, token, expected=201)["data"]
        document = upload["documentId"]
        with urllib.request.urlopen(urllib.request.Request(upload["uploadUrl"], original, upload["uploadHeaders"], method="PUT")):
            pass
        request("POST", f"/documents/{document}/complete", {"contentHash":hashlib.sha256(original).hexdigest()}, token, expected=202)
        for _ in range(80):
            reviews = request("GET", f"/documents/{document}/extractions", token=token)["data"]
            if reviews:
                break
            time.sleep(.25)
        request("POST", f"/documents/{document}/extractions/{reviews[0]['id']}/confirm", {}, token)
        request("PATCH", f"/bills/{bill['id']}", {"documentIds":[document]}, token)
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            keyring = directory / "keyring"
            keyring.mkdir(mode=0o700)
            home = str(keyring)
            executable = Path(shutil.which("gpg") or "gpg")
            cygpath = executable.with_name("cygpath.exe")
            if os.name == "nt" and cygpath.is_file():
                home = subprocess.check_output([str(cygpath), "-u", home], text=True).strip()
            env = dict(os.environ, GNUPGHOME=home)
            gpg = ["gpg", "--batch", "--pinentry-mode", "loopback", "--passphrase", ""]
            subprocess.run([*gpg, "--quick-generate-key", "Recovery drill <recovery@example.test>",
                            "rsa2048", "encr", "1d"], env=env, check=True)
            keys = subprocess.check_output(["gpg", "--with-colons", "--list-keys"], env=env, text=True)
            fingerprint = next(line.split(":")[9] for line in keys.splitlines() if line.startswith("fpr:"))
            cli = [sys.executable, str(ROOT / "scripts/ledger_backup.py")]
            archive = directory / "recovery.gpg"
            save = [*cli, "backup", str(archive), "--recipient", fingerprint, "--bucket", os.environ["S3_BUCKET"],
                    "--database", os.environ["PGDATABASE"]]
            try:
                subprocess.run(save, env=env, check=True, timeout=90)
                saved_hash = hashlib.sha256(archive.read_bytes()).digest()
                duplicate = subprocess.run(save, env=env, capture_output=True)
                self.assertNotEqual(duplicate.returncode, 0)
                self.assertEqual(hashlib.sha256(archive.read_bytes()).digest(), saved_hash)
                incomplete = directory / "incomplete.gpg"
                missing_objects = [str(incomplete) if arg == str(archive) else arg for arg in save]
                missing_objects[missing_objects.index("--bucket")+1] = "missing-fixture-originals"
                failure = subprocess.run(missing_objects, env=env, capture_output=True, timeout=90)
                self.assertNotEqual(failure.returncode, 0)
                self.assertFalse(incomplete.exists())
                damaged = directory / "truncated.gpg"
                damaged.write_bytes(archive.read_bytes()[:64])
                rejected = subprocess.run([*cli, "restore", str(damaged), "--scratch", temp],
                                          env=env, capture_output=True, timeout=90)
                self.assertNotEqual(rejected.returncode, 0)
                self.assertNotIn(b"Restoring to database", rejected.stdout)
                # Only the synthetic source changes after backup.
                request("PATCH", f"/bills/{bill['id']}", {"provider":"Later change"}, token)
                restored = subprocess.check_output([*cli, "restore", str(archive), "--scratch", temp],
                                                   env=env, timeout=90, text=True)
                destination = json.loads(restored.splitlines()[-1])
            finally:
                subprocess.run(["gpgconf","--kill","gpg-agent"], env=env, check=False)
        self.assertEqual(destination["originals"], 1)
        self.assertNotEqual(destination["database"], os.environ["PGDATABASE"])
        self.assertNotEqual(destination["bucket"], os.environ["S3_BUCKET"])
        self.stop()
        connection = os.environ["TEST_DATABASE_URL"].rsplit("/",1)[0] + "/" + destination["database"]
        with patch.dict(os.environ, TEST_DATABASE_URL=connection, S3_BUCKET=destination["bucket"]):
            self.start()
            try:
                owner_token = request("POST", "/auth/login", login)["data"]["accessToken"]
                recovered = request("GET", f"/bills/{bill['id']}", token=owner_token)["data"]
                self.assertEqual(recovered["provider"], "Fixture Water")
                self.assertEqual(recovered["documentIds"], [document])
                restored_due = request("GET", f"/obligations/{due}", token=owner_token)["data"]
                from decimal import Decimal
                self.assertEqual(Decimal(restored_due["outstandingAmount"]), Decimal("30"))
                self.assertEqual(len(restored_due["payments"]), 1)
                path = f"/documents/{document}/download"
                request("GET", path, token=other, expected=404)
                download = request("GET", path, token=owner_token)["data"]["downloadUrl"]
                with urllib.request.urlopen(download) as response:
                    self.assertEqual(response.read(), original)
                chat = request("POST", "/ai/conversations", {}, owner_token, expected=201)["data"]["id"]
                answer = request("POST", f"/ai/conversations/{chat}/messages",
                                 {"content":"What is the water invoice reference?"}, owner_token)["data"]
                self.assertIn("WTR-48", answer["answer"])
                self.assertIn(document, [item["id"] for item in answer["citations"]])
            finally:
                self.stop()


if __name__ == "__main__":
    unittest.main(verbosity=2)
