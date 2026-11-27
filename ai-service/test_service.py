import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from service import app

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app)
        self.config=patch.dict(os.environ, {"INTERNAL_TOKEN":"a"*32,"AI_PROVIDER":"local-evidence"})
        self.config.start()
        self.addCleanup(self.config.stop)
        self.headers={"Authorization":"Bearer "+"a"*32}
        self.payload={"owner":"owner","question":"What is my electricity balance?","sources":[{"type":"obligation","id":"one","label":"Electricity","text":"Outstanding balance INR 3000"}]}

    def test_private_and_grounded(self):
        self.assertEqual(self.client.post("/internal/answer",json=self.payload).status_code,401)
        result=self.client.post("/internal/answer",json=self.payload,headers=self.headers).json()
        self.assertEqual(result["citations"][0]["id"],"one")
        self.assertIn("INR 3000",result["answer"])

    def test_unsupported_and_disabled(self):
        self.payload["question"]="What is my pension forecast?"
        self.assertFalse(self.client.post("/internal/answer",json=self.payload,headers=self.headers).json()["citations"])
        with patch.dict(os.environ, {"AI_PROVIDER":"disabled"}):
            self.assertEqual(self.client.post("/internal/answer",json=self.payload,headers=self.headers).status_code,503)

