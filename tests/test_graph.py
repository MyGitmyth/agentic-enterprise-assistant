import unittest, tempfile
from importlib.util import find_spec
from pathlib import Path
@unittest.skipUnless(find_spec("langgraph"), "optional LangGraph extra")
class GraphTests(unittest.TestCase):
    def test_real_graph_routes_and_gates(self):
        from agentic_assistant.graph import GraphWorkflow
        from agentic_assistant.workflow import Workflow
        with tempfile.TemporaryDirectory() as t:
            db=Path(t)/"state.sqlite3"; g=GraphWorkflow(db)
            self.assertIn("classify",g.diagram())
            self.assertEqual(g.run("employee-1","What is my leave balance?")["graph_trace"],["classify","read_tool"])
            message="Request leave 2027-01-04 to 2027-01-06"
            preview=g.run("employee-1",message)
            self.assertEqual(preview["graph_trace"],["classify","preview_gate"])
            self.assertEqual(preview["status"],"confirmation_required")
            self.assertEqual(Workflow(db).run("employee-1","Show my requests status")["requests"],[])
            with self.assertRaises(ValueError): g.run("employee-1",message,confirmed=True)
            confirmed=g.run("employee-1",message,"demo-key",True)
            self.assertEqual(confirmed["graph_trace"],["classify","confirmed_write"])
            rid=confirmed["request_id"]
            self.assertTrue(g.run("employee-1",message,"demo-key",True)["replayed"])
            with self.assertRaises(PermissionError): Workflow(db).decide("manager-2",rid,True)
            self.assertEqual(Workflow(db).decide("manager-1",rid,True)["status"],"approved")
            self.assertEqual(g.run("employee-1","What is my leave balance?")["balance"],9)
            self.assertEqual(g.run("employee-1","Unknown query")["graph_trace"],["classify","clarify"])
