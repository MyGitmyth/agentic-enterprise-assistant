"""Local gateway advisory adapter; no paid provider enabled by this project."""
import json
import os
from urllib.request import Request, build_opener, HTTPRedirectHandler

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

class GatewayAdvisory:
    def __init__(self, token, transport=None):
        if not token: raise ValueError("GATEWAY_TEAM_TOKEN required")
        self.token, self.transport = token, transport or build_opener(NoRedirect).open

    def __call__(self, role, facts):
        instruction = {"policy":"Check the leave policy and explain the restriction.",
                       "review":"Independently review the deterministic facts. Flag inconsistencies."}[role]
        prompt = instruction + " Answer concisely. Facts: " + json.dumps(facts,sort_keys=True)
        req = Request("http://127.0.0.1:8088/v1/complete",
                      data=json.dumps({"prompt":prompt,"max_tokens":128}).encode(),
                      headers={"Content-Type":"application/json","Authorization":"Bearer "+self.token})
        with self.transport(req, timeout=75) as response:
            data = json.loads(response.read(1_000_001))
        if data.get("status") != "ok" or not isinstance(data.get("text"),str):
            raise ValueError("Invalid gateway response")
        return data["text"]
