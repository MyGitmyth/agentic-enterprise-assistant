# Agentic Enterprise Assistant

![CI](https://github.com/MyGitmyth/agentic-enterprise-assistant/actions/workflows/ci.yml/badge.svg)

A stateful, local-first workflow assistant for fictional employees. The engineering focus is **controlled tool execution**, not unrestricted autonomous agents: requests are classified, routed to specialist tools, previewed, and sent through separate employee and manager approval gates.

## Architecture

```mermaid
flowchart LR
  Q[Employee request] --> P[Typed intent planner]
  P --> R{Tool router}
  R --> B[Balance query]
  R --> K[Policy evidence]
  R --> S[Request status]
  R --> V[Leave proposal]
  V --> C{Employee confirmation}
  C --> M[Pending manager approval]
  M --> A{Authorized decision}
  A --> T[Atomic balance update]
  T --> D[(SQLite audit and state)]
```

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[api]" httpx
agentic-enterprise-assistant ask "What is my leave balance?"
agentic-enterprise-assistant ask "Request leave 2027-01-04 to 2027-01-06"
agentic-enterprise-assistant ask "Request leave 2027-01-04 to 2027-01-06" --confirm --key demo-001
# Copy the returned request_id:
agentic-enterprise-assistant --actor manager-1 decide REQUEST_ID --approve
agentic-enterprise-assistant ask "leave balance"
agentic-enterprise-assistant audit REQUEST_ID
```

A fresh database starts employee-1 with 12 weekdays. A three-day approved request leaves nine. Replaying the same action does not debit the balance twice. An unrelated manager cannot approve the request.

### Optional local LLM planner

```bash
ollama pull qwen3:4b
agentic-enterprise-assistant --ollama ask "How much PTO do I have left?"
```

The model returns a validated typed intent. The deterministic service, not the model, controls permissions and writes. The default offline rule planner is tested; model output validation is tested using substitutes; live Ollama is not yet benchmarked.

### API

```bash
uvicorn agentic_assistant.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs. Use POST /ask, POST /requests/{id}/decision, and GET /requests/{id}/audit.

## Validation

```bash
python -m unittest discover -s tests -v
python evaluation/run.py
```

The scripted workflow demonstrates the confirmation gate, approval, balance check and idempotent replay. Tests cover malformed plans, wrong-principal decisions, date handling, persistent audit, balance recheck and duplicate keys.

## Limitations

This is an agent-style state machine with specialized deterministic tools and an optional LLM planner, not a production multi-agent LangGraph deployment. The API uses caller-supplied fictional principals; they are **not authentication**. Overlapping leave requests, holidays, policy versioning and real authorization need implementation before production use. No real employer data, messages or transactions are used. See [design notes](docs/design.md).
