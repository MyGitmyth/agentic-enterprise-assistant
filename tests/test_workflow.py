import tempfile,unittest
from pathlib import Path
from agentic_assistant.workflow import Workflow,weekdays,route
MESSAGE="Request leave from 2027-01-04 to 2027-01-06"
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.w=Workflow(Path(self.tmp.name)/"db.sqlite3")
    def request(self,key="k"):return self.w.run("employee-1",MESSAGE,key,True)
    def test_router(self):self.assertEqual(route("What is my PTO balance?").intent,"balance")
    def test_weekdays(self):self.assertEqual(weekdays("2027-01-01","2027-01-04"),2)
    def test_invalid_range(self):
        with self.assertRaises(ValueError):weekdays("2027-01-05","2027-01-04")
    def test_policy(self):self.assertEqual(self.w.run("employee-1","leave policy")["evidence"]["source"],"annual_leave")
    def test_confirmation_gate(self):
        self.assertEqual(self.w.run("employee-1",MESSAGE)["status"],"confirmation_required")
        self.assertEqual(self.w.run("employee-1","my requests")["requests"],[])
    def test_pending_does_not_debit(self):
        self.assertEqual(self.request()["status"],"pending_approval")
        self.assertEqual(self.w.run("employee-1","leave balance")["balance"],12)
    def test_approval_and_replay(self):
        rid=self.request()["request_id"]
        self.assertEqual(self.w.decide("manager-1",rid,True)["status"],"approved")
        self.assertTrue(self.w.decide("manager-1",rid,True)["replayed"])
        self.assertEqual(self.w.run("employee-1","leave balance")["balance"],9)
    def test_wrong_manager(self):
        with self.assertRaises(PermissionError):self.w.decide("manager-2",self.request()["request_id"],True)
    def test_idempotency(self):
        self.assertEqual(self.request()["request_id"],self.request()["request_id"])
        with self.assertRaises(ValueError):self.w.run("employee-1","Request leave 2027-02-01 to 2027-02-02","k",True)
    def test_reject(self):
        self.assertEqual(self.w.decide("manager-1",self.request()["request_id"],False)["status"],"rejected")
        self.assertEqual(self.w.run("employee-1","leave balance")["balance"],12)
    def test_other_employee_not_visible(self):
        rid=self.request()["request_id"]
        with self.assertRaises(PermissionError):self.w.audit("employee-2",rid)
    def test_audit_durable(self):
        rid=self.request()["request_id"];self.w.decide("manager-1",rid,True)
        self.assertEqual(len(Workflow(self.w.path).audit("employee-1",rid)),4)
    def test_recheck_balance(self):
        r1=self.w.run("employee-1","Request leave 2027-01-04 to 2027-01-13","x",True)
        r2=self.w.run("employee-1","Request leave 2027-01-18 to 2027-01-27","y",True)
        self.w.decide("manager-1",r1["request_id"],True)
        self.assertEqual(self.w.decide("manager-1",r2["request_id"],True)["status"],"denied")
    def test_unsupported(self):self.assertEqual(self.w.run("employee-1","delete all employees")["status"],"clarify")
if __name__=="__main__":unittest.main()
