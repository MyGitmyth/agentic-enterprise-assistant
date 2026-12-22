import unittest,tempfile,os
from pathlib import Path
from unittest.mock import patch
from agentic_assistant.model import parse_plan
from agentic_assistant.workflow import Workflow
try:
    from fastapi.testclient import TestClient
    from agentic_assistant.api import app
    HAS_API=True
except ImportError:HAS_API=False

class PlannerTests(unittest.TestCase):
    def test_allowed(self):self.assertEqual(parse_plan({"intent":"balance"}).intent,"balance")
    def test_disallow_tool_execution(self):
        with self.assertRaises(ValueError):parse_plan({"intent":"approve","request_id":"x"})
    def test_unknown_policy(self):self.assertEqual(parse_plan({"intent":"policy","topic":"unknown"}).intent,"clarify")
    def test_model_preview_gate(self):
        with tempfile.TemporaryDirectory() as d:
            w=Workflow(Path(d)/"db.sqlite3",lambda _:parse_plan({"intent":"request_leave","start":"2027-01-04","end":"2027-01-06"}))
            self.assertEqual(w.run("employee-1","arbitrary text")["status"],"confirmation_required")

@unittest.skipUnless(HAS_API,"API extra not installed")
class APITests(unittest.TestCase):
    def test_approval_flow(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"WORKFLOW_DB":str(Path(d)/"data.sqlite3")}):
            with TestClient(app) as c:
                r=c.post("/ask",json={"actor":"employee-1","message":"Request leave 2027-01-04 to 2027-01-06","confirmed":True,"idempotency_key":"api"})
                self.assertEqual(r.status_code,200);rid=r.json()["request_id"]
                self.assertEqual(c.post(f"/requests/{rid}/decision",json={"manager":"manager-2","approve":True}).status_code,403)
                self.assertEqual(c.post(f"/requests/{rid}/decision",json={"manager":"manager-1","approve":True}).json()["status"],"approved")
    def test_model_disabled_and_no_model_confirmation(self):
        with patch.dict(os.environ,{"ENABLE_OLLAMA":"0"}):
            with TestClient(app) as c:
                self.assertIn("Enterprise workflow control",c.get("/").text)
                self.assertEqual(c.post("/ask",json={"actor":"employee-1","message":"leave balance","mode":"ollama"}).status_code,503)
        with patch.dict(os.environ,{"ENABLE_OLLAMA":"1"}):
            with TestClient(app) as c:
                self.assertEqual(c.post("/ask",json={"actor":"employee-1","message":"Request leave","mode":"ollama","confirmed":True}).status_code,400)

class StructuredModelContract(unittest.TestCase):
    def test_schema_sent_and_validated(self):
        from agentic_assistant.model import OllamaRouter,PLAN_SCHEMA
        import json
        from io import BytesIO
        response=BytesIO(json.dumps({"message":{"content":json.dumps({"intent":"balance","start":None,"end":None,"topic":None})}}).encode())
        with patch("agentic_assistant.model.urlopen",return_value=response) as req:
            self.assertEqual(OllamaRouter()("How much PTO remains?").intent,"balance")
            self.assertEqual(json.loads(req.call_args.args[0].data)["format"],PLAN_SCHEMA)
    def test_unmentioned_dates_cannot_create_proposal(self):
        from agentic_assistant.model import ground_plan
        from agentic_assistant.workflow import Plan
        invented=Plan("request_leave","2027-01-04","2027-01-06")
        self.assertEqual(ground_plan("Tell me a joke",invented),Plan("clarify"))
        self.assertEqual(ground_plan("Request leave from 2027-01-04 to 2027-01-06",invented),invented)
        self.assertEqual(ground_plan("leave balance",Plan("balance","PTO","PTO","annual_leave")),Plan("balance"))
