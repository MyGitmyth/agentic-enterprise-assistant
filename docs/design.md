# Engineering decisions
- **Planner/executor separation:** permit only known intents and fields. The selector cannot supply SQL or arbitrary tool names.
- **Workflow state:** preview is read-only; confirmed proposals are persisted as pending; decisions occur through a separate endpoint. SQLite BEGIN IMMEDIATE makes balance checking and debit a single transaction.
- **Idempotency:** actor plus caller key identifies one exact proposal. A reused key with changed dates is rejected.
- **Audit:** persist route, confirmation, manager gate and decision events. Context is restricted to that employee and their assigned fictional manager.
- **Boundaries:** model calls are opt-in loopback only. No real identity provider or external side effects. A caller must verify a proposal before confirmation; the demo does not cryptographically bind a prior preview to a confirmation. Production would require verified identity, signed proposals, expiry, holiday/overlap handling and durable workflow infrastructure.
