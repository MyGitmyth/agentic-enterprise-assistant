"""LangGraph orchestration over the same transactional authorization boundary."""
from pathlib import Path
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from .workflow import Plan, Workflow, route

class GraphState(TypedDict, total=False):
    actor: str
    message: str
    idempotency_key: str | None
    confirmed: bool
    plan: Plan
    graph_trace: list[str]
    result: dict

class GraphWorkflow:
    def __init__(self, path: Path):
        self.path = path
        graph = StateGraph(GraphState)
        graph.add_node("classify", self.classify)
        for name in ("read_tool", "preview_gate", "confirmed_write", "clarify"):
            graph.add_node(name, self.handler(name))
            graph.add_edge(name, END)
        graph.add_edge(START, "classify")
        graph.add_conditional_edges("classify", self.next_node,
            {name:name for name in ("read_tool","preview_gate","confirmed_write","clarify")})
        self.graph = graph.compile()

    @staticmethod
    def classify(state: GraphState):
        if not state["message"].strip() or len(state["message"])>2000:
            raise ValueError("Question must contain 1–2000 characters")
        return {"plan":route(state["message"]), "graph_trace":["classify"]}

    @staticmethod
    def next_node(state: GraphState):
        plan = state["plan"]
        if plan.intent in {"balance","policy","status"}: return "read_tool"
        if plan.intent=="request_leave" and plan.start and plan.end:
            return "confirmed_write" if state.get("confirmed") else "preview_gate"
        return "clarify"

    def handler(self, node: str):
        def invoke(state: GraphState):
            # A graph node may select a tool, but cannot bypass workflow validation,
            # principal checks, transaction boundaries, or idempotency.
            workflow = Workflow(self.path, planner=lambda _:state["plan"])
            result = workflow.run(state["actor"],state["message"],
                state.get("idempotency_key"),state.get("confirmed",False))
            return {"result":result,"graph_trace":[*state["graph_trace"],node]}
        return invoke

    def run(self, actor, message, idempotency_key=None, confirmed=False):
        state = self.graph.invoke({"actor":actor,"message":message,
            "idempotency_key":idempotency_key,"confirmed":confirmed})
        result = state["result"]
        return {**result,"mode":"langgraph","graph_trace":state["graph_trace"],
            "trace":[{"node":"graph_"+n,"detail":"LangGraph node"} for n in state["graph_trace"]]+result.get("trace",[])}

    def diagram(self):
        return self.graph.get_graph().draw_mermaid()
