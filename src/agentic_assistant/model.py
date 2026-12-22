"""Optional local LLM planner. It proposes typed intents, never executes tools."""
from urllib.request import Request,urlopen
import json
from .workflow import Plan,POLICY
def parse_plan(obj):
    if not isinstance(obj,dict) or set(obj)-{"intent","start","end","topic"}:raise ValueError("Invalid plan")
    intent=obj.get("intent")
    if intent not in {"balance","policy","status","request_leave","clarify"}:raise ValueError("Unsupported intent")
    for k in ("start","end","topic"):
        if obj.get(k) is not None and not isinstance(obj[k],str):raise ValueError("Invalid plan field")
    if intent=="policy" and obj.get("topic") not in POLICY:return Plan("clarify")
    return Plan(**obj)
class OllamaRouter:
    def __init__(self,model="qwen3:4b"):self.model=model
    def __call__(self,question):
        body={"model":self.model,"stream":False,"format":"json","think":False,"messages":[{"role":"system","content":"Return JSON only: intent (balance, policy, status, request_leave, clarify), start/end YYYY-MM-DD or null, topic (annual_leave, security, expenses) or null. Never invent missing dates. Never approve or execute a workflow."},{"role":"user","content":question}],"options":{"temperature":0}}
        req=Request("http://127.0.0.1:11434/api/chat",data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
        with urlopen(req,timeout=60) as r:return parse_plan(json.loads(json.load(r)["message"]["content"]))
