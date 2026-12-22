"""Local demonstration; caller-supplied principals are not authentication."""
from pathlib import Path
import os
from fastapi import FastAPI,HTTPException
from pydantic import BaseModel,Field
from .workflow import Workflow
app=FastAPI(title="Agentic Enterprise Assistant")
def service():return Workflow(Path(os.getenv("WORKFLOW_DB",".cache/workflow.sqlite3")))
class Ask(BaseModel):
    actor:str
    message:str=Field(min_length=1,max_length=2000)
    idempotency_key:str|None=None
    confirmed:bool=False
class Decision(BaseModel):
    manager:str
    approve:bool
def safe(call):
    try:return call()
    except PermissionError as e:raise HTTPException(403,str(e)) from e
    except ValueError as e:raise HTTPException(400,str(e)) from e
@app.post("/ask")
def ask(body:Ask):return safe(lambda:service().run(**body.model_dump()))
@app.post("/requests/{rid}/decision")
def decide(rid:str,body:Decision):return safe(lambda:service().decide(body.manager,rid,body.approve))
@app.get("/requests/{rid}/audit")
def audit(rid:str,actor:str):return safe(lambda:service().audit(actor,rid))
