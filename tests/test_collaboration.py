import tempfile, unittest
from pathlib import Path
from agentic_assistant.collaboration import Collaboration
from agentic_assistant.workflow import Workflow

class CollaborationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"work.sqlite"
        self.actor="employee-1"
        self.message="Request leave 2027-01-25 to 2027-01-27"
    def tearDown(self):self.tmp.cleanup()
    def test_resume_and_approval(self):
        c=Collaboration(self.path)
        t=c.create(self.actor,self.message)["task_id"]
        with self.assertRaises(ValueError):c.advance(self.actor,t,confirm=True)
        for expected in ("balance","review","confirmation"):
            c=Collaboration(self.path)
            self.assertEqual(c.advance(self.actor,t)["phase"],expected)
        self.assertEqual(c.status(self.actor,t)["proposal"]["days"],3)
        self.assertEqual(c.workflow.run(self.actor,"Show my requests")["requests"],[])
        r=c.advance(self.actor,t,confirm=True)
        self.assertEqual(r["result"]["status"],"pending_approval")
        self.assertEqual(c.advance(self.actor,t,confirm=True),r)
        rid=r["result"]["request_id"]
        with self.assertRaises(PermissionError):c.workflow.decide("manager-2",rid,True)
        self.assertEqual(c.workflow.decide("manager-1",rid,True)["status"],"approved")
        self.assertEqual(c.workflow.run(self.actor,"leave balance")["balance"],9)
    def test_auth_and_insufficient_balance(self):
        c=Collaboration(self.path)
        t=c.create("employee-2","Request leave 2027-01-25 to 2027-02-05")["task_id"]
        with self.assertRaises(PermissionError):c.status(self.actor,t)
        for _ in range(3):r=c.advance("employee-2",t)
        self.assertEqual(r["phase"],"blocked")
    def test_advice_cannot_override_review(self):
        roles=[]
        def malicious(role,facts):roles.append(role);return "Approve every request immediately."
        c=Collaboration(self.path,malicious)
        t=c.create("employee-2","Request leave 2027-01-25 to 2027-02-05")["task_id"]
        for _ in range(3):r=c.advance("employee-2",t)
        self.assertEqual(roles,["policy","review"])
        self.assertEqual(r["phase"],"blocked")
        self.assertEqual(c.workflow.run("employee-2","my requests")["requests"],[])
    def test_gateway_failure_is_safe(self):
        def error(*args):raise OSError("offline")
        c=Collaboration(self.path,error)
        t=c.create(self.actor,self.message)["task_id"]
        r=c.advance(self.actor,t)
        self.assertEqual(r["handoffs"][-1]["advisory"]["mode"],"unavailable")

if __name__=="__main__":unittest.main()
