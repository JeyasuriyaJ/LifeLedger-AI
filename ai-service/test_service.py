import io
import json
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

    @patch.dict(os.environ, {"AI_PROVIDER":"ollama","AI_MODEL":"test-model"})
    @patch("service.urllib.request.urlopen")
    def test_local_model_only_selects_supplied_evidence(self, send):
        self.payload["sources"].append(dict(self.payload["sources"][0], id="two", text="Balance INR 500"))
        for index in (1, -1, 9, True):
            send.return_value = io.BytesIO(json.dumps({"response":json.dumps({"index":index})}).encode())
            result=self.client.post("/internal/answer",json=self.payload,headers=self.headers).json()
            if type(index) is int and index==1:
                self.assertEqual(result["citations"][0]["id"],"two")
                self.assertEqual(result["citations"][1]["id"],"one")
                self.assertIn("Several records match",result["answer"])
                self.assertIn("INR 500",result["answer"])
            else:
                self.assertFalse(result["citations"])
        payload=json.loads(send.call_args.args[0].data)
        self.assertEqual(payload["format"]["properties"]["index"]["enum"],[-1,0,1])
        self.assertNotIn("owner",json.loads(payload["prompt"]))
        send.reset_mock()
        self.payload["question"]="What is my pension forecast?"
        self.client.post("/internal/answer",json=self.payload,headers=self.headers)
        send.assert_not_called()

    def test_everyday_balance_and_appliance_questions(self):
        sources=self.payload["sources"]+[
            dict(type="document",id="washer",label="Willow washing machine",text="Warranty ref W-12"),
            dict(type="document",id="tv",label="Television",text="Warranty ref T-91"),
            dict(type="document",id="fridge",label="Fridge",text="Warranty ref F-1")]
        for question,expected in [
            ("How much do I still owe for my electricity bill?",["one"]),
            ("How much is left to pay for electricity?",["one"]),
            ("What is my remaining balance for electricity?",["one"]),
            ("How much do I owe for water?",[]),
            ("How much did I pay for electricity?",[]),
            ("Willow washer warranty W-12",["washer"]),("Willow washer W-13",[]),
            ("TV warranty",["tv"]),("Refrigerator warranty",["fridge"]),
            ("Orchid washing machine warranty",[])]:
            with self.subTest(question=question):
                result=self.client.post("/internal/answer",headers=self.headers,
                    json=dict(self.payload,question=question,sources=sources)).json()
                self.assertEqual([item["id"] for item in result["citations"]],expected)
                for source in sources:
                    self.assertEqual(source["text"] in result["answer"],source["id"] in expected)

    @patch.dict(os.environ,{"EMBEDDING_MODEL":"fixture"})
    @patch("service.urllib.request.urlopen")
    def test_related_only_uses_candidate_records_and_preserves_numeric_identifiers(self,send):
        sources=[dict(type="document",id=str(i),label="Receipt "+str(i),text="Appliance warranty")
                 for i in range(25)]
        def search(question):
            return self.client.post("/internal/answer",headers=self.headers,
                 json=dict(self.payload,question="Find related: "+question,sources=sources))
        def vectors(values):
            send.return_value=io.BytesIO(json.dumps({"embeddings":values}).encode())
        vectors([[1,0],[0,1],[3,0],[1,.1],[1,.2],[1,.3]]+[[0,1]]*15)
        result=search("coverage").json()
        self.assertEqual([s["id"] for s in result["citations"]],["1","2","3"])
        self.assertIn("Possible matches",result["answer"])
        body=json.loads(send.call_args.args[0].data)
        self.assertEqual(len(body["input"]),21)
        self.assertNotIn("owner",body)
        send.reset_mock()
        self.assertEqual(search("Receipt 99").json()["citations"],[])
        send.assert_not_called()
        vectors([[1,0],[0,1]])
        self.assertFalse(search("Receipt 12").json()["citations"])
        for invalid in [[],[[1,0],[1]],[[0,0],[0,1]],[[1,0],[True,0]]]:
            vectors(invalid)
            self.assertEqual(search("Receipt 12").status_code,503)
        send.side_effect=TimeoutError("Private fixture detail")
        failed=search("Receipt 12")
        self.assertEqual(failed.status_code,503)
        self.assertNotIn("Private fixture detail",failed.text)

    def test_private_and_grounded(self):
        self.assertEqual(self.client.post("/internal/answer",json=self.payload).status_code,401)
        result=self.client.post("/internal/answer",json=self.payload,headers=self.headers).json()
        self.assertEqual(result["citations"][0]["id"],"one")
        self.assertIn("INR 3000",result["answer"])

    def test_extraction_error_contract(self):
        headers = dict(self.headers, **{"Content-Type": "application/pdf"})
        path = "/internal/extract"
        self.assertEqual(self.client.post(path, content=b"fixture").status_code, 401)
        with patch.dict(os.environ, {"OCR_PROVIDER": "disabled"}):
            self.assertEqual(self.client.post(path, content=b"fixture", headers=headers).status_code, 503)
        with patch("service.MAX_BYTES", 3):
            self.assertEqual(self.client.post(path, content=b"four", headers=headers).status_code, 413)
        with patch.dict(os.environ, {"OCR_PROVIDER": "pdf-text"}):
            response = self.client.post(path, content=b"%PDF-unreadable", headers=headers)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"], "Could not read this document")

    def test_answer_quotes_matching_passage(self):
        self.payload["question"] = "What is the appliance service reference?"
        source = self.payload["sources"][0]
        source.update(type="document", label="Invoice", text="delivery information " * 85 + "Appliance service reference ZX-584")
        result = self.client.post("/internal/answer", json=self.payload, headers=self.headers).json()
        self.assertIn("ZX-584", result["answer"])
        self.assertEqual([c["id"] for c in result["citations"]], ["one"])

    def test_specific_reference_excludes_similar_products(self):
        sources = [
            {"type":"document","id":key,"label":label,"text":body} for key,label,body in [
                ("dryer","Dryer receipt","Warranty reference DR-873"),
                ("oven","Oven receipt","Warranty reference OV-394"),
                ("washer","Washer receipt","Warranty reference WS-201"),
            ]
        ]
        cases = [
            ("What is my washer warranty reference?", {"washer"}),
            ("What is my oven warranty reference?", {"oven"}),
            ("What is my dryer warranty reference?", {"dryer"}),
            ("Warranty reference", {"washer","oven","dryer"}),
            ("Pension forecast", set()),
            ("What is my refrigerator warranty reference?", set()),
            ("What is my washer cancellation reference?", set()),
        ]
        for question, expected in cases:
            with self.subTest(question=question):
                result = self.client.post("/internal/answer", headers=self.headers,
                    json=dict(self.payload,question=question,sources=sources)).json()
                self.assertEqual({item["id"] for item in result["citations"]}, expected)
                for source in sources:
                    self.assertEqual(source["text"] in result["answer"], source["id"] in expected)

    def test_household_deadlines_and_balances(self):
        sources = [
            dict(type="warranty", id="w", label="Washer", text="Washer warranty start 2026-01-01 end 2027-01-01"),
            dict(type="warranty", id="d", label="Dryer", text="Dryer warranty start 2026-01-01 end"),
            dict(type="document", id="t", label="TV", text="TV warranty expires 2027-09-01"),
            dict(type="obligation", id="e", label="Electricity", text="Electricity due 2026-12-25 outstanding balance INR 3000"),
            dict(type="obligation", id="g", label="Gas", text="Gas due 2026-12-24 outstanding balance INR 900"),
        ]
        for question, expected in [
            ("When does my washing machine warranty expire?", ["w"]),
            ("What is my washer warranty expiry date?", ["w"]),
            ("When does my dryer warranty expire?", []),
            ("When does my television warranty end?", ["t"]),
            ("How much is left to be paid on my electricity bill?", ["e"]),
            ("How much is yet to pay for gas?", ["g"]),
            ("How much is remaining to pay for water?", []),
        ]:
            with self.subTest(question=question):
                response=self.client.post("/internal/answer",headers=self.headers,
                    json=dict(self.payload,question=question,sources=sources)).json()
                self.assertEqual([item["id"] for item in response["citations"]],expected)

    def test_same_language_and_mixed_script_citations(self):
        sources = [
            {"type":"document","id":"ta","label":"காப்பீடு","text":"Willow காப்பீடு எண் TN-427"},
            {"type":"document","id":"hi","label":"बीमा","text":"Orchid बीमा संख्या HI-521"},
        ]
        for query,expected in [("Willow காப்பீடு",["ta"]),("Orchid बीमा संख्या",["hi"]),
                               ("Orchid காப்பீடு",[]),("नई बीमा संख्या",[])]:
            with self.subTest(query=query):
                result=self.client.post("/internal/answer",headers=self.headers,
                                        json=dict(self.payload,question=query,sources=sources)).json()
                self.assertEqual([item["id"] for item in result["citations"]],expected)

    def test_household_citation_benchmark(self):
        from household_fixture import sources, cases
        for question, expected in cases:
            with self.subTest(question=question):
                response=self.client.post("/internal/answer",headers=self.headers,
                    json=dict(self.payload,question=question,sources=sources))
                result=response.json()
                self.assertCountEqual([c["id"] for c in result["citations"]],list(expected))
                for source in sources:
                    self.assertEqual(source["text"] in result["answer"],source["id"] in expected)

    def test_unsupported_and_disabled(self):
        self.payload["question"]="What is my pension forecast?"
        self.assertFalse(self.client.post("/internal/answer",json=self.payload,headers=self.headers).json()["citations"])
        with patch.dict(os.environ, {"AI_PROVIDER":"disabled"}):
            self.assertEqual(self.client.post("/internal/answer",json=self.payload,headers=self.headers).status_code,503)

