"""Upgrade a fresh V7 fixture with historical extracts and citations to the current schema."""
import os
import subprocess
import unittest
import uuid
from unittest.mock import patch
from urllib.parse import urlsplit
from acceptance import ApiFixture, LedgerWorkflows, request


class HistoricalDocuments(ApiFixture):
    account = LedgerWorkflows.account

    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, {"SPRING_FLYWAY_TARGET":"7"}):
            super().setUpClass()

    def sql(self, statement, **bindings):
        url = urlsplit(os.environ["TEST_DATABASE_URL"].removeprefix("jdbc:"))
        args = [os.getenv("TEST_PSQL","psql"), "-XqAt", "-v", "ON_ERROR_STOP=1",
                "-h", url.hostname, "-p", str(url.port), "-U", os.environ["DATABASE_USER"], "-d", url.path[1:]]
        for name,value in bindings.items():
            args.extend(["-v",f"{name}={value}"])
        return subprocess.check_output(args,input=statement,text=True,
            env=dict(os.environ,PGPASSWORD=os.environ["DATABASE_PASSWORD"])).strip()

    def test_legacy_review_backfill(self):
        _, token = self.account()
        user = request("GET","/users/me",token=token)["data"]["id"]
        conv = request("POST","/ai/conversations",{},token,expected=201)["data"]["id"]
        ids = {key:str(uuid.uuid4()) for key in ["doc","review","rejected","message","job"]}
        self.assertEqual(self.sql("select max(installed_rank) from flyway_schema_history;"), "7")
        self.sql("""
            insert into documents(id,owner_user_id,object_key,file_name,mime_type,size_bytes,status)
                values(:'doc',:'owner',:'doc','legacy.pdf','application/pdf',256,'processed');
            insert into document_extractions(id,owner_user_id,document_id,provider,status,result,corrections,confirmed_at)
                values(:'review',:'owner',:'doc','fixture','confirmed','{"text":"obsolete value"}',
                jsonb_build_object('text',repeat('Delivery ',800)||'Reference ZX-196'),now());
            insert into document_extractions(id,owner_user_id,document_id,provider,status,result)
                values(:'rejected',:'owner',:'doc','fixture','rejected','{"text":"rejected evidence"}');
            insert into extraction_jobs(id,owner_user_id,document_id,status,attempts)
                values(:'job',:'owner',:'doc','complete',0);
            insert into ai_messages(id,owner_user_id,conversation_id,role,content)
                values(:'message',:'owner',:'conv','assistant','Legacy answer');
            insert into ai_message_sources(message_id,owner_user_id,source_type,source_id,label)
                values(:'message',:'owner','document',:'doc','legacy.pdf');
        """,owner=user,conv=conv,**ids)
        self.stop()
        self.start()
        job = request("GET","/documents/"+ids["doc"]+"/processing-status",token=token)["data"]
        self.assertEqual((job["id"],job["attempts"]), (ids["job"],1))
        previous = request("GET","/ai/conversations/"+conv+"/messages",token=token)["data"][0]
        self.assertEqual(previous["content"], "Legacy answer")
        self.assertEqual(previous["citations"][0]["id"], ids["doc"])
        self.assertIsNone(previous["citations"][0]["excerpt"])
        self.assertEqual(self.sql("""
            select exists(select from document_passages where extraction_id=:'review'
                and owner_user_id=:'owner' and start_offset>4000 and excerpt like '%ZX-196%');
            select count(*) from document_passages where extraction_id=:'rejected' or excerpt like '%obsolete%';
        """,owner=user,**ids).splitlines(), ["t","0"])
