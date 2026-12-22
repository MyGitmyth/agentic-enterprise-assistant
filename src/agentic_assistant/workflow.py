"""Locally simulated, stateful workflow with explicit policy gates."""
from dataclasses import dataclass, asdict
from datetime import date, timedelta
from pathlib import Path
import hashlib
import json
import re
import sqlite3
import uuid

POLICY={
    "annual_leave": "Annual leave requests require manager approval. Only weekdays consume balance.",
    "security": "Production access requires documented approval from the database owner.",
    "expenses": "Expense claims must be filed within 30 calendar days."
}
@dataclass(frozen=True)
class Plan:
    intent: str
    start: str | None = None
    end: str | None = None
    topic: str | None = None

def route(message: str) -> Plan:
    text=message.lower().strip()
    dates=re.findall(r"\b\d{4}-\d{2}-\d{2}\b",text)
    if re.search(r"\b(request|book|submit)\b",text) and re.search(r"\b(leave|vacation|pto)\b",text):
        return Plan("request_leave",dates[0] if dates else None,dates[1] if len(dates)==2 else None)
    if re.search(r"\b(balance|remaining|left)\b",text) and re.search(r"\b(leave|vacation|pto)\b",text):
        return Plan("balance")
    if "status" in text or "my requests" in text:
        return Plan("status")
    if "policy" in text or "rule" in text:
        topic=next((k for k,terms in {"annual_leave":("leave","vacation","pto"),"security":("security","access"),"expenses":("expense","reimbursement")}.items() if any(t in text for t in terms)),None)
        return Plan("policy",topic=topic)
    return Plan("clarify")

def weekdays(start: str, end: str) -> int:
    first,last=date.fromisoformat(start),date.fromisoformat(end)
    span=(last-first).days
    if span<0 or span>90: raise ValueError("Date range must be ordered and at most 91 calendar days")
    return sum((first+timedelta(days=i)).weekday()<5 for i in range(span+1))

class Workflow:
    def __init__(self,path: Path,planner=route):
        self.path=path
        self.planner=planner
        path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS employees(id TEXT PRIMARY KEY,balance INTEGER CHECK(balance>=0),manager TEXT);
            CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY,actor TEXT NOT NULL,start TEXT,end TEXT,days INTEGER,state TEXT,idem TEXT,payload_hash TEXT,UNIQUE(actor,idem));
            CREATE TABLE IF NOT EXISTS audit(sequence INTEGER PRIMARY KEY,request_id TEXT,actor TEXT,node TEXT,detail TEXT);
            INSERT OR IGNORE INTO employees VALUES('employee-1',12,'manager-1');
            INSERT OR IGNORE INTO employees VALUES('employee-2',4,'manager-2');
            """)
    def connect(self):
        db=sqlite3.connect(self.path,timeout=10)
        db.row_factory=sqlite3.Row
        return db
    def principal(self,db,actor):
        row=db.execute("SELECT * FROM employees WHERE id=?",(actor,)).fetchone()
        if row is None: raise PermissionError("Unknown employee principal")
        return row
    def _trace(self,db,rid,actor,node,detail):
        db.execute("INSERT INTO audit(request_id,actor,node,detail) VALUES(?,?,?,?)",(rid,actor,node,detail))
    def run(self,actor:str,message:str,idempotency_key:str|None=None,confirmed:bool=False)->dict:
        if not message.strip() or len(message)>2000: raise ValueError("Question must contain 1–2000 characters")
        plan=self.planner(message)
        if not isinstance(plan,Plan) or plan.intent not in {'balance','policy','status','request_leave','clarify'}:
            raise ValueError('Unsupported planner output')
        with self.connect() as db:
            employee=self.principal(db,actor)
            trace=[{"node":"router","intent":plan.intent}]
            if plan.intent=="balance":
                return {"status":"completed","balance":employee["balance"],"trace":trace+[{"node":"balance_tool"}]}
            if plan.intent=="policy":
                if plan.topic not in POLICY: return {"status":"clarify","trace":trace}
                return {"status":"completed" if plan.topic else "clarify","evidence":({"source":plan.topic,"quote":POLICY[plan.topic]} if plan.topic else None),"trace":trace+[{"node":"policy_tool"}]}
            if plan.intent=="status":
                return {"status":"completed","requests":[dict(row) for row in db.execute("SELECT id,start,end,days,state FROM requests WHERE actor=? ORDER BY id",(actor,))],"trace":trace+[{"node":"status_tool"}]}
            if plan.intent!="request_leave" or not plan.start or not plan.end:
                return {"status":"clarify","message":"Specify a supported policy, balance, status, or YYYY-MM-DD to YYYY-MM-DD leave request.","trace":trace}
            days=weekdays(plan.start,plan.end)
            if days<1: raise ValueError("Request must contain at least one weekday")
            payload={"start":plan.start,"end":plan.end,"days":days}
            if not confirmed:
                return {"status":"confirmation_required","proposal":payload,"trace":trace+[{"node":"approval_gate"}]}
            if not idempotency_key or len(idempotency_key)>128: raise ValueError("A bounded idempotency key is required")
            digest=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
            db.execute("BEGIN IMMEDIATE")
            existing=db.execute("SELECT * FROM requests WHERE actor=? AND idem=?",(actor,idempotency_key)).fetchone()
            if existing:
                if existing["payload_hash"]!=digest: raise ValueError("Idempotency key reused with changed payload")
                return {"status":existing["state"],"request_id":existing["id"],"replayed":True}
            employee=self.principal(db,actor)
            if days>employee["balance"]: return {"status":"denied","reason":"insufficient_balance","trace":trace}
            rid=uuid.uuid4().hex
            db.execute("INSERT INTO requests VALUES(?,?,?,?,?,?,?,?)",(rid,actor,plan.start,plan.end,days,"pending_approval",idempotency_key,digest))
            self._trace(db,rid,actor,"route",plan.intent)
            self._trace(db,rid,actor,"user_confirmation","explicit")
            self._trace(db,rid,actor,"manager_gate","pending_approval")
            return {"status":"pending_approval","request_id":rid,"proposal":payload,"trace":trace+[{"node":"manager_gate"}]}
    def decide(self,manager:str,rid:str,approve:bool)->dict:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            request=db.execute("SELECT * FROM requests WHERE id=?",(rid,)).fetchone()
            if request is None: raise ValueError("Unknown request")
            employee=self.principal(db,request["actor"])
            if employee["manager"]!=manager: raise PermissionError("Principal cannot decide this request")
            if request["state"]!="pending_approval":
                return {"status":request["state"],"replayed":True}
            if approve and employee["balance"]>=request["days"]:
                db.execute("UPDATE employees SET balance=balance-? WHERE id=?",(request["days"],request["actor"]))
                status="approved"
            else:
                status="rejected" if not approve else "denied"
            db.execute("UPDATE requests SET state=? WHERE id=?",(status,rid))
            self._trace(db,rid,manager,"manager_decision",status)
            return {"status":status,"request_id":rid}
    def audit(self,actor:str,rid:str)->list[dict]:
        with self.connect() as db:
            req=db.execute("SELECT * FROM requests WHERE id=?",(rid,)).fetchone()
            if not req: raise ValueError("Unknown request")
            manager=self.principal(db,req["actor"])["manager"]
            if actor not in (req["actor"],manager): raise PermissionError("Access denied")
            return [dict(x) for x in db.execute("SELECT sequence,actor,node,detail FROM audit WHERE request_id=? ORDER BY sequence",(rid,))]
