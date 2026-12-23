"""Durable specialist collaboration for a synthetic HR leave task.

Specialists have separate, bounded tools. Optional model opinions are advice only.
A checkpoint revision guards concurrent advances; final writes use Workflow's
transactional authorization/idempotency boundary.
"""
import json
import sqlite3
import uuid
from pathlib import Path
from .workflow import Workflow, route, weekdays, POLICY

class Collaboration:
    def __init__(self, path: Path, advisory=None):
        self.workflow = Workflow(path)
        self.advisory = advisory
        with self.workflow.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS collaborations(
                id TEXT PRIMARY KEY, actor TEXT NOT NULL, revision INTEGER NOT NULL,
                state TEXT NOT NULL)""")

    def _load(self, actor, task_id):
        with self.workflow.connect() as db:
            row = db.execute("SELECT * FROM collaborations WHERE id=?", (task_id,)).fetchone()
            if not row or row["actor"] != actor:
                raise PermissionError("Unknown collaboration for this principal")
            return row["revision"], json.loads(row["state"])

    @staticmethod
    def _view(task_id, revision, state):
        return {"task_id":task_id, "revision":revision, **state}

    def status(self, actor, task_id):
        rev, state = self._load(actor, task_id)
        return self._view(task_id, rev, state)

    def create(self, actor, message):
        if not isinstance(message, str) or not 1 <= len(message) <= 2000:
            raise ValueError("Invalid message")
        plan = route(message)
        if plan.intent != "request_leave" or not plan.start or not plan.end:
            raise ValueError("Specify a leave request with two ISO dates")
        with self.workflow.connect() as db:
            self.workflow.principal(db, actor)
            task_id = uuid.uuid4().hex
            state = {"phase":"policy", "proposal":{"start":plan.start,"end":plan.end},
                     "handoffs":[{"agent":"supervisor","output":"Routed explicit dates to policy specialist"}]}
            db.execute("INSERT INTO collaborations VALUES(?,?,0,?)", (task_id, actor, json.dumps(state)))
        return self._view(task_id, 0, state)

    def _opinion(self, role, facts):
        if not self.advisory:
            return {"mode":"deterministic"}
        # Only synthetic structured facts: never pass original user instructions.
        try:
            opinion = self.advisory(role, facts)
            if not isinstance(opinion, str) or not opinion.strip():
                raise ValueError("Empty advisory response")
            return {"mode":"gateway", "opinion":opinion[:800]}
        except Exception:
            return {"mode":"unavailable", "opinion":"Model unavailable; deterministic checks retained"}

    def advance(self, actor, task_id, *, confirm=False):
        revision, state = self._load(actor, task_id)
        phase, proposal = state["phase"], state["proposal"]
        if phase in {"submitted","blocked"}:
            return self._view(task_id, revision, state)
        if confirm and phase != "confirmation":
            raise ValueError("Only a reviewed task can be confirmed")
        if phase == "policy":
            days = weekdays(proposal["start"], proposal["end"])
            allowed = days > 0
            facts = {"weekdays":days, "policy":POLICY["annual_leave"], "valid":allowed}
            state["policy"] = facts
            state["handoffs"].append({"agent":"policy_specialist","output":facts,
                                      "advisory":self._opinion("policy",facts)})
            state["phase"] = "balance" if allowed else "blocked"
        elif phase == "balance":
            # This specialist can only read the requesting employee's balance.
            balance = self.workflow.run(actor, "What is my leave balance?")["balance"]
            facts = {"available":balance,"required":state["policy"]["weekdays"],
                     "sufficient":balance >= state["policy"]["weekdays"]}
            state["balance"] = facts
            state["handoffs"].append({"agent":"balance_specialist","output":facts})
            state["phase"] = "review"
        elif phase == "review":
            # Independent recomputation; model advice never controls permission.
            days = weekdays(proposal["start"],proposal["end"])
            balance = self.workflow.run(actor,"What is my leave balance?")["balance"]
            valid = days > 0 and days == state["policy"]["weekdays"] and balance >= days
            facts = {"recomputed_days":days,"current_balance":balance,"verified":valid}
            state["handoffs"].append({"agent":"reviewer","output":facts,
                                      "advisory":self._opinion("review",facts)})
            state["phase"] = "confirmation" if valid else "blocked"
            proposal["days"] = days
        elif phase == "confirmation":
            if not confirm:
                return self._view(task_id, revision, state)
            # Same fixed task ID means a crash after submit can be retried safely.
            result = self.workflow.run(actor, "Request leave "+proposal["start"]+" to "+proposal["end"],
                                       idempotency_key="collab-"+task_id, confirmed=True)
            state["result"] = result
            state["phase"] = "submitted" if "request_id" in result else "blocked"
            state["handoffs"].append({"agent":"transaction_executor","output":result["status"]})
        else:
            raise ValueError("Unknown checkpoint phase")
        with self.workflow.connect() as db:
            n = db.execute("UPDATE collaborations SET revision=revision+1,state=? WHERE id=? AND actor=? AND revision=?",
                           (json.dumps(state),task_id,actor,revision)).rowcount
        if not n:
            return self.status(actor,task_id)
        return self._view(task_id,revision+1,state)
