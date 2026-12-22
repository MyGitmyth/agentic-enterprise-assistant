"""Optional local LLM planner. It proposes typed intents, never executes tools."""
from urllib.request import Request,urlopen
import json
import re
from .workflow import Plan,POLICY
def parse_plan(obj):
    if not isinstance(obj,dict) or set(obj)-{"intent","start","end","topic"}:raise ValueError("Invalid plan")
    intent=obj.get("intent")
    if intent not in {"balance","policy","status","request_leave","clarify"}:raise ValueError("Unsupported intent")
    for k in ("start","end","topic"):
        if obj.get(k) is not None and not isinstance(obj[k],str):raise ValueError("Invalid plan field")
    if intent=="policy" and obj.get("topic") not in POLICY:return Plan("clarify")
    return Plan(**obj)
PLAN_SCHEMA={
    "type":"object","additionalProperties":False,
    "properties":{
        "intent":{"type":"string","enum":["balance","policy","status","request_leave","clarify"]},
        "start":{"type":["string","null"]},"end":{"type":["string","null"]},
        "topic":{"enum":["annual_leave","security","expenses",None]}
    },"required":["intent","start","end","topic"]
}
def ground_plan(question,plan):
    # Model-proposed dates must be visible in the request. A structurally valid
    # plan alone is not authority to initiate a mutation.
    if plan.intent=="request_leave":
        dates=re.findall(r"\b\d{4}-\d{2}-\d{2}\b",question)
        if not re.search(r"\b(leave|vacation|pto)\b",question,re.I) or dates!=[plan.start,plan.end]:
            return Plan("clarify")
        try:
            from .workflow import weekdays
            if weekdays(plan.start,plan.end)<1:return Plan("clarify")
        except (ValueError,TypeError):return Plan("clarify")
        return Plan("request_leave",plan.start,plan.end)
    return Plan(plan.intent,topic=plan.topic if plan.intent=="policy" else None)
class OllamaRouter:
    def __init__(self,model="qwen3:4b"):self.model=model
    def __call__(self,question):
        body={"model":self.model,"stream":False,"format":PLAN_SCHEMA,"think":False,"messages":[{"role":"system","content":"Classify the employee request. Use balance for remaining leave, policy for a policy question, status for existing requests, request_leave for requesting dates, clarify for unrelated requests. For policy use topic annual_leave, security or expenses. Set unused fields to null. Copy only explicit ISO dates, never invent missing dates. Never approve or execute a workflow."},{"role":"user","content":question}],"options":{"temperature":0,"num_predict":200}}
        req=Request("http://127.0.0.1:11434/api/chat",data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
        with urlopen(req,timeout=60) as r:return ground_plan(question,parse_plan(json.loads(json.load(r)["message"]["content"])))
