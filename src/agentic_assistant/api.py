"""Interactive local demo. Caller-supplied demo principals are not authentication."""
from importlib.resources import files
from pathlib import Path
from urllib.error import URLError
import os
from importlib.util import find_spec
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from typing import Literal
from .workflow import Workflow
from .model import OllamaRouter

app = FastAPI(title="Agentic Enterprise Assistant", version="0.2.0")
def model_enabled(): return os.getenv("ENABLE_OLLAMA") == "1"
def service(planner=None):
    path = Path(os.getenv("WORKFLOW_DB", ".cache/workflow.sqlite3"))
    return Workflow(path, planner=planner) if planner else Workflow(path)
class Ask(BaseModel):
    actor: str
    message: str = Field(min_length=1, max_length=2000)
    idempotency_key: str | None = None
    confirmed: bool = False
    mode: Literal["rules","ollama","langgraph"] = "rules"
class Decision(BaseModel):
    manager: str
    approve: bool
def safe(call):
    try: return call()
    except PermissionError as e: raise HTTPException(403, str(e)) from e
    except ValueError as e: raise HTTPException(400, str(e)) from e
@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home():
    return files("agentic_assistant").joinpath("demo.html").read_text(encoding="utf-8")
@app.get("/health")
def health():
    return {"status":"ok", "model_enabled":model_enabled(), "graph_enabled":find_spec("langgraph") is not None, "model":os.getenv("OLLAMA_CHAT_MODEL","qwen3:4b")}
@app.post("/ask")
def ask(body: Ask):
    payload = body.model_dump(exclude={"mode"})
    if body.mode == "langgraph":
        if find_spec("langgraph") is None: raise HTTPException(503, "Install the graph extra to enable LangGraph.")
        from .graph import GraphWorkflow
        path = Path(os.getenv("WORKFLOW_DB", ".cache/workflow.sqlite3"))
        return safe(lambda: GraphWorkflow(path).run(**payload))
    if body.mode == "rules":
        return safe(lambda: service().run(**payload))
    if not model_enabled(): raise HTTPException(503, "Local model is disabled; start Ollama and set ENABLE_OLLAMA=1.")
    if body.confirmed: raise HTTPException(400, "Confirm the explicit dates through the rules path; a model may only propose a request.")
    try:
        result = safe(lambda: service(OllamaRouter(os.getenv("OLLAMA_CHAT_MODEL","qwen3:4b"))).run(**payload))
        return {**result, "mode":"ollama"}
    except (OSError, URLError, KeyError, TypeError) as e:
        raise HTTPException(502, "Local model request failed; no workflow mutation occurred.") from e
@app.post("/requests/{rid}/decision")
def decide(rid: str, body: Decision):
    return safe(lambda: service().decide(body.manager, rid, body.approve))
@app.get("/requests/{rid}/audit")
def audit(rid: str, actor: str):
    return safe(lambda: service().audit(actor, rid))

class CollaborationStart(BaseModel):
    actor: str
    message: str = Field(min_length=1,max_length=2000)
class CollaborationAdvance(BaseModel):
    actor: str
    confirm: bool = False

def collaboration():
    from .collaboration import Collaboration
    from .gateway_client import GatewayAdvisory
    advisory = GatewayAdvisory(os.environ["GATEWAY_TEAM_TOKEN"]) if os.getenv("ENABLE_GATEWAY")=="1" else None
    return Collaboration(Path(os.getenv("WORKFLOW_DB",".cache/workflow.sqlite3")),advisory)

@app.post("/collaborations")
def collaboration_start(body: CollaborationStart):
    return safe(lambda: collaboration().create(body.actor,body.message))
@app.get("/collaborations/{task_id}")
def collaboration_status(task_id: str, actor: str):
    return safe(lambda: collaboration().status(actor,task_id))
@app.post("/collaborations/{task_id}/advance")
def collaboration_advance(task_id: str, body: CollaborationAdvance):
    return safe(lambda: collaboration().advance(body.actor,task_id,confirm=body.confirm))

@app.get("/collaboration-lab",response_class=HTMLResponse,include_in_schema=False)
def collaboration_lab():
    return files("agentic_assistant").joinpath("collaboration.html").read_text(encoding="utf-8")
