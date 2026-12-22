import argparse,json
from pathlib import Path
from .workflow import Workflow,route
from .model import OllamaRouter
def main():
    p=argparse.ArgumentParser(description="Synthetic employee workflow")
    p.add_argument("--ollama",action="store_true"); p.add_argument("--db",type=Path,default=Path(".cache/workflow.sqlite3")); p.add_argument("--actor",default="employee-1")
    sub=p.add_subparsers(dest="command",required=True)
    ask=sub.add_parser("ask"); ask.add_argument("message"); ask.add_argument("--confirm",action="store_true"); ask.add_argument("--key")
    decide=sub.add_parser("decide"); decide.add_argument("request_id"); decide.add_argument("--approve",action="store_true")
    audit=sub.add_parser("audit"); audit.add_argument("request_id")
    a=p.parse_args(); service=Workflow(a.db,OllamaRouter() if a.ollama else route)
    result=service.run(a.actor,a.message,a.key,a.confirm) if a.command=="ask" else service.decide(a.actor,a.request_id,a.approve) if a.command=="decide" else service.audit(a.actor,a.request_id)
    print(json.dumps(result,indent=2))
if __name__=="__main__":main()
