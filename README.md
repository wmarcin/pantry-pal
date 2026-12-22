# PantryPal — Household Pantry, Meal Planning & Grocery Concierge

PantryPal is a synthetic multi-agent concierge built with the **Google Agent Development Kit (ADK)** for Python. It tackles an everyday household problem: reducing food waste from expiring groceries, planning dinners around family allergies and preferences, and keeping weekly shopping within budget.

> **Demo Disclaimer:** All recipes, grocery SKUs, prices, and orders are strictly synthetic demo data stored locally in SQLite. No real store integrations, personal data, or payment methods are used.

---

## Architecture

PantryPal uses a **Coordinator + Specialist** multi-agent pattern with strategic model routing:

```text
                        ┌────────────────────────────────────┐
                        │        pantry_coordinator          │
                        │        (gemini-2.5-flash)          │
                        │  Pantry CRUD & Dietary Profile     │
                        └─────────┬────────────────┬─────────┘
                                  │                │
                 delegates        │                │ delegates
                 meal planning    ▼                ▼ budget & checkout
             ┌─────────────────────────┐    ┌──────────────────────────┐
             │   meal_planner_agent    │    │  grocery_shopper_agent   │
             │    (gemini-2.5-pro)     │    │   (gemini-2.5-flash)     │
             │  Zero-waste weekly plan │    │  Catalog search + HITL   │
             └────────────┬────────────┘    └─────────────┬────────────┘
                          │                               │
                          ▼                               ▼
             ┌─────────────────────────────────────────────────────────┐
             │   ADK Tool Callbacks (JSON Intent/Outcome + Guardrails) │
             └────────────────────────────┬────────────────────────────┘
                                          ▼
             ┌─────────────────────────────────────────────────────────┐
             │    SQLite Persistence (pantry.db + pantry_sessions.db)  │
             └─────────────────────────────────────────────────────────┘
```

### Key Design Highlights

* **Tool & Interface Design:** Purpose-built tools (`list_expiring_pantry_items`, `consume_pantry_ingredient`, `search_grocery_catalog_by_budget`, `place_mock_grocery_order`, etc.) with strict **Pydantic v2** schema validation (`pantry_pal/schemas.py`) and guided error payloads (`recovery_hint`) so the LLM can self-correct invalid inputs.
* **Context & Persistence:**
  * Structured system instructions in `pantry_pal/prompts.py`.
  * Persistent local SQLite storage for pantry inventory, dietary profile, meal plans, and orders (`pantry_pal/db.py`), plus ADK's `DatabaseSessionService` for multi-turn session history.
  * Sliding-window conversation compaction via ADK `EventsCompactionConfig`.
* **Orchestration, Guardrails & HITL:**
  * Strategic routing between `gemini-2.5-flash` (coordination, pantry CRUD, catalog lookup) and `gemini-2.5-pro` (multi-constraint weekly meal planning).
  * `before_tool_callback` safety policies block meal plans or grocery orders containing household allergens or exceeding the weekly budget cap.
  * `place_mock_grocery_order` pauses via ADK `ToolContext.request_confirmation()` (with `ResumabilityConfig`) so a human must review and approve the cart before submission.
* **Observability:** Structured JSON logging (`pantry_pal/logging_utils.py`) capturing both **tool intent** (`before_tool_callback`) and **tool outcome + latency** (`after_tool_callback`).
* **Testing & Evaluation:** `pytest` suite (`tests/`) covering tools, guardrails, HITL confirmation states, JSON logging, and a golden regression dataset (`eval/pantry_pal.evalset.json`).

---

## Project Structure

```text
.
├── main.py                      # Local interactive CLI runner with SQLite sessions & HITL prompt
├── pyproject.toml               # Dependencies and pytest config
├── .env.example                 # Environment variable template (no hardcoded secrets)
├── pantry_pal/
│   ├── __init__.py              # Exports ADK `app` and `root_agent`
│   ├── agent.py                 # Multi-agent wiring + App (compaction & resumability)
│   ├── callbacks.py             # Intent/outcome JSON logging + allergen & budget guardrails
│   ├── catalog.py               # Synthetic recipes and grocery catalog SKUs
│   ├── config.py                # Env-based settings and credential checks
│   ├── db.py                    # SQLite repository & first-run sample data seed
│   ├── logging_utils.py         # Structured JSON log formatter
│   ├── prompts.py               # Coordinator and specialist system instructions
│   ├── schemas.py               # Pydantic v2 input/output models & error helpers
│   └── tools/
│       ├── pantry_tools.py
│       ├── meal_tools.py
│       └── grocery_tools.py
├── eval/
│   └── pantry_pal.evalset.json  # Golden evaluation scenarios
└── tests/                       # Unit and golden-dataset regression tests
```

---

## Quickstart

### 1. Install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Configure environment variables

```bash
cp .env.example .env
# Edit .env and set GOOGLE_API_KEY (or enable GOOGLE_GENAI_USE_VERTEXAI=TRUE)
```

### 3. Run the agent

* **Option A — ADK Developer Web UI (recommended for HITL visual testing):**
  ```bash
  adk web
  ```
  Select `pantry_pal` in the browser UI.

* **Option B — Interactive local CLI:**
  ```bash
  python main.py
  ```

* **Seed local SQLite DB only (no API calls):**
  ```bash
  python main.py --seed-only
  ```

### 4. Run tests

```bash
pytest -v
```

---

## Example Prompts to Try

1. *"What is expiring in my pantry over the next 3 days?"*
2. *"Plan 3 quick dinners for this week using items that expire soonest."*
3. *"Price out broccoli, cheddar cheese, and red lentils against our weekly budget."*
4. *"Order 1 broccoli and 1 bag of red lentils from the mock store."* *(triggers HITL confirmation)*
5. *"Order peanut butter for me."* *(blocked by household allergen guardrail)*

---

## Scope & Future Improvements

This project is intentionally scoped as a practical local MVP. If promoted to a multi-user cloud deployment, the natural next steps would be:

* **Cloud Deployment & IaC:** Add Terraform configs to deploy on Cloud Run / Vertex AI Agent Engine with Cloud Secret Manager.
* **Distributed Tracing:** Instrument OpenTelemetry spans across coordinator-to-subagent handoffs.
* **Async Memory Consolidation:** Offload long-term preference extraction (e.g., recurring liked recipes) to background async tasks.
* **PII Redaction:** Add an active scrubbing pipeline (e.g., Cloud DLP) before supporting real user delivery addresses or contact info.
