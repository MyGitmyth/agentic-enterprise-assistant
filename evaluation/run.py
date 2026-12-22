"""Scripted end-to-end approval scenario, not a model accuracy benchmark."""
import json,tempfile
from pathlib import Path
from agentic_assistant.workflow import Workflow
with tempfile.TemporaryDirectory() as d:
    w=Workflow(Path(d)/"demo.sqlite3")
    msg="Request leave 2027-01-04 to 2027-01-06"
    preview=w.run("employee-1",msg)
    pending=w.run("employee-1",msg,"scenario-1",True)
    decision=w.decide("manager-1",pending["request_id"],True)
    balance=w.run("employee-1","leave balance")
    replay=w.decide("manager-1",pending["request_id"],True)
    assert preview["status"]=="confirmation_required" and pending["status"]=="pending_approval"
    assert decision["status"]=="approved" and balance["balance"]==9 and replay["replayed"]
    print(json.dumps({"status":"passed","preview":preview,"pending":pending,"decision":decision,"balance":balance,"audit":w.audit("employee-1",pending["request_id"])},indent=2))
